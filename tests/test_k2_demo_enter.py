from record_access_audit.demo import DEFAULT_PASSWORD as PASSWORD
from record_access_audit.demo import Demo
from tests.support.api import demo_api


def test_k2_each_demo_account_logs_in_with_its_email_and_the_demo_password_and_no_email(
    demo: Demo, db_url: str
) -> None:
    client = demo_api(db_url, demo)
    status = client.get("/api/demo").json()
    assert [(a["account"], a["name"], a["email"]) for a in status["accounts"]] == [
        ("privacy-officer", "Alex Example", "privacy@clinic.example.test"),
        ("administrator", "Example Administrator", "admin@clinic.example.test"),
        ("patient", "Aaron Quintero", "aaron.quintero.p289@example.test"),
    ]
    assert status["password"] == PASSWORD
    assert status["log_until"] == "2026-10-27"
    assert status["live"] == {"on": False, "used": 0, "limit": 200, "model": status["live"]["model"]}

    # Typed as a visitor might: any case, spaces around it.
    officer = client.post(
        "/api/demo/login", json={"email": " Privacy@Clinic.example.test ", "password": PASSWORD}
    )
    assert officer.status_code == 200
    assert officer.json() == {"who": "user"}
    assert client.get("/api/me").json()["role"] == "privacy officer"
    assert len(client.get("/api/queue").json()) == 21
    client.cookies.clear()

    login = {"email": "admin@clinic.example.test", "password": PASSWORD}
    assert client.post("/api/demo/login", json=login).status_code == 200
    assert client.get("/api/me").json()["role"] == "administrator"
    logins = client.get("/api/activity", params={"action": "login"}).json()
    assert [(e["actor"], e["details"]) for e in logins][:2] == [
        ("admin@clinic.example.test", {"demo": True}),
        ("privacy@clinic.example.test", {"demo": True}),
    ]
    client.cookies.clear()

    login = {"email": "aaron.quintero.p289@example.test", "password": PASSWORD}
    patient = client.post("/api/demo/login", json=login)
    assert patient.json() == {"who": "patient"}
    report = client.get("/api/report").json()
    assert report["patient"] == "Aaron Quintero"
    assert [look["role"] for look in report["looks"]] == ["nurse", "nurse", "nurse"]


def test_k2_the_one_click_entry_is_gone(demo: Demo, db_url: str) -> None:
    client = demo_api(db_url, demo)
    for account in ("privacy-officer", "administrator", "patient"):
        assert client.post(f"/api/demo/enter/{account}").status_code == 404
    assert client.get("/api/me").status_code == 401


def test_k2_the_patients_demo_address_is_his_address_in_the_made_up_clinic(demo: Demo) -> None:
    with demo.pool.connection() as conn:
        row = conn.execute("select email from patients where id = 'P-289'").fetchone()
    assert row is not None
    assert row["email"] == "aaron.quintero.p289@example.test"
