from collections import defaultdict
from dataclasses import replace
from datetime import date
from typing import Any

import httpx
import pytest

from record_access_audit.clock import FixedClock
from record_access_audit.core.records import Address, Patient
from record_access_audit.demo import Demo, MadeUpOnlyError
from record_access_audit.fhir.build import resources
from record_access_audit.fhir.client import FhirServer
from record_access_audit.made_up.generate import generate
from tests.support.api import demo_api, demo_log_in
from tests.support.demo import make_demo


def serving(extra: list[Patient]) -> FhirServer:
    """A FHIR server holding the made-up clinic and the given patients."""
    clinic = generate().clinic
    by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for resource in resources(replace(clinic, patients=clinic.patients + tuple(extra))):
        by_type[resource["resourceType"]].append(resource)

    def answer(request: httpx.Request) -> httpx.Response:
        kind = request.url.path.rsplit("/", 1)[1]
        entries = [{"resource": r} for r in by_type[kind]]
        return httpx.Response(200, json={"resourceType": "Bundle", "entry": entries})

    return FhirServer("http://fhir.test/fhir", transport=httpx.MockTransport(answer))


SOMEONE = Patient(
    "P-901", "Someone", "Else", date(1970, 1, 1), Address("1 Other Road", "Elsewhere", "99999"), None
)


def test_k7_a_fhir_server_holding_anyone_else_is_refused_and_the_demo_stays(
    demo: Demo, db_url: str, demo_clock: FixedClock
) -> None:
    current = demo.url
    other = make_demo(db_url, demo_clock, serving([SOMEONE]))
    other.open()
    try:
        demo_clock.at += other.settings.reset_cooldown
        with pytest.raises(MadeUpOnlyError, match="P-901"):
            other.reset("visitor")
        assert other.url == current
    finally:
        other.close()


def test_k7_the_made_up_clinic_alone_is_taken_in(db_url: str, demo_clock: FixedClock) -> None:
    made_up = make_demo(db_url, demo_clock, serving([]))
    made_up.open()
    try:
        assert made_up.url
    finally:
        made_up.drop_all()


def test_k7_the_administrators_read_in_the_demo_refuses_a_server_holding_anyone_else(
    demo: Demo, db_url: str, demo_clock: FixedClock
) -> None:
    other = make_demo(db_url, demo_clock, serving([SOMEONE]))
    other.open()
    try:
        client = demo_api(db_url, other)
        demo_log_in(client, "administrator")
        refused = client.post("/api/run")
        assert refused.status_code == 502
        assert "P-901" in refused.json()["detail"]
        assert len(client.get("/api/activity", params={"action": "log.loaded"}).json()) == 1
    finally:
        other.close()
