"""The public live demo (M7), only when `DEMO_MODE=1`: its settings, where its
email may go, live Claude with a daily limit, and Reset demo, which replaces
the whole demo database because six of its tables are append-only."""

import hashlib
import hmac
import ipaddress
import logging
import secrets
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from functools import cache
from typing import Any, cast
from urllib.parse import urlparse, urlunparse
from zoneinfo import ZoneInfo

import psycopg
from psycopg import sql
from psycopg_pool import ConnectionPool
from pydantic import SecretStr

from record_access_audit.audit_run import store_and_run
from record_access_audit.clock import Clock
from record_access_audit.core.records import CLINIC_TIME_ZONE, Clinic, ClinicFacts
from record_access_audit.fhir.client import FhirServer
from record_access_audit.fhir.reader import ReadResult, read
from record_access_audit.made_up.generate import START, generate
from record_access_audit.model.client import RecordedSummariser, Source, Summariser, recording_key
from record_access_audit.model.request import SummaryRequest
from record_access_audit.people import add_user
from record_access_audit.store.audit import SYSTEM, record
from record_access_audit.store.db import Db, connect, migrate, open_pool
from record_access_audit.summaries import summarise_open

TZ = ZoneInfo(CLINIC_TIME_ZONE)

# A fresh demo has the log read up to the end of Tuesday 27 October: 21 cases
# for the privacy officer at once, and the rest for the administrator's read.
# Every case's facts at this cut-off are those of the full log, so Claude's
# recorded answers cover both.
LOG_UNTIL = START + timedelta(days=9)
PREFIX = "raa_demo_"
# The demo accounts: the tool's two users, and a made-up patient whose chart a
# nurse living at his address opened three times (a case in a fresh demo).
OFFICER = ("privacy@clinic.example.test", "Alex Example", "privacy officer")
ADMINISTRATOR = ("admin@clinic.example.test", "Example Administrator", "administrator")
PATIENT = "P-289"
PATIENT_EMAIL = "aaron.quintero.p289@example.test"  # his address in the made-up clinic
# Each demo account's address, by its name. All three log in with the demo
# password, which the login page shows: it opens only made-up data (K2).
ACCOUNTS: dict[str, str] = {
    "privacy-officer": OFFICER[0],
    "administrator": ADMINISTRATOR[0],
    "patient": PATIENT_EMAIL,
}
DEFAULT_PASSWORD = "made-up-data"  # noqa: S105  # published: it opens only made-up data
# Live summaries asked for at a time.
WORKERS = 8

# The demo's bookkeeping, in the control database (DATABASE_URL): which demo
# database is current, and the day's count of live Claude calls. Not the
# demo's own data, which lives in a database of its own.
CONTROL_TABLES = """
create table if not exists demo_databases (
    name text primary key,
    created_at timestamptz not null,
    created_by text not null,
    ready boolean not null default false
);
create table if not exists demo_live_calls (
    day date primary key,
    calls integer not null
);
"""


class DemoConfigError(ValueError):
    """The demo can't start with these settings."""


@dataclass(frozen=True)
class DemoSettings:
    daily_summaries: int = 200  # live Claude summaries a day, on the Clock's day in the clinic's time zone
    reset_cooldown: timedelta = timedelta(minutes=10)  # between one reset and the next
    nightly_hour: int = 3  # the hour of the nightly reset, in the clinic's time zone
    # The demo accounts' password (K2). Shown on the login page, but kept out of logs all the same.
    password: SecretStr = field(default_factory=lambda: SecretStr(DEFAULT_PASSWORD))

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "DemoSettings":
        return cls(
            daily_summaries=_whole(env, "DEMO_DAILY_SUMMARIES", 200, 0, 100_000),
            reset_cooldown=timedelta(minutes=_whole(env, "DEMO_RESET_COOLDOWN_MINUTES", 10, 0, 24 * 60)),
            nightly_hour=_whole(env, "DEMO_NIGHTLY_RESET_HOUR", 3, 0, 23),
            password=SecretStr(env.get("DEMO_PASSWORD", "").strip() or DEFAULT_PASSWORD),
        )


