"""Incremental extraction from ODK Central's OData feed into bronze and silver.

The watermark is the newest of submission date, update date and deletion date seen so far. Central
sets updatedAt when a record is edited or its review state changes, and keeps deletedAt for deleted
records, so one filter finds all four kinds of change.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime

from lxml import etree
from pyodk.client import Client

from merl import normalise, privacy, store
from merl.config import FORM_ID
from merl.form.build import versions
from merl.odk.client import connect, project

SOURCE = "odk_central"
CHANGED = "{p}__system/submissionDate ge {t} or {p}__system/updatedAt ge {t}"


def _pages(client: Client, path: str, params: dict) -> Iterator[dict]:
    response = client.get(path, params=params)
    while True:
        response.raise_for_status()
        body = response.json()
        yield from body["value"]
        if "@odata.nextLink" not in body:
            return
        response = client.get(path + "?" + body["@odata.nextLink"].split("?", 1)[1])


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _parse(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def dropped_fields(form_version: str, current: str) -> list[str]:
    """Paths that a record of this version has, but that the current form no longer lists."""
    specs = {v["version"]: v.get("renames", {}) for v in versions()}
    if form_version == current or current not in specs or form_version not in specs:
        return []
    gone = [old for old, new in specs[current].items() if specs[form_version].get(old, old) != new]
    paths = [p for f in normalise.field_map()["submission"].values() for p in f["paths"]]
    return [p for p in paths if p.rsplit("/", 1)[-1] in gone]


def from_xml(xml: bytes, paths: list[str]) -> dict:
    """Read these paths from a submission's XML, with the types the OData feed would give."""
    kinds = {p: f["type"] for f in normalise.field_map()["submission"].values() for p in f["paths"]}
    root = etree.fromstring(xml)
    out = {}
    for path in paths:
        steps = "/".join(f"*[local-name()='{s}']" for s in path.split("/"))
        found = root.xpath(f"./{steps}/text()")
        if found:
            out[path] = int(found[0]) if kinds[path] == "integer" else found[0]
    return out


def run(full_refresh: bool = False, client: Client | None = None) -> dict:
    state = project() if client is None else {"project_id": client.project_id}
    client = client or connect(state["project_id"])
    base = f"/projects/{state['project_id']}/forms/{FORM_ID}"
    current = client.get(base).json()["version"]
    secret = privacy.key()

    with store.connect() as con:
        con.execute(normalise.ddl())
        row = con.execute("select watermark from ops.watermarks where source = ?", [SOURCE]).fetchone()
        mark = None if full_refresh or not row else row[0]
        params, child_params, deleted_params = {"$top": 250}, {"$top": 1000}, {"$top": 250}
        if mark:
            params["$filter"] = CHANGED.format(p="", t=_iso(mark))
            child_params["$filter"] = CHANGED.format(p="$root/Submissions/", t=_iso(mark))
        since = _iso(mark) if mark else "2000-01-01T00:00:00.000Z"
        deleted_params["$filter"] = f"__system/deletedAt ge {since}"

        live = list(_pages(client, f"{base}.svc/Submissions", params))
        removed = list(_pages(client, f"{base}.svc/Submissions", deleted_params))
        children = list(_pages(client, f"{base}.svc/Submissions.staff", child_params)) if live else []

        parents, history, diffs = [], [], []
        now = datetime.now(UTC)
        for raw in live + removed:
            system = raw["__system"]
            payload = normalise.flatten(raw)
            missing = [p for p in dropped_fields(system["formVersion"], current) if not payload.get(p)]
            if missing and not system["deletedAt"]:
                xml = client.get(f"{base}/submissions/{raw['__id']}.xml").content
                payload |= from_xml(xml, missing)
            for path in normalise.field_map()["pseudonymise"]:
                if payload.get(path):
                    payload[path] = privacy.pseudonym(payload[path], secret)
            # A deleted record keeps its metadata here, but its answers are dropped.
            if system["deletedAt"]:
                payload = {}
            payload_hash = store.digest(payload)
            parents.append(
                {
                    "source": SOURCE, "instance_id": raw["__id"], "form_version": system["formVersion"],
                    "payload": store.json.dumps(payload, sort_keys=True), "payload_hash": payload_hash,
                    "submitted_at": _parse(system["submissionDate"]), "updated_at": _parse(system["updatedAt"]),
                    "deleted_at": _parse(system["deletedAt"]), "review_state": system["reviewState"],
                    "edits": system["edits"],
                }
            )
            if payload:
                history.append(
                    {"source": SOURCE, "instance_id": raw["__id"], "payload_hash": payload_hash,
                     "payload": store.json.dumps(payload, sort_keys=True), "seen_at": now}
                )
            if system["edits"] and not system["deletedAt"]:
                diffs += _diffs(client, base, raw["__id"], secret)

        position: dict[str, int] = {}
        staff = []
        # Number the children by row id, because the feed's own order can change.
        for child in sorted(children, key=lambda c: (c["__Submissions-id"], c["__id"])):
            parent = child["__Submissions-id"]
            position[parent] = position.get(parent, 0) + 1
            payload = normalise.flatten(child)
            staff.append(
                {"source": SOURCE, "instance_id": parent, "position": position[parent],
                 "payload": store.json.dumps(payload, sort_keys=True), "payload_hash": store.digest(payload)}
            )
        key = ["source", "instance_id"]
        touched = [(SOURCE, p["instance_id"]) for p in parents]
        written = store.upsert(con, "bronze.submissions", key, parents)
        staff_written = store.replace_children(con, "bronze.staff", key, staff, touched)
        store.upsert(con, "bronze.submission_history", [*key, "payload_hash"], history, ignore=("seen_at", "payload"))
        for p in parents:
            if p["deleted_at"]:
                # The edit history holds old and new answers too, so it goes with the record.
                for table in ("bronze.submission_history", "bronze.submission_diffs"):
                    con.execute(f"delete from {table} where source = ? and instance_id = ?", [SOURCE, p["instance_id"]])
        store.upsert(con, "bronze.submission_diffs", [*key, "version_id", "path"], diffs)
        silver = normalise.refresh(con, touched)

        seen = [t for p in parents for t in (p["submitted_at"], p["updated_at"], p["deleted_at"]) if t]
        if seen:
            newest = max([*seen, mark] if mark else seen)
            store.upsert(con, "ops.watermarks", ["source"], [{"source": SOURCE, "watermark": newest}])
        result = {
            "rows_read": len(live) + len(removed), "submissions_written": written, "staff_written": staff_written,
            "deleted": len(removed), "silver_written": silver,
        }
        con.execute(
            "insert into ops.extract_runs values (now(), ?, ?, ?, ?, ?, ?, ?)", [SOURCE, full_refresh, *result.values()]
        )
    return result


def _diffs(client: Client, base: str, instance_id: str, secret: bytes) -> list[dict]:
    private = {p.rsplit("/", 1)[-1] for p in normalise.field_map()["pseudonymise"]}
    out = []
    for version_id, changes in client.get(f"{base}/submissions/{instance_id}/diffs").json().items():
        for change in changes:
            steps = [str(s) for s in change["path"]]
            if steps[0] == "meta":
                continue
            hide = steps[-1] in private
            old, new = change.get("old"), change.get("new")
            out.append(
                {
                    "source": SOURCE, "instance_id": instance_id, "version_id": version_id, "path": "/".join(steps),
                    "old_value": privacy.pseudonym(old, secret) if hide else None if old is None else str(old),
                    "new_value": privacy.pseudonym(new, secret) if hide else None if new is None else str(new),
                }
            )
    return out
