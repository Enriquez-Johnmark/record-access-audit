import json

from record_access_audit.audit_run import run_rules
from record_access_audit.made_up.generate import generate
from record_access_audit.model.client import RecordedSummariser, recording_key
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