def _whole(env: Mapping[str, str], name: str, default: int, low: int, high: int) -> int:
    given = env.get(name, "").strip()
    if not given:
        return default
    try:
        value = int(given)
    except ValueError:
        raise DemoConfigError(f"{name} must be a whole number, not {given!r}") from None
    if not low <= value <= high:
        raise DemoConfigError(f"{name} must be from {low} to {high}, not {value}")
    return value


def demo_account(email: str, password: str, demo_password: SecretStr) -> str | None:
    """The demo account that `email` and `password` log in to, if any (K2, K9).
    The address is read as a visitor might type it (any case, spaces around
    it). Every comparison is made, each in constant time, so the answer takes
    as long whichever part is wrong; nothing is read from the database."""
    typed = email.strip().lower()
    password_matches = _same(password, demo_password.get_secret_value())
    found: str | None = None
    for account, address in ACCOUNTS.items():
        if _same(typed, address) and found is None:
            found = account
    return found if password_matches else None


def _same(a: str, b: str) -> bool:
    """Whether `a` and `b` are the same, in time that depends on neither where
    they differ nor their lengths: their SHA-256 digests are compared."""
    return hmac.compare_digest(hashlib.sha256(a.encode()).digest(), hashlib.sha256(b.encode()).digest())


def mail_target(mailpit_url: str | None) -> str | None:
    """Where the demo's email may go: a Mailpit on this computer (or a
    single-name host beside it, such as a Compose service), or nowhere (None).
    Anything else could reach a real person, so the demo refuses to start (K3)."""
    if not mailpit_url:
        return None
    parsed = urlparse(mailpit_url)
    host = parsed.hostname or ""
    if parsed.scheme in ("http", "https") and (
        _loopback(host) or (host and "." not in host and ":" not in host)
    ):
        return mailpit_url
    raise DemoConfigError(
        f"demo mode sends email only to a Mailpit on this computer, or nowhere; MAILPIT_URL is {mailpit_url}"
    )


def _loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def clinic_day(at: datetime) -> date:
    return at.astimezone(TZ).date()


def ensure_control(db: Db) -> None:
    db.execute(CONTROL_TABLES)  # type: ignore[arg-type]  # our own fixed statements


class LiveLimit:
    """The day's live Claude calls, counted in the control database on the
    Clock's day in the clinic's time zone, so a restart can't reset it (K4)."""

    def __init__(self, control_url: str, clock: Clock, per_day: int) -> None:
        self._url = control_url
        self.clock = clock
        self.per_day = per_day
        with connect(control_url) as db:
            ensure_control(db)

    def take(self) -> bool:
        """Counts one live call if the day's limit allows it."""
        if self.per_day <= 0:
            return False
        with connect(self._url) as db:
            row = db.execute(
                "insert into demo_live_calls (day, calls) values (%s, 1)"
                " on conflict (day) do update set calls = demo_live_calls.calls + 1"
                " where demo_live_calls.calls < %s returning calls",
                (clinic_day(self.clock.now()), self.per_day),
            ).fetchone()
        return row is not None

    def used(self) -> int:
        with connect(self._url) as db:
            row = db.execute(
                "select calls from demo_live_calls where day = %s", (clinic_day(self.clock.now()),)
            ).fetchone()
        return int(row["calls"]) if row else 0  # type: ignore[arg-type]


class DemoSummariser:
    """Live Claude while the day's limit allows; otherwise, or when the live
    call fails, Claude's recorded answer for the same request (K4). With
    neither, the error stands and the case shows its facts alone (C3)."""

    def __init__(self, live: Summariser | None, recorded: Summariser, take: Callable[[], bool]) -> None:
        self._live = live
        self._recorded = recorded
        self._take = take
        self._sources: dict[str, Source] = {}
        self._lock = threading.Lock()
        self.model = recorded.model

    def answer(self, request: SummaryRequest) -> str:
        if self._live is not None and self._take():
            try:
                raw = self._live.answer(request)
            except Exception:  # an API error or a timeout: the recorded answer instead
                raw = ""
            if raw:
                self._note(request, "live")
                return raw
        raw = self._recorded.answer(request)
        self._note(request, "recorded")
        return raw

    def source_of(self, request: SummaryRequest) -> Source | None:
        with self._lock:
            return self._sources.get(recording_key(request))

    def _note(self, request: SummaryRequest, source: Source) -> None:
        with self._lock:
            self._sources[recording_key(request)] = source


