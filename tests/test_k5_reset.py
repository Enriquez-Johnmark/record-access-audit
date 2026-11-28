from typing import Any

import psycopg
import pytest

from record_access_audit.clock import FixedClock
from record_access_audit.demo import LOG_UNTIL, Demo
from record_access_audit.store.db import Db, connect
from tests.support.demo import make_demo


def databases(db: Db) -> set[str]:
    return {
        str(r["datname"])
        for r in db.execute(r"select datname from pg_database where datname like 'raa\_demo\_%'").fetchall()
    }


def counts(url: str) -> dict[str, Any]:
    with connect(url) as db:
        row = db.execute(
            "select (select count(*) from cases) as cases,"
            " (select count(distinct case_id) from summaries) as summarised,"
            " (select count(*) from users) as users,"
            " (select max(at) from accesses) as last_access,"
            " (select count(*) from audit_events where action = 'demo.reset') as resets"
        ).fetchone()
    assert row is not None
    return dict(row)


def test_k5_a_fresh_demo_has_the_log_to_the_cut_off_its_cases_summarised_and_the_demo_accounts(
    demo: Demo,
) -> None:
    found = counts(demo.url)
    assert found["cases"] == 21
    assert found["summarised"] == 21
    assert found["users"] == 2
    assert found["resets"] == 1
    assert found["last_access"] < LOG_UNTIL
    with connect(demo.url) as db:
        statuses = {r["status"] for r in db.execute("select status from summaries").fetchall()}
        sources = {r["source"] for r in db.execute("select source from summaries").fetchall()}
    assert statuses <= {"shown", "blocked"}
    # No key in the tests: every summary is Claude's recorded answer.
    assert sources == {"recorded"}


def test_k5_resetting_replaces_the_whole_database_and_never_changes_an_append_only_row(
    demo: Demo, db: Db, demo_clock: FixedClock
) -> None:
    old = demo.url
    with connect(old) as before:
        before.execute(
            "insert into decisions (case_id, outcome, reason, decided_by, decided_at)"
            " select min(id), 'appropriate', 'Reviewed in the demo.', 'visitor', now() from cases"
        )
    demo_clock.at += demo.settings.reset_cooldown
    demo.reset("visitor")
    assert demo.url != old
    # Other demos on this server (a developer's own) may have databases too.
    assert demo.url.rsplit("/", 1)[1] in databases(db)
    assert old.rsplit("/", 1)[1] not in databases(db)
    fresh = counts(demo.url)
    assert (fresh["cases"], fresh["summarised"], fresh["resets"]) == (21, 21, 1)
    with connect(demo.url) as after:
        assert after.execute("select count(*) as n from decisions").fetchone() == {"n": 0}
        # The new database's append-only tables refuse a change as before.
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            after.execute("delete from audit_events")
    with pytest.raises(psycopg.OperationalError):
        connect(old)


def test_k5_the_app_keeps_the_current_demo_when_it_starts_again(
    demo: Demo, db_url: str, demo_clock: FixedClock
) -> None:
    # A migration added since the demo was made (here, the newest one, undone).
    with connect(demo.url) as db:
        db.execute("alter table summaries drop column source")
        db.execute("delete from schema_migrations where name = '006_summary_source.sql'")
    again = make_demo(db_url, demo_clock, demo.fhir)
    again.open()
    try:
        assert again.url == demo.url
        with connect(again.url) as db:
            assert db.execute("select count(source) as n from summaries").fetchone() == {"n": 0}
    finally:
        again.close()
