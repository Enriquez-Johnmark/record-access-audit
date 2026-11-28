"""The public live demo (M7), only when `DEMO_MODE=1`: its settings, where its
email may go, live Claude with a daily limit, and Reset demo, which replaces
the whole demo database because six of its tables are append-only."""

import ipaddress
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlparse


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
