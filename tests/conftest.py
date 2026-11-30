import pytest


@pytest.fixture(autouse=True)
def _standins_by_default(monkeypatch, request):
    """Agent tests use the stand-in classifier unless a test opts in to the real (Person C) one."""
    if "real_classifier" not in request.keywords:
        monkeypatch.setenv("AGENT_STANDINS", "1")


def pytest_configure(config):
    config.addinivalue_line("markers", "real_classifier: use agent/classify.py (Person C's code)")
