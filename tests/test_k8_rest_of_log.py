import json
import threading
import time

from record_access_audit.audit_run import run_rules
from record_access_audit.made_up.generate import generate
from record_access_audit.model.request import MODEL, SummaryRequest
from record_access_audit.store.db import Db
from record_access_audit.summaries import summarise_open
from tests.support.stored import stored

FACTS = generate().clinic.facts
GOOD = json.dumps({"summary": [{"text": "The case's facts are listed.", "facts": [1]}], "to_check": []})


class Slow:
    """A model that takes a moment to answer and notes how many it answers at once."""

    model = MODEL

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._now = 0
        self.most = 0

    def answer(self, request: SummaryRequest) -> str:
        with self._lock:
            self._now += 1
            self.most = max(self.most, self._now)
        time.sleep(0.02)
        with self._lock:
            self._now -= 1
        return GOOD


def test_k8_summaries_are_asked_for_several_at_a_time_and_stored_as_before(db: Db) -> None:
    clock = stored(db)
    run_rules(db, clock, FACTS)
    model = Slow()
    assert summarise_open(db, clock, model, FACTS, workers=4) == {"shown": 34}
    assert 1 < model.most <= 4
    statuses = db.execute("select count(*) as n from summaries where status = 'shown'").fetchone()
    assert statuses is not None
    assert statuses["n"] == 34
    assert summarise_open(db, clock, model, FACTS, workers=4) == {}
