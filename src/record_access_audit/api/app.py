"""The JSON API for the privacy officer's pages and the administrator's, and
the login links (H1). Every staff route checks the role; every change must
come from this site. The React app is served from `web/dist`."""

import logging
import math
import threading
from collections.abc import AsyncGenerator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Any, cast
from urllib.parse import urlparse

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, ConfigDict, SecretStr

from record_access_audit import demo as demo_mode
from record_access_audit.activity import activity, timeline
from record_access_audit.audit_run import fetch_and_run, store_and_run
from record_access_audit.auth import (
    SESSION_HOURS,
    Mail,
    Session,
    Who,
    end_session,
    open_session,
    request_link,
    session_of,
    use_link,
)
from record_access_audit.case_view import view_case
from record_access_audit.clock import Clock, SystemClock
from record_access_audit.core.records import CLINIC_TIME_ZONE, ClinicFacts, Department, Role
from record_access_audit.core.rules import DESCRIPTIONS, RuleCode
from record_access_audit.decisions import LABELS, DecisionError, NoSuchCaseError, decide
from record_access_audit.fhir.client import FhirError, FhirServer
from record_access_audit.mail import Mailer
from record_access_audit.model.client import Summariser
from record_access_audit.model.request import MODEL
from record_access_audit.people import User, user_by_id
from record_access_audit.store.audit import record
from record_access_audit.store.db import Db, open_pool
from record_access_audit.store.queue import open_cases
from record_access_audit.store.rule_sets import (
    RuleSetError,
    change_rules,
    current,
    from_settings,
    settings_of,
)
from record_access_audit.summaries import summarise_open

COOKIE = "raa_session"
WEB = Path(__file__).resolve().parents[3] / "web" / "dist"


@dataclass(frozen=True)
class AppConfig:
    database_url: str
    base_url: str
    facts: ClinicFacts
    fhir_url: str


class LoginBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str


class DemoLoginBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str
    password: SecretStr  # kept out of any log or error


class DecisionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: str
    reason: str


@dataclass
class _State:
    config: AppConfig
    clock: Clock
    mailer: Mailer | None
    model: Summariser | None
    own_pool: "ConnectionPool[Any] | None"
    demo: "demo_mode.Demo | None"

    @property
    def pool(self) -> "ConnectionPool[Any]":
        # In the demo, the current demo database's, which a reset replaces.
        if self.demo is not None:
            return self.demo.pool
        assert self.own_pool is not None
        return self.own_pool


def _state(request: Request) -> _State:
    return cast(_State, request.app.state.audit)


StateDep = Annotated[_State, Depends(_state)]


def _db(state: StateDep) -> Iterator[Db]:
    with state.pool.connection() as conn:
        yield cast(Db, conn)


DbDep = Annotated[Db, Depends(_db)]


def _session(request: Request, state: StateDep, db: DbDep) -> Session | None:
    return session_of(db, state.clock, request.cookies.get(COOKIE))


SessionDep = Annotated[Session | None, Depends(_session)]


def _user(session: SessionDep, db: DbDep) -> User:
    if session is None:
        raise HTTPException(401, "log in first")
    if session.who != "user":
        raise HTTPException(403, "these pages are for the clinic's privacy office")
    user = user_by_id(db, int(session.person_id))
    if user is None:
        raise HTTPException(401, "log in first")
    return user


UserDep = Annotated[User, Depends(_user)]


def _officer(user: UserDep) -> User:
    if user.role != "privacy officer":
        raise HTTPException(403, "only the privacy officer can do this")
    return user


def _administrator(user: UserDep) -> User:
    if user.role != "administrator":
        raise HTTPException(403, "only the administrator can do this")
    return user


OfficerDep = Annotated[User, Depends(_officer)]
AdminDep = Annotated[User, Depends(_administrator)]

