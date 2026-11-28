from record_access_audit.demo import Demo
from tests.support.api import demo_api


def test_k2_each_demo_account_enters_with_one_click_and_no_email(demo: Demo, db_url: str) -> None:
    client = demo_api(db_url, demo)
    status = client.get("/api/demo").json()
    assert [(a["account"], a["name"]) for a in status["accounts"]] == [
        ("privacy-officer", "Alex Example"),
        ("administrator", "Example Administrator"),
        ("patient", "Aaron Quintero"),
    ]
    assert status["log_until"] == "2026-10-27"
    assert status["live"] == {"on": False, "used": 0, "limit": 200, "model": status["live"]["model"]}

    assert client.post("/api/demo/enter/privacy-officer").status_code == 200
    assert client.get("/api/me").json()["role"] == "privacy officer"
    assert len(client.get("/api/queue").json()) == 21
    client.cookies.clear()

    assert client.post("/api/demo/enter/administrator").status_code == 200
    assert client.get("/api/me").json()["role"] == "administrator"
    logins = client.get("/api/activity", params={"action": "login"}).json()
    assert [(e["actor"], e["details"]) for e in logins][:2] == [
        ("admin@clinic.example.test", {"demo": True}),
        ("privacy@clinic.example.test", {"demo": True}),
    ]
    client.cookies.clear()

    assert client.post("/api/demo/enter/patient").status_code == 200
    report = client.get("/api/report").json()
    assert report["patient"] == "Aaron Quintero"
    assert [look["role"] for look in report["looks"]] == ["nurse", "nurse", "nurse"]
    assert client.post("/api/demo/enter/nobody").status_code == 404
