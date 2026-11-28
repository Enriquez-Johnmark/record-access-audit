"""The public live demo (M7), only when `DEMO_MODE=1`: its settings, where its
email may go, live Claude with a daily limit, and Reset demo, which replaces
the whole demo database because six of its tables are append-only."""

import ipaddress
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from record_access_audit.clock import Clock
from record_access_audit.core.records import CLINIC_TIME_ZONE
from record_access_audit.model.client import Source, Summariser, recording_key
from record_access_audit.model.request import SummaryRequest
from record_access_audit.store.db import Db, connect

TZ = ZoneInfo(CLINIC_TIME_ZONE)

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

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "DemoSettings":
        return cls(
            daily_summaries=_whole(env, "DEMO_DAILY_SUMMARIES", 200, 0, 100_000),
            reset_cooldown=timedelta(minutes=_whole(env, "DEMO_RESET_COOLDOWN_MINUTES", 10, 0, 24 * 60)),
            nightly_hour=_whole(env, "DEMO_NIGHTLY_RESET_HOUR", 3, 0, 23),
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
        self._clock = clock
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
                (clinic_day(self._clock.now()), self.per_day),
            ).fetchone()
        return row is not None

    def used(self) -> int:
        with connect(self._url) as db:
            row = db.execute(
                "select calls from demo_live_calls where day = %s", (clinic_day(self._clock.now()),)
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
