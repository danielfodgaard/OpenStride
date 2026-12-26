"""Garmin's real client over a fake session: what the agents can ask, and that the key never travels."""
import base64
import json
import logging
import stat

import pytest
from fastapi.testclient import TestClient

from app import agent_api, config, garmin, ops, workspace
from app.garmin import GarminError, PersonalApi
from app.hub import hub
from app.runtime.base import TurnRequest
from app.runtime.claude_sdk import environment
from app.runtime.hooks import Policy
from tests.test_cli import run_cli

FAKE_KEY = "fake-personal-key-zebra"


def jwt(n):
    body = base64.urlsafe_b64encode(json.dumps({"exp": 4102444800, "n": n}).encode()).decode().rstrip("=")
    return f"h.{body}.s"


class Response:
    def __init__(self, status=200, text="", data=None):
        self.status_code, self.text, self.data, self.content, self.ok = status, text, data, b"x", status < 400

    def json(self):
        return self.data


class FakeSession:
    """Stands in for requests.Session under Garmin's official client."""

    def __init__(self):
        self.posts, self.gets, self.failures = [], [], []

    def post(self, url, headers, timeout):
        self.posts.append((url, headers))
        return Response(text=jwt(len(self.posts)))

    def get(self, url, headers, params, timeout):
        self.gets.append((url.split("garmin.com")[1], headers, params))
        if self.failures:
            return Response(self.failures.pop(0), text=f"echoing {FAKE_KEY}")
        return Response(data={"asked": url})


@pytest.fixture
def session(ws, monkeypatch):
    monkeypatch.setenv(garmin.KEY_ENV, FAKE_KEY)
    config.reload()
    fake = FakeSession()
    monkeypatch.setattr("requests.Session", lambda: fake)
    return fake


def test_a_key_is_enough_and_the_old_settings_still_count(monkeypatch):
    assert config.load().garmin_sync == "off" and not garmin.connected()
    monkeypatch.setenv(garmin.KEY_ENV, FAKE_KEY)
    assert config.load().garmin_sync == "personal_api"
    for mode, expected in (("off", "off"), ("personal_api", "personal_api"), ("unofficial", "personal_api")):
        monkeypatch.setenv("GARMIN_MODE", mode)
        assert config.load().garmin_sync == expected
    monkeypatch.setenv("GARMIN_SYNC", "off")
    assert config.load().garmin_sync == "off"
    monkeypatch.setenv("GARMIN_SYNC", "sometimes")
    with pytest.raises(ValueError):
        config.load()
    monkeypatch.setenv("GARMIN_SYNC", "personal_api")
    monkeypatch.setenv("OPENSTRIDE_DEMO", "1")
    assert config.load().garmin_sync == "off"


def test_every_query_reaches_garmin_with_the_real_client(session):
    for name, asked in garmin.QUERIES.items():
        reply = garmin.query(name, target="123" if asked.takes == "activity" else None)
        assert reply["query"] == name and reply["data"]["asked"].startswith("https://personal.connectapi.garmin.com/")
    assert len(session.gets) == len(garmin.QUERIES) and len(session.posts) == 1  # one token for them all
    assert session.posts[0][1]["Authorization"] == f"ApiKey {FAKE_KEY}"
    cache = workspace.state() / "secrets" / garmin.BEARER_FILE
    assert stat.S_IMODE(cache.stat().st_mode) == 0o600


def test_dates_and_filters_reach_garmin(session):
    assert garmin.query("stress")["from"] == "2026-11-19"  # a week, today included
    assert session.gets[-1][0].endswith("/2026-11-19/2026-11-25")
    garmin.query("sleep", start_date="2026-11-01", end_date="yesterday")
    assert session.gets[-1][2] == {"startDate": "2026-11-01", "endDate": "2026-11-24"}
    garmin.query("hrv-detail", day="yesterday")
    assert session.gets[-1][0].endswith("/hrv/2026-11-24")
    garmin.query("activities", start_date="2026-11-20", activity_type="running", limit=5, start=5)
    assert session.gets[-1][2] == {"start": 5, "limit": 5, "startDate": "2026-11-20", "endDate": "2026-11-25", "activityType": "running"}


