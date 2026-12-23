"""High-frequency checks on every live submission, plus daily and enumerator summaries."""

from __future__ import annotations

from functools import cache

import numpy as np
import pandas as pd
import yaml

from merl import boundaries, normalise, store
from merl.config import ROOT

DDL = """
create table if not exists quality.hfc_flags (
  source varchar, instance_id varchar, check_name varchar, standard varchar, detail varchar,
  primary key (source, instance_id, check_name));
create table if not exists quality.enumerator_flags (
  survey_round varchar, enumerator_id varchar, check_name varchar, standard varchar, detail varchar,
  primary key (survey_round, enumerator_id, check_name));
"""


@cache
def rules() -> dict:
    return yaml.safe_load((ROOT / "config" / "hfc.yaml").read_text())


def _flag(df: pd.DataFrame, mask: pd.Series, check: str, detail) -> pd.DataFrame:
    hit = df[mask.fillna(False).astype(bool)]
    details = hit.apply(detail, axis=1) if len(hit) else []
    return pd.DataFrame({"source": hit["source"], "instance_id": hit["instance_id"], "check_name": check, "detail": details})


def duplicate(df: pd.DataFrame) -> pd.DataFrame:
    d = df.sort_values(["started_at", "submitted_at", "instance_id"])
    first = d.groupby(["facility_id", "survey_round"])["instance_id"].transform("first")
    mask = (d["instance_id"] != first).reindex(df.index)
    return _flag(df, mask, "duplicate", lambda r: f"{r.facility_id} was already surveyed at {r.survey_round}")


def speeder(df: pd.DataFrame) -> pd.DataFrame:
    rule = rules()["checks"]["speeder"]
    minutes = df["minutes"]
    done = df["consent"] == "yes"
    median = minutes.where(done).groupby(df["survey_round"]).transform("median")
    limit = np.maximum(rule["floor_minutes"], rule["share_of_median"] * median)
    out = _flag(df.assign(limit=limit), done & (minutes < limit), "speeder",
                lambda r: f"Interview took {r.minutes:.0f} minutes, the limit is {r.limit:.0f}")
    return out


def out_of_range(df: pd.DataFrame) -> pd.DataFrame:
    rule = rules()["checks"]["out_of_range"]
    parts = []
    for name, (low, high) in rule["ranges"].items():
        value = pd.to_numeric(df[name])
        typical = value.groupby([df["survey_round"], df["facility_type"]]).transform("median")
        extreme = (value > rule["times_type_median"] * typical) & (name != "supervision_visits_last_quarter")
        mask = (value < low) | (value > high) | extreme
        parts.append(_flag(df, mask, "out_of_range", lambda r, n=name: f"{n} is {int(r[n])}"))
    out = pd.concat(parts)
    return out.groupby(["source", "instance_id", "check_name"], as_index=False)["detail"].agg("; ".join)


def gps_outside(df: pd.DataFrame) -> pd.DataFrame:
    metres = df.apply(lambda r: boundaries.metres_outside(r["district_code"], r["lon"], r["lat"]), axis=1)
    metres = pd.to_numeric(metres)
    return _flag(df.assign(metres=metres), metres > boundaries.BOUNDARY_TOLERANCE_M, "gps_outside",
                 lambda r: f"Point is {r.metres / 1000:.1f} km outside district {r.district_code}")


def _items(value) -> set[str]:
    return set(str(value).split()) - {"none"} if isinstance(value, str) else set()


def logic_break(df: pd.DataFrame) -> pd.DataFrame:
    def reasons(r) -> str:
        out = []
        extra = _items(r["equipment_functional"]) - _items(r["equipment_available"])
        if extra:
            out.append(f"works but not listed as available: {', '.join(sorted(extra))}")
        if pd.notna(r["staff_present"]) and pd.notna(r["staff_total"]) and r["staff_present"] > r["staff_total"]:
            out.append(f"{int(r['staff_present'])} staff present but {int(r['staff_total'])} posted")
        if r["survey_round"] == "baseline" and r["kit_received"] == "yes":
            out.append("kit reported before the programme began")
        if pd.notna(r["kit_condition"]) and r["kit_received"] != "yes":
            out.append("kit condition given but no kit received")
        return "; ".join(out)

    why = df.apply(reasons, axis=1)
    return _flag(df.assign(why=why), why != "", "logic_break", lambda r: r.why[0].upper() + r.why[1:])


