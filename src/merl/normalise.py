"""Map raw records from any source and form version to one flat schema."""

from __future__ import annotations

import json
from functools import cache

import yaml

from merl import store
from merl.config import ROOT, items

SQL_TYPE = {"timestamp": "timestamptz", "text": "varchar", "integer": "bigint", "decimal": "double", "multiple": "varchar"}


@cache
def field_map() -> dict:
    return yaml.safe_load((ROOT / "config" / "field_map.yaml").read_text())


def flatten(value: dict, prefix: str = "") -> dict:
    """Nested OData JSON to slash paths. KoboToolbox already uses slash paths."""
    out = {}
    for key, v in value.items():
        if key.startswith("__") or key.endswith("@odata.navigationLink"):
            continue
        path = f"{prefix}{key}"
        if isinstance(v, dict) and v.get("type") != "Point":
            out |= flatten(v, path + "/")
        elif v is not None:
            # Empty answers are left out, so a form change that adds a question does not touch old rows.
            out[path] = v
    return out


def _convert(value, kind: str):
    if value is None or value == "":
        return None
    if kind == "integer":
        return int(float(value))
    if kind == "decimal":
        return float(value)
    if kind == "multiple":
        return " ".join(sorted(set(str(value).split())))
    return str(value)


def _geopoint(value) -> tuple[float | None, float | None, float | None]:
    if not value:
        return None, None, None
    if isinstance(value, dict):
        lon, lat = value["coordinates"][:2]
        return float(lon), float(lat), (value.get("properties") or {}).get("accuracy")
    parts = [float(x) for x in str(value).split()]
    return parts[1], parts[0], parts[3] if len(parts) > 3 else None


def flat_row(payload: dict, spec: dict) -> dict:
    row = {}
    for name, field in spec.items():
        value = next((payload[p] for p in field["paths"] if payload.get(p) not in (None, "")), None)
        if field["type"] == "geopoint":
            row["lon"], row["lat"], row["gps_accuracy_m"] = _geopoint(value)
        else:
            row[name] = _convert(value, field["type"])
    return row


def ddl() -> str:
    cols = []
    for name, field in field_map()["submission"].items():
        if field["type"] == "geopoint":
            cols += ["lon double", "lat double", "gps_accuracy_m double"]
        else:
            cols.append(f"{name} {SQL_TYPE[field['type']]}")
    staff = [f"{n} {SQL_TYPE[f['type']]}" for n, f in field_map()["staff"].items()]
    return (
        "create table if not exists silver.submissions (source varchar, instance_id varchar, form_version varchar, "
        "submitted_at timestamptz, updated_at timestamptz, deleted_at timestamptz, review_state varchar, edits integer, "
        + ", ".join(cols) + ", primary key (source, instance_id));"
        "create table if not exists silver.staff (source varchar, instance_id varchar, position integer, "
        + ", ".join(staff) + ", primary key (source, instance_id, position));"
    )


def refresh(con, instances: list[tuple[str, str]]) -> int:
    """Flatten the given (source, instance_id) pairs. Returns the rows written."""
    con.execute(ddl())
    if not instances:
        return 0
    con.execute("create or replace temp table wanted (source varchar, instance_id varchar)")
    con.executemany("insert into wanted values (?, ?)", [list(i) for i in instances])
    parents = con.execute(
        "select b.* from bronze.submissions b join wanted using (source, instance_id)"
    ).fetchall()
    names = [d[0] for d in con.description]
    rows = []
    for record in parents:
        r = dict(zip(names, record, strict=True))
        meta = ("source", "instance_id", "form_version", "submitted_at", "updated_at", "deleted_at", "review_state", "edits")
        rows.append({k: r[k] for k in meta} | flat_row(json.loads(r["payload"]), field_map()["submission"]))
    children = con.execute(
        "select b.source, b.instance_id, b.position, b.payload from bronze.staff b join wanted using (source, instance_id)"
    ).fetchall()
    staff = [
        {"source": s, "instance_id": i, "position": p} | flat_row(json.loads(payload), field_map()["staff"])
        for s, i, p, payload in children
    ]
    written = store.upsert(con, "silver.submissions", ["source", "instance_id"], rows)
    return written + store.replace_children(con, "silver.staff", ["source", "instance_id"], staff, instances)


def domain_scores(row: dict) -> dict[str, float]:
    """Readiness scores in Python. dbt computes the same thing in SQL and a test compares the two."""
    scores = {}
    for domain, spec in items().items():
        answer = row.get("equipment_functional" if domain == "equipment" else domain) or ""
        have = {i for i in str(answer).split() if i in spec["items"]}
        scores[domain] = 100 * len(have) / len(spec["items"])
    return scores
