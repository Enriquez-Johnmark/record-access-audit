from datetime import timedelta

import pytest

from record_access_audit.demo import DemoConfigError, DemoSettings, mail_target


@pytest.mark.parametrize(
    "url",
    [None, "", "http://127.0.0.1:8025", "http://localhost:8025", "http://[::1]:8025", "http://mailpit:8025"],
)
def test_k3_demo_mode_accepts_a_mailpit_on_this_computer_or_no_mail(url: str | None) -> None:
    assert mail_target(url) == (url or None)


@pytest.mark.parametrize(
    "url", ["https://mail.example.com", "http://10.0.0.5:8025", "http://203.0.113.7:8025", "smtp://127.0.0.1"]
)
def test_k3_demo_mode_refuses_to_start_when_email_could_reach_someone(url: str) -> None:
    with pytest.raises(DemoConfigError, match="Mailpit on this computer"):
        mail_target(url)


def test_k3_the_demo_settings_have_defaults_and_refuse_nonsense() -> None:
    assert DemoSettings.from_env({}) == DemoSettings(
        daily_summaries=200, reset_cooldown=timedelta(minutes=10), nightly_hour=3
    )
    assert DemoSettings.from_env(
        {"DEMO_DAILY_SUMMARIES": "5", "DEMO_RESET_COOLDOWN_MINUTES": "0", "DEMO_NIGHTLY_RESET_HOUR": "23"}
    ) == DemoSettings(daily_summaries=5, reset_cooldown=timedelta(0), nightly_hour=23)
    for bad in (
        {"DEMO_DAILY_SUMMARIES": "-1"},
        {"DEMO_NIGHTLY_RESET_HOUR": "24"},
        {"DEMO_RESET_COOLDOWN_MINUTES": "ten"},
    ):
        with pytest.raises(DemoConfigError):
            DemoSettings.from_env(bad)