class MadeUpOnlyError(ValueError):
    """The FHIR server holds someone the made-up clinic doesn't (K7)."""


class ResetRefusedError(Exception):
    """Too soon after the last reset (K6)."""

    def __init__(self, next_at: datetime) -> None:
        super().__init__(f"the next reset is possible at {next_at.isoformat()}")
        self.next_at = next_at


class ResetRunningError(Exception):
    """A reset is already under way."""


@cache
def _made_up() -> tuple[frozenset[tuple[str, str, str]], frozenset[tuple[str, str, str]], frozenset[str]]:
    clinic = generate().clinic
    return (
        frozenset((s.id, s.given, s.family) for s in clinic.staff),
        frozenset((p.id, p.given, p.family) for p in clinic.patients),
        frozenset(a.id for a in clinic.accesses),
    )


def check_made_up(clinic: Clinic) -> None:
    """Refuses a clinic with any staff member, patient or access the generator didn't write (K7)."""
    staff, patients, accesses = _made_up()
    strangers = sorted(
        [s.id for s in clinic.staff if (s.id, s.given, s.family) not in staff]
        + [p.id for p in clinic.patients if (p.id, p.given, p.family) not in patients]
        + [a.id for a in clinic.accesses if a.id not in accesses]
    )
    if strangers:
        shown = ", ".join(strangers[:5]) + (" and others" if len(strangers) > 5 else "")
        raise MadeUpOnlyError(f"the FHIR server holds people or accesses not in the made-up clinic: {shown}")


@dataclass(frozen=True)
class DemoDatabase:
    name: str
    created_at: datetime
    created_by: str


