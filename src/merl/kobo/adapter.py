"""KoboToolbox API v2 adapter. It fills the same tables as the ODK Central extractor.

Tests run against responses recorded from a local KoboToolbox. Live mode needs a free account token in
.env. KoboToolbox has no "changed since" filter: _submission_time does not move when a record is
edited. So the incremental run finds new records, and a full refresh finds edits and deletions.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime

import requests

from merl import normalise, privacy, store

SOURCE = "kobotoolbox"
PAGE = 1000
META = ("_id", "_xform_id_string", "_attachments", "_status", "_geolocation", "_tags", "_notes", "formhub/uuid")
REVIEW = {
    "validation_status_approved": "approved",
    "validation_status_not_approved": "hasIssues",
    "validation_status_on_hold": "hasIssues",
}


class KoboClient:
    def __init__(self, url: str, token: str, asset_uid: str) -> None:
        self.base = f"{url.rstrip('/')}/api/v2/assets/{asset_uid}"
        self.root = url.rstrip("/")
        self.http = requests.Session()
        self.http.headers["Authorization"] = f"Token {token}"

    @classmethod
    def from_env(cls) -> KoboClient:
        try:
            return cls(os.environ["KOBO_API_URL"], os.environ["KOBO_API_TOKEN"], os.environ["KOBO_ASSET_UID"])
        except KeyError as missing:
            raise SystemExit(f"Live KoboToolbox mode needs {missing} in .env. See .env.example.") from None

    def records(self, since: datetime | None = None) -> Iterator[dict]:
        params = {"format": "json", "limit": PAGE, "sort": '{"_id":1}'}
        if since:
            stamp = since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S")
            params["query"] = json.dumps({"_submission_time": {"$gte": stamp}})
        url = f"{self.base}/data/"
        while url:
            response = self.http.get(url, params=params, timeout=60)
            response.raise_for_status()
            body = response.json()
            yield from body["results"]
            # The token goes only to the server it belongs to, whatever a page's "next" link says.
            url = body["next"]
            if url and not url.startswith(self.root + "/"):
                raise RuntimeError("The next page is on another server, stopping")
            params = None

    def set_not_approved(self, record_id: int) -> None:
        self.http.patch(
            f"{self.base}/data/{record_id}/validation_status/",
            params={"format": "json"}, json={"validation_status.uid": "validation_status_not_approved"}, timeout=60,
        ).raise_for_status()


def split(raw: dict, secret: bytes) -> tuple[dict, list[dict]]:
    """One KoboToolbox record to one bronze submission and its staff rows."""
    instance_id = raw.get("meta/rootUuid") or raw["meta/instanceID"]
    payload = {k: v for k, v in raw.items() if k not in META and not k.startswith("_") and k != "staff"}
    for path in normalise.field_map()["pseudonymise"]:
        if payload.get(path):
            payload[path] = privacy.pseudonym(payload[path], secret)
    status = (raw.get("_validation_status") or {}).get("uid")
    edited = raw["meta/instanceID"] != instance_id
    parent = {
        "source": SOURCE, "instance_id": instance_id, "form_version": raw.get("__version__"),
        "payload": json.dumps(payload, sort_keys=True), "payload_hash": store.digest(payload),
        "submitted_at": datetime.fromisoformat(raw["_submission_time"]).replace(tzinfo=UTC),
        "updated_at": None, "deleted_at": None,
        "review_state": REVIEW.get(status, "edited" if edited else None), "edits": int(edited),
    }
    staff = [
        {"source": SOURCE, "instance_id": instance_id, "position": n, "payload": json.dumps(row, sort_keys=True),
         "payload_hash": store.digest(row)}
        for n, row in enumerate(raw.get("staff") or [], start=1)
    ]
    return parent, staff


def run(client: KoboClient, full_refresh: bool = False) -> dict:
    secret = privacy.key()
    with store.connect() as con:
        con.execute(normalise.ddl())
        con.execute("create table if not exists ops.kobo_ids (instance_id varchar primary key, record_id bigint)")
        row = con.execute("select watermark from ops.watermarks where source = ?", [SOURCE]).fetchone()
        mark = None if full_refresh or not row else row[0]
        parents, staff, ids = [], [], []
        for raw in client.records(mark):
            parent, children = split(raw, secret)
            parents.append(parent)
            staff += children
            ids.append({"instance_id": parent["instance_id"], "record_id": raw["_id"]})
        key = ["source", "instance_id"]
        touched = [(SOURCE, p["instance_id"]) for p in parents]
        written = store.upsert(con, "bronze.submissions", key, parents)
        staff_written = store.replace_children(con, "bronze.staff", key, staff, touched)
        store.upsert(con, "ops.kobo_ids", ["instance_id"], ids)
        deleted = 0
        if mark is None:
            seen = {p["instance_id"] for p in parents}
            stored = con.execute(
                "select instance_id from bronze.submissions where source = ? and deleted_at is null", [SOURCE]
            ).fetchall()
            gone = [i for (i,) in stored if i not in seen]
            for instance_id in gone:
                con.execute("update bronze.submissions set deleted_at = now(), payload = '{}', payload_hash = 'deleted' "
                            "where source = ? and instance_id = ?", [SOURCE, instance_id])
            # Every deleted record, not only today's: an earlier version of this step left the staff rows.
            left = con.execute(
                "select distinct instance_id from bronze.staff join bronze.submissions using (source, instance_id) "
                "where source = ? and deleted_at is not null", [SOURCE]
            ).fetchall()
            for (instance_id,) in left:
                con.execute("delete from bronze.staff where source = ? and instance_id = ?", [SOURCE, instance_id])
            deleted, touched = len(gone), touched + [(SOURCE, i) for i in sorted({*gone, *(i for (i,) in left)})]
        silver = normalise.refresh(con, touched)
        if parents:
            newest = max(p["submitted_at"] for p in parents)
            store.upsert(con, "ops.watermarks", ["source"], [{"source": SOURCE, "watermark": newest}])
        result = {
            "rows_read": len(parents), "submissions_written": written, "staff_written": staff_written,
            "deleted": deleted, "silver_written": silver,
        }
        con.execute(
            "insert into ops.extract_runs values (now(), ?, ?, ?, ?, ?, ?, ?)", [SOURCE, full_refresh, *result.values()]
        )
    return result


def sender(client: KoboClient) -> Callable[[str, str], None]:
    """KoboToolbox has a validation status but no comment API, so the reason stays in the HFC report."""
    from merl.store import query

    ids = dict(query("select instance_id, record_id from ops.kobo_ids").itertuples(index=False))

    def send(instance_id: str, message: str) -> None:
        client.set_not_approved(int(ids[instance_id]))

    return send
