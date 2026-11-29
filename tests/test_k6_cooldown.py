from datetime import datetime, timedelta

import pytest

from record_access_audit.clock import FixedClock
from record_access_audit.demo import Demo, ResetRefusedError
from record_access_audit.made_up.generate import TZ
from tests.support.api import demo_api, demo_log_in


def test_k6_a_reset_within_the_cooldown_is_refused_saying_when_the_next_is_possible(
    demo: Demo, demo_clock: FixedClock
) -> None:
    made = demo.current.created_at
    assert demo.next_reset_at() == made + timedelta(minutes=10)
    demo_clock.at += timedelta(minutes=9)
    with pytest.raises(ResetRefusedError) as refused:
        demo.reset("visitor")
    assert refused.value.next_at == made + timedelta(minutes=10)
    assert demo.current.created_at == made
    demo_clock.at += timedelta(minutes=1)
    assert demo.reset("visitor").created_at == demo_clock.at


def test_k6_the_demo_resets_itself_each_night_from_the_clock(demo: Demo, demo_clock: FixedClock) -> None:
    # Made at 10:00 on 28 November; the nightly reset is at 03:00 at the clinic.
    assert demo.tick() is False
    demo_clock.at = datetime(2026, 11, 29, 2, 59, tzinfo=TZ)
    assert demo.tick() is False
    demo_clock.at = datetime(2026, 11, 29, 3, 0, tzinfo=TZ)
    assert demo.tick() is True
    assert demo.current.created_by == "nightly reset"
    assert demo.tick() is False


def test_k6_the_reset_button_says_when_the_next_reset_is_possible_and_then_logs_everyone_out(
    demo: Demo, db_url: str, demo_clock: FixedClock
) -> None:
    client = demo_api(db_url, demo)
    demo_log_in(client, "privacy-officer")
    assert client.get("/api/demo").json()["reset"]["possible"] is False
    demo_clock.at += timedelta(minutes=7, seconds=30)
    refused = client.post("/api/demo/reset")
    assert refused.status_code == 429
    assert refused.json()["detail"].endswith("the next reset is possible in 3 minutes.")
    assert client.get("/api/me").status_code == 200
    demo_clock.at += timedelta(minutes=3)
    assert client.get("/api/demo").json()["reset"]["possible"] is True
    done = client.post("/api/demo/reset")
    assert done.status_code == 204
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/demo").json()["reset"]["made_at"] == demo_clock.at.isoformat()
