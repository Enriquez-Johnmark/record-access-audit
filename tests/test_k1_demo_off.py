from record_access_audit.store.db import Db
from tests.support.api import api, log_in
from tests.support.people import OFFICER_EMAIL, officer_and_admin
from tests.support.stored import stored


def test_k1_without_demo_mode_no_demo_route_exists_and_logins_are_by_emailed_link(
    db: Db, db_url: str
) -> None:
    clock = stored(db)
    officer_and_admin(db)
    client, mail = api(db_url, clock)
    assert client.get("/api/demo").status_code == 404
    for account in ("privacy-officer", "administrator", "patient"):
        assert client.post(f"/api/demo/enter/{account}").status_code == 404
    demo_login = {"email": OFFICER_EMAIL, "password": "made-up-data"}
    assert client.post("/api/demo/login", json=demo_login).status_code == 404
    assert client.post("/api/demo/reset").status_code == 404
    assert client.get("/api/me").status_code == 401
    log_in(client, mail, OFFICER_EMAIL)
    assert client.get("/api/me").json()["role"] == "privacy officer"
