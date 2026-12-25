"""Is every submission in the indicators soon enough?

The check asks Central for submissions that arrived after the last successful build of the marts began
its extract. The oldest of them has waited longest. If that wait is over the target, the check fails,
writes an alert and exits with an error, so Airflow marks the run as failed too.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from datetime import UTC, datetime

import requests
import yaml

from merl import store
from merl.config import FORM_ID, ROOT, RUN

ALERTS = RUN / "alerts.log"


def settings() -> dict:
    return yaml.safe_load((ROOT / "config" / "operations.yaml").read_text())


def central_arrivals(client, project_id: int) -> Callable[[datetime | None], list[datetime]]:
    """Arrival times on the server after a moment."""

    from merl.odk.extract import _pages

    def arrivals(after: datetime | None) -> list[datetime]:
        params = {"$top": 250, "$select": "__system"}
        if after:
            params["$filter"] = f"__system/submissionDate gt {after.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3]}Z"
        # Every page: Central sends the newest first, and the oldest one waiting is what counts.
        rows = _pages(client, f"/projects/{project_id}/forms/{FORM_ID}.svc/Submissions", params)
        return [datetime.fromisoformat(r["__system"]["submissionDate"]) for r in rows]

    return arrivals


def check(arrivals: Callable[[datetime | None], list[datetime]], now: datetime | None = None, target: float | None = None) -> dict:
    now = now or datetime.now(UTC)
    target = float(target if target is not None else settings()["freshness_target_minutes"])
    with store.connect() as con:
        built, newest = con.execute("select built_at, newest_submission from ops.builds where ok order by built_at desc limit 1").fetchone() or (None, None)
        waiting = [t for t in arrivals(newest) if newest is None or t > newest]
        lag = (now - min(waiting)).total_seconds() / 60 if waiting else 0.0
        met = lag <= target
        if waiting:
            detail = f"{len(waiting)} submissions are not in the indicators yet, the oldest for {lag:.0f} minutes"
        else:
            detail = "every submission is in the indicators"
        con.execute("insert into ops.freshness_checks values (?, ?, ?, ?, ?, ?, ?)", [now, newest, built, lag, target, met, detail])
    result = {"checked_at": now.isoformat(timespec="seconds"), "target_minutes": target, "lag_minutes": round(lag, 1), "met": met, "detail": detail}
    if not met:
        alert(result)
    return result


def alert(result: dict) -> None:
    """Write the alert to a file, and post it to MERL_ALERT_WEBHOOK if that is set."""
    ALERTS.parent.mkdir(parents=True, exist_ok=True)
    with ALERTS.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"alert": "freshness target missed", **result}) + "\n")
    url = os.environ.get("MERL_ALERT_WEBHOOK")
    if url:
        requests.post(url, json={"alert": "freshness target missed", **result}, timeout=10)


def record_build(con, ok: bool) -> None:
    """Remember which submissions a build covers."""
    con.execute("insert into ops.builds select now(), ?, (select max(submitted_at) from silver.submissions where source = 'odk_central')", [ok])
