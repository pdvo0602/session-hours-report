import pytest

from session_report.note import NoCredentials


@pytest.fixture(autouse=True)
def no_real_claude(monkeypatch):
    """Claude is always faked in tests: the command's Claude call reports no credentials, even once signed in."""
    def no_credentials(prompt):
        raise NoCredentials()

    monkeypatch.setattr("session_report.__main__.ask_claude", no_credentials)