REPORT_NOTE = (
    "This report goes beyond what HIPAA now requires: a 2011 proposal to give patients a list of everyone who"
    " accessed their electronic record was withdrawn in 2018. It shows each time your chart was opened,"
    " by the staff member's role and department. Example Valley Clinic and everyone in it are made up."
)

CSP = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"


def create_app(
    config: AppConfig,
    clock: Clock | None = None,
    mailer: Mailer | None = None,
    model: Summariser | None = None,
    demo: "demo_mode.Demo | None" = None,
) -> FastAPI:
    """The app; with `demo`, the public live demo (K1 to K8): its pages run on the
    current demo database and its summaries go through the demo's limit."""
    clock = clock or SystemClock()
    pool = open_pool(config.database_url) if demo is None else None
    if demo is not None:
        model = demo.summariser
    workers = demo_mode.WORKERS if demo is not None else 1
    origin = urlparse(config.base_url)
    secure = origin.scheme == "https"

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        stop = threading.Event()
        if demo is not None:
            threading.Thread(target=_nightly, args=(demo, stop), name="demo-nightly", daemon=True).start()
        yield
        stop.set()
        if pool is not None:
            pool.close()
        if demo is not None:
            demo.close()

    app = FastAPI(
        title="Record Access Audit", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan
    )
    app.state.audit = _State(config, clock, mailer, model, pool, demo)

    @app.middleware("http")
    async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        # A change must come from this site (no cross-site form or script can make one).
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            sent = request.headers.get("origin")
            if sent is not None and urlparse(sent)[:2] != origin[:2]:
                return Response(status_code=403, content="changes must come from this site")
            if request.headers.get("sec-fetch-site") == "cross-site":
                return Response(status_code=403, content="changes must come from this site")
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/login", status_code=204)
    def login(body: LoginBody, db: DbDep, background: BackgroundTasks) -> Response:
        mail = request_link(db, clock, body.email, config.base_url)
        if mail is not None:
            # Sent after answering, so a known address answers as quickly as an
            # unknown one, and a mail failure changes nothing anyone can see.
            background.add_task(_send, mailer or _no_mail, mail)
        return Response(status_code=204)

    @app.post("/api/login/{token}")
    def use_login_link(token: str, db: DbDep) -> Response:
        # Only this POST, from the page the link opens, uses the link: an email
        # scanner that opens the link can't use it up.
        used = use_link(db, clock, token)
        if used is None:
            raise HTTPException(400, "This login link has expired or has already been used. Get a new one.")
        secret, session = used
        response = JSONResponse({"who": session.who})
        _set_session(response, secret, secure)
        return response

    @app.post("/api/logout", status_code=204)
    def logout(request: Request, db: DbDep) -> Response:
        end_session(db, request.cookies.get(COOKIE))
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, path="/")
        return response

    @app.get("/api/me")
    def me(session: SessionDep, db: DbDep) -> dict[str, Any]:
        if session is None:
            raise HTTPException(401, "log in first")
        if session.who == "patient":
            row = db.execute(
                "select given, family from patients where id = %s", (session.person_id,)
            ).fetchone()
            if row is None:
                raise HTTPException(401, "log in first")
            return {"who": "patient", "name": f"{row['given']} {row['family']}"}
        user = _user(session, db)
        return {"who": "user", "email": user.email, "name": user.name, "role": user.role}

    @app.get("/api/report")
    def report(session: SessionDep, db: DbDep) -> dict[str, Any]:
        """A4: when the patient's chart was opened, by role and department, never by whom."""
        if session is None:
            raise HTTPException(401, "log in first")
        if session.who != "patient":
            raise HTTPException(403, "the access report is for patients")
        patient = db.execute(
            "select given, family from patients where id = %s", (session.person_id,)
        ).fetchone()
        if patient is None:
            raise HTTPException(401, "log in first")
        looks = db.execute(
            "select a.at, s.role, s.department from accesses a join staff s on s.id = a.staff"
            " where a.kind = 'chart opened' and a.patients = array[%s]::text[] order by a.at",
            (session.person_id,),
        ).fetchall()
        record(
            db,
            at=clock.now(),
            actor=session.email,
            action="report.viewed",
            subject_type="patient",
            subject_id=session.person_id,
        )
        return {
            "patient": f"{patient['given']} {patient['family']}",
            "note": REPORT_NOTE,
            "looks": [
                {
                    "at": look["at"],
                    "role": Role[str(look["role"])].value,
                    "department": Department[str(look["department"])].value,
                }
                for look in looks
            ],
        }

    @app.get("/api/queue")
    def queue(_: OfficerDep, db: DbDep) -> list[dict[str, Any]]:
        names = _names(db)
        return [
            {
                "id": row.id,
                "staff": names["staff"][row.staff],
                "patient": names["patients"].get(row.patient) if row.patient else None,
                "day": row.day,
                "rules": sorted(row.codes, key=lambda code: list(RuleCode).index(RuleCode(code))),
                "score": row.score,
                "age_days": row.age_days,
                "first_look": row.first_access_at,
            }
            for row in open_cases(db, clock)
        ]

    @app.get("/api/decided")
    def decided(_: OfficerDep, db: DbDep) -> list[dict[str, Any]]:
        names = _names(db)
        rows = db.execute(
            "select distinct on (c.id) c.id, c.staff, c.patient, c.day, d.outcome, d.decided_at, d.decided_by"
            " from cases c join decisions d on d.case_id = c.id order by c.id, d.id desc"
        ).fetchall()
        return [
            {
                "id": r["id"],
                "staff": names["staff"][str(r["staff"])],
                "patient": names["patients"].get(str(r["patient"])) if r["patient"] else None,
                "day": r["day"],
                "outcome": r["outcome"],
                "outcome_label": LABELS[str(r["outcome"])],
                "decided_at": r["decided_at"],
                "decided_by": r["decided_by"],
            }
            for r in sorted(rows, key=lambda r: r["decided_at"], reverse=True)
        ]

    @app.get("/api/cases/{case_id}")
    def case(case_id: int, user: OfficerDep, db: DbDep) -> dict[str, Any]:
        try:
            view = view_case(db, clock, user, config.facts, case_id)
        except KeyError:
            raise HTTPException(404, "no such case") from None
        body = cast(dict[str, Any], jsonable_encoder(view))
        body["timeline"] = jsonable_encoder(timeline(db, case_id))
        body["outcomes"] = [{"value": value, "label": label} for value, label in LABELS.items()]
        return body

    @app.post("/api/cases/{case_id}/decisions", status_code=201)
    def record_decision(case_id: int, body: DecisionBody, user: OfficerDep, db: DbDep) -> dict[str, Any]:
        try:
            made = decide(db, clock, user, case_id, body.outcome, body.reason)
        except NoSuchCaseError:
            raise HTTPException(404, "no such case") from None
        except DecisionError as error:
            raise HTTPException(400, str(error)) from None
        return cast(dict[str, Any], jsonable_encoder(made))

    @app.get("/api/rules")
    def rules(_: UserDep, db: DbDep) -> dict[str, Any]:
        rule_set = current(db, clock)
        versions = db.execute(
            "select version, created_at, created_by from rule_set_versions order by version desc"
        ).fetchall()
        return {
            "version": rule_set.version,
            "settings": settings_of(rule_set),
            "rules": [{"code": code.value, "description": DESCRIPTIONS[code]} for code in RuleCode],
            "roles": [{"value": role.name, "label": role.value} for role in Role],
            "versions": jsonable_encoder(versions),
        }

    @app.post("/api/rules", status_code=201)
    def change(body: dict[str, Any], user: OfficerDep, db: DbDep) -> dict[str, Any]:
        try:
            changed = change_rules(db, clock, user, from_settings(body))
        except (RuleSetError, KeyError, ValueError, TypeError) as error:
            raise HTTPException(400, f"those rules can't be used: {error}") from None
        return {"version": changed.version, "settings": settings_of(changed)}

    @app.get("/api/activity")
    def log(
        _: UserDep, db: DbDep, actor: str | None = None, action: str | None = None
    ) -> list[dict[str, Any]]:
        return cast(
            list[dict[str, Any]], jsonable_encoder(activity(db, actor=actor or None, action=action or None))
        )

    @app.post("/api/run")
    def run(user: AdminDep, db: DbDep) -> dict[str, Any]:
        try:
            if demo is None:
                result = fetch_and_run(db, clock, FhirServer(config.fhir_url), config.facts, actor=user.email)
            else:  # the demo takes in only the made-up clinic (K7)
                read = demo.read_clinic()
                result = store_and_run(db, clock, read, demo.fhir.base_url, config.facts, actor=user.email)
        except (FhirError, demo_mode.MadeUpOnlyError) as error:
            raise HTTPException(502, f"The record system's FHIR server couldn't be read: {error}") from None
        summaries = summarise_open(db, clock, model, config.facts, actor=user.email, workers=workers)
        return {
            "new_accesses": result.new_accesses,
            "refused": [f"{r.resource}: {r.reason}" for r in result.refused],
            "new_flags": result.run.flags,
            "new_cases": result.run.cases,
            "summaries": summaries,
        }

    if demo is not None:
        _demo_routes(app, demo, clock, secure)

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "DELETE"])
    def unknown(rest: str) -> None:
        raise HTTPException(404, "no such API")

    if (WEB / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

        @app.get("/{rest:path}")
        def page(rest: str) -> FileResponse:
            # A built file if there is one (icons), else the app, which routes itself.
            candidate = (WEB / rest).resolve()
            if rest and candidate.is_file() and WEB.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(WEB / "index.html")

    return app


def _send(mailer: Mailer, mail: Mail) -> None:
    try:
        mailer.send(mail.to, mail.subject, mail.body)
    except Exception as error:  # logged, never shown: it would reveal the address is known
        logging.getLogger(__name__).warning("sending a login link failed: %s", type(error).__name__)


class _NoMail:
    def send(self, to: str, subject: str, body: str) -> None:
        raise RuntimeError("no mailer configured")


_no_mail = _NoMail()


def _names(db: Db) -> dict[str, dict[str, Any]]:
    staff = {
        str(r["id"]): {
            "id": r["id"],
            "name": f"{r['given']} {r['family']}",
            "role": Role[str(r["role"])].value,
            "department": Department[str(r["department"])].value,
        }
        for r in db.execute("select id, given, family, role, department from staff").fetchall()
    }
    patients = {
        str(r["id"]): {"id": r["id"], "name": f"{r['given']} {r['family']}"}
        for r in db.execute("select id, given, family from patients").fetchall()
    }
    return {"staff": staff, "patients": patients}


def _nightly(demo: "demo_mode.Demo", stop: threading.Event) -> None:
    """The nightly reset: asks the Clock once a minute (K6)."""
    while not stop.wait(60):
        try:
            demo.tick()
        except Exception as error:  # logged; the current demo goes on serving
            logging.getLogger(__name__).warning("the nightly demo reset failed: %s", error)


# The demo's accounts, by the name in their Enter button's address.
DEMO_ACCOUNTS: dict[str, tuple[Who, str]] = {
    "privacy-officer": ("user", demo_mode.OFFICER[0]),
    "administrator": ("user", demo_mode.ADMINISTRATOR[0]),
    "patient": ("patient", demo_mode.PATIENT),
}


def _demo_routes(app: FastAPI, demo: "demo_mode.Demo", clock: Clock, secure: bool) -> None:
    """The demo's own routes, which exist only in demo mode (K1)."""

    @app.get("/api/demo")
    def demo_status(db: DbDep) -> dict[str, Any]:
        patient = db.execute(
            "select given, family from patients where id = %s", (demo_mode.PATIENT,)
        ).fetchone()
        made = demo.current
        next_at = demo.next_reset_at()
        return {
            "accounts": [
                {
                    "account": "privacy-officer",
                    "name": demo_mode.OFFICER[1],
                    "role": "Privacy officer",
                    "email": demo_mode.OFFICER[0],
                },
                {
                    "account": "administrator",
                    "name": demo_mode.ADMINISTRATOR[1],
                    "role": "Administrator",
                    "email": demo_mode.ADMINISTRATOR[0],
                },
                {
                    "account": "patient",
                    "name": f"{patient['given']} {patient['family']}" if patient else "A made-up patient",
                    "role": "Patient",
                    "email": demo_mode.PATIENT_EMAIL,
                },
            ],
            "password": demo.settings.password.get_secret_value(),
            "log_until": (demo_mode.LOG_UNTIL - timedelta(days=1)).date().isoformat(),
            "live": {
                "on": demo.live_on,
                "used": demo.limit.used(),
                "limit": demo.settings.daily_summaries,
                "model": MODEL,
            },
            "reset": {
                "made_at": made.created_at,
                "next_at": next_at,
                "possible": next_at is None or clock.now() >= next_at,
                "cooldown_minutes": int(demo.settings.reset_cooldown.total_seconds() // 60),
                "nightly_hour": demo.settings.nightly_hour,
                "time_zone": CLINIC_TIME_ZONE,
            },
        }

    def enter(db: Db, account: str) -> Response:
        """Starts a session as the demo account, with no email; the login is
        logged, marked as the demo's."""
        who, key = DEMO_ACCOUNTS[account]
        if who == "user":
            row = db.execute("select id from users where email = %s", (key,)).fetchone()
            person_id = str(row["id"]) if row else None
        else:
            row = db.execute("select id from patients where id = %s", (key,)).fetchone()
            person_id = key if row else None
        if person_id is None:
            raise HTTPException(503, "The demo is being set up again; try in a minute.")
        secret, session = open_session(db, clock, who, person_id, details={"demo": True})
        response = JSONResponse({"who": session.who})
        _set_session(response, secret, secure)
        return response

    @app.post("/api/demo/enter/{account}")
    def enter_with_one_click(account: str, db: DbDep) -> Response:
        if account not in DEMO_ACCOUNTS:
            raise HTTPException(404, "no such demo account")
        return enter(db, account)

    @app.post("/api/demo/login")
    def demo_login(body: DemoLoginBody, state: StateDep) -> Response:
        """K2, K9: a demo account's email and the demo password, checked
        before any database read; anything else is refused."""
        account = demo_mode.demo_account(body.email, body.password.get_secret_value(), demo.settings.password)
        if account is None:
            raise HTTPException(401, "That email and password don't match a demo account.")
        with state.pool.connection() as conn:
            return enter(cast(Db, conn), account)

    @app.post("/api/demo/reset")
    def reset() -> Response:
        """K5, K6: a fresh demo for everyone, at most once per cooldown. It
        takes no connection from the pool it replaces."""
        try:
            demo.reset("visitor")
        except demo_mode.ResetRefusedError as refused:
            minutes = max(1, math.ceil((refused.next_at - clock.now()).total_seconds() / 60))
            raise HTTPException(
                429,
                f"The demo was reset a few minutes ago; the next reset is possible in {minutes} "
                f"minute{'s' if minutes != 1 else ''}.",
            ) from None
        except demo_mode.ResetRunningError:
            raise HTTPException(409, "A reset is already under way; it takes up to a minute.") from None
        except (demo_mode.MadeUpOnlyError, FhirError) as error:
            raise HTTPException(
                502, f"The demo couldn't be reset, so it goes on as it was: {error}"
            ) from None
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, path="/")
        return response


def _set_session(response: Response, secret: str, secure: bool) -> None:
    response.set_cookie(
        COOKIE,
        secret,
        max_age=SESSION_HOURS * 3600,
        httponly=True,
        samesite="lax",
        secure=secure,
        path="/",
    )
