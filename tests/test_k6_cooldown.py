from datetime import datetime, timedelta

import pytest

from record_access_audit.clock import FixedClock
from record_access_audit.demo import Demo, ResetRefusedError
from record_access_audit.made_up.generate import TZ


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
