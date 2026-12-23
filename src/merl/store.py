"""The DuckDB warehouse: raw JSON (bronze), flattened tables (silver) and run logs (ops).

Every write is an upsert that compares first, so running the pipeline again with no new data
writes 0 rows.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from contextlib import contextmanager

import duckdb

from merl.config import DB_PATH

DDL = """
create schema if not exists bronze;
create schema if not exists silver;
create schema if not exists quality;
create schema if not exists ops;
create schema if not exists reference;
create table if not exists bronze.submissions (
  source varchar, instance_id varchar, form_version varchar, payload json, payload_hash varchar,
  submitted_at timestamptz, updated_at timestamptz, deleted_at timestamptz,
  review_state varchar, edits integer, primary key (source, instance_id));
create table if not exists bronze.staff (
  source varchar, instance_id varchar, position integer, payload json, payload_hash varchar,
  primary key (source, instance_id, position));
create table if not exists bronze.submission_history (
  source varchar, instance_id varchar, payload_hash varchar, payload json, seen_at timestamptz,
  primary key (source, instance_id, payload_hash));
create table if not exists bronze.submission_diffs (
  source varchar, instance_id varchar, version_id varchar, path varchar, old_value varchar, new_value varchar,
  primary key (source, instance_id, version_id, path));
create table if not exists ops.watermarks (source varchar primary key, watermark timestamptz);
create table if not exists ops.extract_runs (
  run_at timestamptz, source varchar, full_refresh boolean, rows_read integer,
  submissions_written integer, staff_written integer, deleted integer, silver_written integer);
create table if not exists ops.writebacks (
  source varchar, instance_id varchar, flags_hash varchar, written_at timestamptz,
  primary key (source, instance_id));
create table if not exists ops.builds (built_at timestamptz, ok boolean, newest_submission timestamptz);
create table if not exists ops.freshness_checks (
  checked_at timestamptz, newest_submission timestamptz, indicators_built_at timestamptz,
  lag_minutes double, target_minutes double, met boolean, detail varchar);
"""


@contextmanager
def connect(read_only: bool = False):
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH), read_only=read_only)
    try:
        con.execute("set timezone = 'Africa/Kampala'")
        if not read_only:
            con.execute(DDL)
        yield con
    finally:
        con.close()


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def _same(a, b) -> bool:
    if hasattr(a, "timestamp") and hasattr(b, "timestamp"):
        return a.timestamp() == b.timestamp()
    return a == b


def upsert(con, table: str, keys: list[str], rows: Iterable[dict], ignore: tuple[str, ...] = ()) -> int:
    """Insert new rows and update changed ones. Returns how many rows were written.

    Columns in `ignore` are stored but do not count as a change.
    """
    rows = list(rows)
    if not rows:
        return 0
    cols = list(rows[0])
    con.execute(f"create or replace temp table incoming as select {', '.join(cols)} from {table} limit 0")
    con.executemany(
        f"insert into incoming values ({', '.join('?' for _ in cols)})", [[r[c] for c in cols] for r in rows]
    )
    join = " and ".join(f"t.{k} = i.{k}" for k in keys)
    compare = [c for c in cols if c not in keys and c not in ignore]
    changed = " or ".join(f"t.{c}::varchar is distinct from i.{c}::varchar" for c in compare) or "false"
    written = con.execute(
        f"select count(*) from incoming i left join {table} t on {join} where t.{keys[0]} is null or {changed}"
    ).fetchone()[0]
    if written:
        con.execute(f"create or replace temp table delta as select i.* from incoming i left join {table} t on {join} "
                    f"where t.{keys[0]} is null or {changed}")
        con.execute(f"delete from {table} t using delta i where {join}")
        con.execute(f"insert into {table} ({', '.join(cols)}) select {', '.join(cols)} from delta")
    return written


def replace_children(con, table: str, parent: list[str], rows: list[dict], parents: list[tuple]) -> int:
    """Make the child rows of these parents equal to `rows`. Returns how many rows changed."""
    if not parents:
        return 0
    con.execute(f"create or replace temp table parents as select {', '.join(parent)} from {table} limit 0")
    con.executemany(f"insert into parents values ({', '.join('?' for _ in parent)})", [list(p) for p in parents])
    join = " and ".join(f"t.{k} = p.{k}" for k in parent)
    keep = {(*(r[k] for k in parent), r["position"]) for r in rows}
    existing = con.execute(
        f"select {', '.join('t.' + k for k in parent)}, t.position from {table} t join parents p on {join}"
    ).fetchall()
    stale = [e for e in existing if tuple(e) not in keep]
    where = " and ".join(f"{k} = ?" for k in [*parent, "position"])
    if stale:
        con.executemany(f"delete from {table} where {where}", [list(s) for s in stale])
    return len(stale) + upsert(con, table, [*parent, "position"], rows)


def query(sql: str, params: list | None = None):
    with connect(read_only=True) as con:
        return con.execute(sql, params or []).df()
