import json
import threading
import time

from record_access_audit.audit_run import run_rules
from record_access_audit.clock import FixedClock
from record_access_audit.fhir.client import FhirServer
from record_access_audit.made_up.generate import generate
from record_access_audit.model.request import MODEL, SummaryRequest
from record_access_audit.store.db import Db
from record_access_audit.summaries import summarise_open
from tests.support.api import demo_api, demo_log_in
from tests.support.demo import make_demo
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


class Live(Slow):
    def source_of(self, request: SummaryRequest) -> str:
        return "live"


def test_k8_after_a_reset_the_administrators_read_takes_in_the_rest_and_summarises_it_live(
    db_url: str, demo_clock: FixedClock, loaded_fhir: FhirServer
) -> None:
    live = Live()
    demo = make_demo(db_url, demo_clock, loaded_fhir, live=live)
    demo.open()
    try:
        client = demo_api(db_url, demo)
        demo_log_in(client, "administrator")
        run = client.post("/api/run").json()
        assert (run["new_cases"], run["summaries"]) == (13, {"shown": 13})
        assert live.most > 1
        # 21 summaries when the demo was made and 13 now, all live.
        assert client.get("/api/demo").json()["live"]["used"] == 34
        again = client.post("/api/run").json()
        assert (again["new_accesses"], again["new_cases"]) == (0, 0)
    finally:
        demo.drop_all()