def late_edit(df: pd.DataFrame, diffs: pd.DataFrame) -> pd.DataFrame:
    scored = {p for f in normalise.field_map()["scored"] for p in normalise.field_map()["submission"][f]["paths"]}
    changed = diffs[diffs["path"].isin(scored)]
    names = changed.groupby(["source", "instance_id"])["path"].agg(lambda s: ", ".join(sorted({p.split("/")[-1] for p in s})))
    joined = df.join(names.rename("changed"), on=["source", "instance_id"])
    return _flag(joined, joined["changed"].notna(), "late_edit", lambda r: f"Edited after submission: {r.changed}")


def run_checks(df: pd.DataFrame, diffs: pd.DataFrame) -> pd.DataFrame:
    df = df.reset_index(drop=True).copy()
    df["minutes"] = (df["ended_at"] - df["started_at"]).dt.total_seconds() / 60
    flags = pd.concat(
        [duplicate(df), speeder(df), out_of_range(df), gps_outside(df), logic_break(df), late_edit(df, diffs)],
        ignore_index=True,
    )
    flags["standard"] = flags["check_name"].map({k: v["standard"] for k, v in rules()["checks"].items()})
    return flags[["source", "instance_id", "check_name", "standard", "detail"]]


def enumerator_checks(df: pd.DataFrame) -> pd.DataFrame:
    spec = rules()["enumerator_checks"]
    df = df[df["consent"] == "yes"].copy()
    df["minutes"] = (df["ended_at"] - df["started_at"]).dt.total_seconds() / 60
    df["day"] = df["started_at"].dt.date
    rows = []

    def add(round_name, who, check, detail):
        rows.append({"survey_round": round_name, "enumerator_id": who, "check_name": check,
                     "standard": spec[check]["standard"], "detail": detail})

    for (round_name, who), g in df.groupby(["survey_round", "enumerator_id"]):
        busiest = g.groupby("day").size().max()
        if busiest > spec["productivity"]["max_per_day"]:
            add(round_name, who, "productivity", f"{busiest} interviews in one day")
        blank = g[spec["missingness"]["fields"]].isna().to_numpy().mean()
        if blank > spec["missingness"]["max_share"]:
            add(round_name, who, "missingness", f"{100 * blank:.0f}% of optional answers are blank")
    means = df.groupby(["survey_round", "enumerator_id"])["minutes"].mean()
    for round_name, m in means.groupby(level=0):
        z = (m - m.mean()) / m.std(ddof=1)
        for (_, who), value in z[z < spec["short_interviews"]["z_below"]].items():
            add(round_name, who, "short_interviews", f"Mean interview {m[(round_name, who)]:.0f} minutes, z = {value:.1f}")
    return pd.DataFrame(rows, columns=["survey_round", "enumerator_id", "check_name", "standard", "detail"])


def live_submissions(con) -> pd.DataFrame:
    return con.execute("select * from silver.submissions where deleted_at is null").df()


def _sync(con, table: str, keys: list[str], rows: pd.DataFrame) -> dict:
    """Make the table equal to `rows` and count what changed."""
    records = rows.to_dict("records")
    where = " and ".join(f"{k} = ?" for k in keys)
    wanted = {tuple(r[k] for k in keys) for r in records}
    current = {tuple(r) for r in con.execute(f"select {', '.join(keys)} from {table}").fetchall()}
    gone = current - wanted
    for key in gone:
        con.execute(f"delete from {table} where {where}", list(key))
    return {"written": store.upsert(con, table, keys, records), "cleared": len(gone)}


def run() -> dict:
    with store.connect() as con:
        con.execute(DDL)
        df = live_submissions(con)
        diffs = con.execute("select * from bronze.submission_diffs").df()
        flags = run_checks(df, diffs)
        people = enumerator_checks(df)
        result = _sync(con, "quality.hfc_flags", ["source", "instance_id", "check_name"], flags)
        extra = _sync(con, "quality.enumerator_flags", ["survey_round", "enumerator_id", "check_name"], people)
    return {
        "submissions_checked": len(df), "flags": len(flags), "submissions_flagged": int(flags["instance_id"].nunique()),
        "flags_written": result["written"], "flags_cleared": result["cleared"],
        "enumerator_flags": len(people), "enumerator_flags_written": extra["written"],
    }
