"""The freshness check, with a stand-in for the server."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from merl import freshness, store

NOW = datetime(2026, 10, 20, 12, 0, tzinfo=UTC)


@pytest.fixture
def ops(warehouse, monkeypatch):
    monkeypatch.setattr(freshness, "ALERTS", warehouse / "alerts.log")
    monkeypatch.delenv("MERL_ALERT_WEBHOOK", raising=False)
    with store.connect() as con:
        con.execute("insert into ops.builds values (?, true, ?)", [NOW - timedelta(minutes=10), NOW - timedelta(minutes=50)])
    return warehouse


def test_passes_when_nothing_is_waiting(ops):
    result = freshness.check(lambda after: [], now=NOW, target=30)
    assert result["met"] and result["lag_minutes"] == 0
    assert not (ops / "alerts.log").exists()


def test_passes_while_a_new_submission_is_inside_the_target(ops):
    assert freshness.check(lambda after: [NOW - timedelta(minutes=12)], now=NOW, target=30)["met"]


def test_alerts_when_a_submission_waited_too_long(ops):
    result = freshness.check(lambda after: [NOW - timedelta(minutes=45), NOW - timedelta(minutes=5)], now=NOW, target=30)
    assert not result["met"] and result["lag_minutes"] == 45
    line = json.loads((ops / "alerts.log").read_text())
    assert line["alert"] == "freshness target missed" and "2 submissions" in line["detail"]
    assert store.query("select met from ops.freshness_checks")["met"].tolist() == [False]


def test_a_failed_build_does_not_count(ops):
    with store.connect() as con:
        con.execute("insert into ops.builds values (?, false, ?)", [NOW, NOW])
    seen = []
    freshness.check(lambda after: seen.append(after) or [], now=NOW, target=30)
    assert seen[0] == NOW - timedelta(minutes=50)


def test_alert_goes_to_the_webhook(ops, monkeypatch):
    posted = []
    monkeypatch.setenv("MERL_ALERT_WEBHOOK", "http://localhost:9/alert")
    monkeypatch.setattr(freshness.requests, "post", lambda url, json, timeout: posted.append((url, json["met"])))
    freshness.check(lambda after: [NOW - timedelta(minutes=45)], now=NOW, target=30)
    assert posted == [("http://localhost:9/alert", False)]


class TwoPages:
    """A server with more waiting submissions than fit on one page. The newest come first."""

    def get(self, path, params=None):
        def row(minutes):
            return {"__system": {"submissionDate": (NOW - timedelta(minutes=minutes)).isoformat()}}

        first = "skiptoken" not in path
        body = {"value": [row(1), row(2)] if first else [row(300)]}
        if first:
            body["@odata.nextLink"] = "https://server/Submissions?%24skiptoken=2"
        return SimpleNamespace(json=lambda: body, raise_for_status=lambda: None)


def test_the_oldest_waiting_submission_is_found_on_the_last_page():
    assert min(freshness.central_arrivals(TwoPages(), 1)(None)) == NOW - timedelta(minutes=300)
