import json
from datetime import datetime, timedelta

from record_access_audit.audit_run import run_rules
from record_access_audit.clock import FixedClock
from record_access_audit.demo import DemoSummariser, LiveLimit
from record_access_audit.made_up.generate import TZ, generate
from record_access_audit.model.client import RecordedSummariser, Summariser, recording_key
from record_access_audit.model.request import MODEL, SummaryRequest
from record_access_audit.store.db import Db
from record_access_audit.summaries import facts_for_case, latest_summary, summarise_open
from tests.support.stored import stored

FACTS = generate().clinic.facts
GOOD = json.dumps({"summary": [{"text": "The case's facts are listed.", "facts": [1]}], "to_check": []})


class Live:
    """A stand-in for live Claude."""

    model = MODEL

    def answer(self, request: SummaryRequest) -> str:
        return GOOD

    def source_of(self, request: SummaryRequest) -> str:
        return "live"


class Unsaid:
    """A model that doesn't say whether it is live."""

    model = MODEL

    def answer(self, request: SummaryRequest) -> str:
        return GOOD


def cases(db: Db) -> list[int]:
    return [int(r["id"]) for r in db.execute("select id from cases order by id").fetchall()]  # type: ignore[arg-type]


def test_k4_each_summary_records_whether_it_was_written_live_or_recorded(db: Db) -> None:
    clock = stored(db)
    run_rules(db, clock, FACTS)
    summarise_open(db, clock, Live(), FACTS)
    assert {s.source for case in cases(db) if (s := latest_summary(db, case))} == {"live"}


def test_k4_a_recorded_answer_is_stored_as_recorded(db: Db) -> None:
    clock = stored(db)
    run_rules(db, clock, FACTS)
    answers = {
        recording_key(SummaryRequest.for_facts(facts_for_case(db, clock, FACTS, case))): GOOD
        for case in cases(db)
    }
    assert summarise_open(db, clock, RecordedSummariser(answers, MODEL), FACTS) == {"shown": 34}
    assert {s.source for case in cases(db) if (s := latest_summary(db, case))} == {"recorded"}


def test_k4_a_summary_from_a_model_that_does_not_say_has_no_source(db: Db) -> None:
    clock = stored(db)
    run_rules(db, clock, FACTS)
    summarise_open(db, clock, Unsaid(), FACTS)
    assert {s.source for case in cases(db) if (s := latest_summary(db, case))} == {None}


class Counted:
    """Live Claude, counting its calls; it can be made to fail."""

    model = MODEL

    def __init__(self, fail: bool = False) -> None:
        self.calls = 0
        self.fail = fail

    def answer(self, request: SummaryRequest) -> str:
        self.calls += 1
        if self.fail:
            raise TimeoutError("no answer in time")
        return GOOD


RECORDED = json.dumps({"summary": [{"text": "Recorded.", "facts": [1]}], "to_check": []})


def requests(n: int) -> list[SummaryRequest]:
    return [SummaryRequest.for_facts([f"Staff member S-{i:03d}'s role is nurse."]) for i in range(n)]


def demo_model(
    db_url: str, clock: FixedClock, live: Summariser | None, per_day: int
) -> tuple[DemoSummariser, LiveLimit]:
    limit = LiveLimit(db_url, clock, per_day)
    recorded = RecordedSummariser({recording_key(r): RECORDED for r in requests(5)}, MODEL)
    return DemoSummariser(live, recorded, limit.take), limit


def test_k4_live_summaries_stop_at_the_days_limit_and_start_again_the_next_day(db_url: str) -> None:
    # 23:30 in the clinic's time zone: its day ends in half an hour.
    clock = FixedClock(datetime(2026, 11, 28, 23, 30, tzinfo=TZ))
    live = Counted()
    model, limit = demo_model(db_url, clock, live, per_day=2)
    asked = requests(3)
    assert [model.answer(r) for r in asked] == [GOOD, GOOD, RECORDED]
    assert [model.source_of(r) for r in asked] == ["live", "live", "recorded"]
    assert (live.calls, limit.used()) == (2, 2)
    clock.at += timedelta(hours=1)
    assert limit.used() == 0
    assert model.answer(requests(4)[3]) == GOOD
    assert live.calls == 3


def test_k4_when_claude_fails_the_recorded_answer_is_used(db_url: str) -> None:
    clock = FixedClock(datetime(2026, 11, 28, 9, tzinfo=TZ))
    model, _ = demo_model(db_url, clock, Counted(fail=True), per_day=200)
    first = requests(1)[0]
    assert model.answer(first) == RECORDED
    assert model.source_of(first) == "recorded"


def test_k4_without_a_key_every_summary_is_the_recorded_answer(db_url: str) -> None:
    clock = FixedClock(datetime(2026, 11, 28, 9, tzinfo=TZ))
    model, limit = demo_model(db_url, clock, None, per_day=200)
    assert model.answer(requests(1)[0]) == RECORDED
    assert limit.used() == 0
