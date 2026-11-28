"""A demo on a test control database, reading the made-up clinic from the
test FHIR server, with recorded answers for every case and no live Claude."""

from collections.abc import Iterator
from datetime import datetime

import pytest

from record_access_audit.clock import FixedClock
from record_access_audit.demo import Demo, DemoSettings
from record_access_audit.fhir.client import FhirServer
from record_access_audit.made_up.generate import TZ, generate
from record_access_audit.model.client import RecordedSummariser, Summariser

# Saturday 28 November 2026, 10:00 at the clinic.
NOW = datetime(2026, 11, 28, 10, 0, tzinfo=TZ)


def make_demo(
    control_url: str,
    clock: FixedClock,
    fhir: FhirServer,
    live: Summariser | None = None,
    settings: DemoSettings | None = None,
) -> Demo:
    return Demo(
        control_url,
        settings or DemoSettings(),
        clock,
        fhir,
        generate().clinic.facts,
        live=live,
        recorded=RecordedSummariser.from_file(),
    )


@pytest.fixture
def demo_clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def demo(db_url: str, demo_clock: FixedClock, loaded_fhir: FhirServer) -> Iterator[Demo]:
    made = make_demo(db_url, demo_clock, loaded_fhir)
    made.open()
    try:
        yield made
    finally:
        made.drop_all()