class Demo:
    """The current demo database and its pool, and Reset demo (K5, K6). The
    app reads `pool` on every request, so a reset switches every later request
    to the new database."""

    def __init__(
        self,
        control_url: str,
        settings: DemoSettings,
        clock: Clock,
        fhir: FhirServer,
        facts: ClinicFacts,
        live: Summariser | None,
        recorded: Summariser | None = None,
    ) -> None:
        self.settings = settings
        self.fhir = fhir
        self.live_on = live is not None
        self._control = control_url
        self.clock = clock
        self._facts = facts
        self.limit = LiveLimit(control_url, clock, settings.daily_summaries)
        self.summariser = DemoSummariser(live, recorded or RecordedSummariser.from_file(), self.limit.take)
        self._lock = threading.Lock()
        self._pool: ConnectionPool[Any] | None = None
        self._current: DemoDatabase | None = None

    @property
    def pool(self) -> "ConnectionPool[Any]":
        if self._pool is None:
            raise RuntimeError("the demo isn't open")
        return self._pool

    @property
    def current(self) -> DemoDatabase:
        if self._current is None:
            raise RuntimeError("the demo isn't open")
        return self._current

    @property
    def url(self) -> str:
        return self._url(self.current.name)

    def open(self) -> None:
        """Serves the newest finished demo database, or makes one; drops any
        left half-made, or left behind, by a crash."""
        with self._lock:
            with connect(self._control) as db:
                rows = db.execute(
                    "select name, created_at, created_by, ready from demo_databases order by created_at, name"
                ).fetchall()
                existing = _existing(db)
            ready = [
                DemoDatabase(str(r["name"]), r["created_at"], str(r["created_by"]))
                for r in rows
                if r["ready"] and r["name"] in existing
            ]
            current = ready[-1] if ready else self._build("start")
            with connect(self._url(current.name)) as db:
                migrate(db)  # a migration released since this demo was made
            self._switch(current)
            for row in rows:
                if row["name"] != current.name:
                    self._drop(str(row["name"]))

    def reset(self, actor: str, *, force: bool = False) -> DemoDatabase:
        """Replaces the demo database with a fresh one; refused within the
        cooldown unless `force` (the nightly reset)."""
        if not self._lock.acquire(blocking=False):
            raise ResetRunningError("a reset is already under way")
        try:
            next_at = self.next_reset_at()
            if not force and next_at is not None and self.clock.now() < next_at:
                raise ResetRefusedError(next_at)
            old = self._current
            fresh = self._build(actor)
            self._switch(fresh)
            if old is not None:
                self._drop(old.name)
            return fresh
        finally:
            self._lock.release()

    def read_clinic(self) -> ReadResult:
        """The clinic from the demo's FHIR server, refused unless it is the made-up one (K7)."""
        result = read(self.fhir.fetch_clinic(), self._facts)
        check_made_up(result.clinic)
        return result

    def next_reset_at(self) -> datetime | None:
        return self._current.created_at + self.settings.reset_cooldown if self._current else None

    def nightly_due(self) -> bool:
        """Whether the current demo was made before the latest nightly reset time."""
        if self._current is None:
            return False
        now = self.clock.now().astimezone(TZ)
        latest = datetime.combine(now.date(), time(self.settings.nightly_hour), tzinfo=TZ)
        if now < latest:
            latest -= timedelta(days=1)
        return self._current.created_at < latest

    def tick(self) -> bool:
        """The nightly reset, called once a minute; True if it reset."""
        if not self.nightly_due():
            return False
        try:
            self.reset("nightly reset", force=True)
        except ResetRunningError:
            return False
        return True

    def close(self) -> None:
        if self._pool is not None:
            self._pool.close()
            self._pool = None

    def drop_all(self) -> None:
        """Closes the demo and drops every demo database it knows (for tests)."""
        self.close()
        with connect(self._control) as db:
            names = [str(r["name"]) for r in db.execute("select name from demo_databases").fetchall()]
        for name in names:
            self._drop(name)

    def _url(self, name: str) -> str:
        return urlunparse(urlparse(self._control)._replace(path=f"/{name}"))

    def _switch(self, to: DemoDatabase) -> None:
        old = self._pool
        self._pool = open_pool(self._url(to.name))
        self._current = to
        if old is not None:
            old.close(timeout=5)

    def _build(self, actor: str) -> DemoDatabase:
        now = self.clock.now()
        # The time only orders the names; the random part keeps them apart.
        name = f"{PREFIX}{now.astimezone(TZ):%Y%m%d%H%M%S}_{secrets.token_hex(3)}"
        with connect(self._control) as control:
            control.execute(
                "insert into demo_databases (name, created_at, created_by) values (%s, %s, %s)",
                (name, now, actor),
            )
            control.execute(sql.SQL("create database {}").format(sql.Identifier(name)))
        try:
            with connect(self._url(name)) as db:
                self._fill(db, name, actor)
        except BaseException:
            self._drop(name)
            raise
        with connect(self._control) as control:
            control.execute("update demo_databases set ready = true where name = %s", (name,))
        return DemoDatabase(name, now, actor)

    def _fill(self, db: Db, name: str, actor: str) -> None:
        migrate(db)
        for email, person, role in (OFFICER, ADMINISTRATOR):
            add_user(db, email, person, cast(Any, role))
        result = self.read_clinic()
        record(
            db,
            at=self.clock.now(),
            actor=actor,
            action="demo.reset",
            subject_type="demo",
            subject_id=name,
            details={"log_until": LOG_UNTIL.isoformat()},
        )
        kept = replace(result.clinic, accesses=tuple(a for a in result.clinic.accesses if a.at < LOG_UNTIL))
        store_and_run(db, self.clock, ReadResult(kept, result.refused), self.fhir.base_url, self._facts)
        summarise_open(db, self.clock, self.summariser, self._facts, actor=SYSTEM, workers=WORKERS)

    def _drop(self, name: str) -> None:
        try:
            with connect(self._control) as control:
                control.execute(
                    sql.SQL("drop database if exists {} with (force)").format(sql.Identifier(name))
                )
                control.execute("delete from demo_databases where name = %s", (name,))
        except psycopg.Error as error:  # left for the next start to drop
            logging.getLogger(__name__).warning("dropping %s failed: %s", name, type(error).__name__)


def _existing(db: Db) -> set[str]:
    pattern = PREFIX.replace("_", "\\_") + "%"  # "_" alone would match any character
    rows = db.execute("select datname from pg_database where datname like %s", (pattern,)).fetchall()
    return {str(r["datname"]) for r in rows}
