import pytest

from record_access_audit.demo import OFFICER, Demo, DemoSettings, demo_account
from tests.support.api import demo_api

REFUSED = "That email and password don't match a demo account."


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("privacy@clinic.example.test", "not-the-password"),
        ("privacy@clinic.example.test", ""),
        ("privacy@clinic.example.test", "made-up-data "),
        ("someone@clinic.example.test", "made-up-data"),
        ("", "made-up-data"),
    ],
)
def test_k9_a_demo_login_that_matches_no_demo_account_is_refused_saying_so(
    demo: Demo, db_url: str, email: str, password: str
) -> None:
    client = demo_api(db_url, demo)
    refused = client.post("/api/demo/login", json={"email": email, "password": password})
    assert refused.status_code == 401
    assert refused.json()["detail"] == REFUSED
    assert "set-cookie" not in refused.headers
    assert client.get("/api/me").status_code == 401


def test_k9_a_refused_demo_login_reads_nothing_from_the_database(demo: Demo, db_url: str) -> None:
    client = demo_api(db_url, demo)
    demo.close()  # any database read would now fail
    refused = client.post("/api/demo/login", json={"email": OFFICER[0], "password": "guess"})
    assert refused.status_code == 401


def test_k9_the_demo_password_is_a_setting_kept_out_of_logs() -> None:
    assert DemoSettings().password.get_secret_value() == "made-up-data"
    chosen = DemoSettings.from_env({"DEMO_PASSWORD": " another-one "})
    assert chosen.password.get_secret_value() == "another-one"
    assert "another-one" not in repr(chosen)
    assert demo_account(OFFICER[0], "another-one", chosen.password) == "privacy-officer"
    assert demo_account(OFFICER[0], "made-up-data", chosen.password) is None