@pytest.mark.parametrize("name,args", [
    ("password", {}), ("activity", {}), ("activity", {"target": "1/../../x"}), ("activity", {"target": "²"}), ("hrv-detail", {"day": "../x"}),
    ("sleep", {"day": "2026-11-20"}), ("hrv-detail", {"start_date": "2026-11-20"}), ("activities", {"limit": 5000}),
    ("stress", {"start_date": "2026-11-20", "end_date": "2026-11-10"}),
])
def test_a_bad_query_is_refused_before_garmin_is_asked(session, name, args):
    with pytest.raises(GarminError):
        garmin.query(name, **args)
    assert not session.gets and not session.posts


def test_a_401_mints_a_new_token_once_and_a_429_backs_off(session, monkeypatch):
    waits = []
    monkeypatch.setattr(garmin.time, "sleep", waits.append)
    session.failures = [401]
    garmin.query("steps")
    assert len(session.posts) == 2 and waits == []
    session.failures = [429]
    garmin.query("steps")
    assert waits == [5]
    session.failures = [429] * 3
    with pytest.raises(GarminError, match="rate limiting"):
        garmin.query("steps")


def test_errors_and_logs_never_carry_the_key(session, caplog):
    caplog.set_level(logging.DEBUG)
    for status, words in ((500, "HTTP 500"), (403, "refused the key"), (400, "shorter range")):
        session.failures = [status]
        with pytest.raises(GarminError, match=words) as caught:
            garmin.query("steps")
        assert FAKE_KEY not in str(caught.value) and caught.value.__cause__ is None
    assert FAKE_KEY not in caplog.text and jwt(1) not in caplog.text


def test_not_connected_says_what_to_set(ws):
    assert ops.garmin_query("coach")["connected"] is False
    with pytest.raises(ops.OpError, match=garmin.KEY_ENV):
        ops.garmin_query("coach", "sleep")
    assert "not connected" in garmin.setup_text()


def test_both_agents_can_ask_and_only_with_a_token(session):
    with TestClient(agent_api.create()) as api:
        body = {"args": {"query": "body-battery"}}
        assert api.post("/call/garmin_query", json=body).status_code == 401
        for role in ("coach", "analyst"):
            reply = api.post("/call/garmin_query", json=body, headers={"X-OpenStride-Token": hub.token_for(role)})
            assert reply.status_code == 200 and reply.json()["query"] == "body-battery"
        refused = api.post("/call/garmin_query", json={"args": {"query": "x"}}, headers={"X-OpenStride-Token": hub.token_for("coach")})
        assert refused.status_code == 422 and "sleep" in refused.json()["error"]


def test_the_command_passes_the_query_on_and_can_write_a_file(ws, monkeypatch):
    sent = []
    monkeypatch.setattr("app.cli.server", lambda method, path, body=None, timeout=120: sent.append((path, body)) or {"data": [1]})
    target = workspace.root() / "scratch" / "g.json"
    run_cli("garmin", "sleep", "--from", "2026-11-01", "-o", str(target))
    assert sent == [("/call/garmin_query", {"args": {"query": "sleep", "start_date": "2026-11-01"}})]
    assert json.loads(target.read_text()) == {"data": [1]}
    run_cli("garmin")
    assert sent[-1][1] == {"args": {}}


def test_the_guide_has_garmin_only_when_connected(ws, monkeypatch):
    assert "{{" not in workspace.guide_text() and "openstride garmin" not in workspace.guide_text()
    monkeypatch.setenv(garmin.KEY_ENV, FAKE_KEY)
    config.reload()
    text = workspace.guide_text()
    assert "{{" not in text and all(f"- `{name}" in text for name in garmin.QUERIES) and FAKE_KEY not in text


def test_doctor_reports_garmin_without_the_key(session):
    assert garmin.setup_text() == "connected, read-only"
    session.failures = []
    session.post = lambda url, headers, timeout: Response(401, text=FAKE_KEY)
    (workspace.state() / "secrets" / garmin.BEARER_FILE).unlink()
    text = garmin.setup_text()
    assert "refused the key" in text and FAKE_KEY not in text


def test_the_agents_shell_never_gets_the_key(session, tmp_path):
    policy = Policy(role="coach", workspace=workspace.root(), cwd=workspace.root())
    request = TurnRequest(prompt="", system_prompt="", policy=policy, model="m", token="t")
    assert environment(request)[garmin.KEY_ENV] == ""
