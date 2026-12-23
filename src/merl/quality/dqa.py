"""Data quality assessment: results per round against the five standards.

Validity, integrity, precision, reliability and timeliness are the usual five. Every check in
config/hfc.yaml names the one it serves. Targets are set here, before the data came in.
"""

from __future__ import annotations

import pandas as pd

from merl import store
from merl.config import programme
from merl.estimate import analysis_table, stratified_mean

DDL = """create table if not exists quality.dqa (
  survey_round varchar, standard varchar, metric varchar, label varchar, value double, unit varchar,
  target double, direction varchar, met boolean, primary key (survey_round, metric));"""
STANDARDS = ["validity", "integrity", "precision", "reliability", "timeliness"]
# metric: (standard, label, unit, target, direction)
METRICS = {
    "in_range_share": ("validity", "Records with every number in range", "%", 95, "at least"),
    "gps_inside_share": ("validity", "Records with GPS inside the district", "%", 95, "at least"),
    "response_rate": ("validity", "Sampled facilities with a completed interview", "%", 90, "at least"),
    "no_duplicate_share": ("integrity", "Records that are not duplicates", "%", 98, "at least"),
    "consistent_share": ("integrity", "Records with no contradictions", "%", 95, "at least"),
    "no_late_edit_share": ("integrity", "Records with no late edit to a scored answer", "%", 98, "at least"),
    "index_margin": ("precision", "Margin of error of the mean readiness index", "points", 3, "at most"),
    "ready_margin": ("precision", "Margin of error of the share of facilities at 70 or more", "points", 6, "at most"),
    "optional_blank_share": ("precision", "Optional numbers left blank", "%", 5, "at most"),
    "duration_ok_share": ("reliability", "Interviews of a plausible length", "%", 95, "at least"),
    "device_match_share": ("reliability", "Records where the index on the tablet equals the pipeline's", "%", 98, "at least"),
    "kit_verification": ("reliability", "Kits confirmed by facilities, as a share of programme records", "%", 95, "at least"),
    "synced_2_days_share": ("timeliness", "Records sent within 2 days of the interview", "%", 90, "at least"),
    "in_window_share": ("timeliness", "Interviews inside the planned survey window", "%", 95, "at least"),
}


def share_without(df: pd.DataFrame, flags: pd.DataFrame, check: str) -> float:
    bad = set(flags.loc[flags["check_name"] == check, "instance_id"])
    return 100 * (1 - df["instance_id"].isin(bad).mean())


def measure(round_name: str, df: pd.DataFrame, panel: pd.DataFrame, flags: pd.DataFrame, sample: pd.DataFrame,
            sync: pd.DataFrame, log: pd.DataFrame) -> dict[str, float | None]:
    done = df[df["consent"] == "yes"]
    index = stratified_mean(panel["readiness_index"], panel["weight"], panel["stratum"], panel["stratum_frame_n"])
    ready = stratified_mean(100.0 * (panel["readiness_index"] >= 70), panel["weight"], panel["stratum"], panel["stratum_frame_n"])
    sent = df.merge(sync, on="instance_id", how="inner")
    lag = (sent["synced_at"].dt.tz_convert("Africa/Kampala").dt.normalize() - sent["ended_at"].dt.tz_convert("Africa/Kampala").dt.normalize()).dt.days
    spec = programme()["rounds"][round_name]
    day = df["started_at"].dt.tz_convert("Africa/Kampala").dt.date
    out = {
        "in_range_share": share_without(done, flags, "out_of_range"),
        "gps_inside_share": share_without(df, flags, "gps_outside"),
        "response_rate": 100 * panel["facility_id"].nunique() / len(sample),
        "no_duplicate_share": share_without(df, flags, "duplicate"),
        "consistent_share": share_without(done, flags, "logic_break"),
        "no_late_edit_share": share_without(done, flags, "late_edit"),
        "index_margin": index.margin,
        "ready_margin": ready.margin,
        "optional_blank_share": 100 * done[["catchment_population", "outpatient_visits_last_month"]].isna().to_numpy().mean(),
        "duration_ok_share": share_without(done, flags, "speeder"),
        "device_match_share": 100 * ((panel["readiness_index"] - panel["readiness_index_device"]).abs() <= 0.051).mean(),
        "synced_2_days_share": 100 * (lag <= 2).mean(),
        "in_window_share": 100 * ((day >= spec["start"]) & (day <= spec["planned_end"])).mean(),
        "kit_verification": None,
    }
    if round_name == "endline":
        logged = set(log.loc[log["activity"] == "kit_delivered", "facility_id"])
        visited = panel[panel["facility_id"].isin(logged)]
        out["kit_verification"] = 100 * (visited["kit_received"] == "yes").mean()
    return out


def run() -> pd.DataFrame:
    with store.connect() as con:
        con.execute(DDL)
        live = con.execute("select * from silver.submissions where deleted_at is null and source = 'odk_central'").df()
        panel = analysis_table(con)
        flags = con.execute("select * from quality.hfc_flags").df()
        sample = con.execute("select * from reference.facility_sample").df()
        sync = con.execute("select * from reference.field_log").df()
        log = con.execute("select * from reference.programme_log").df()
        rows = []
        for round_name in [r for r in programme()["rounds"] if (live["survey_round"] == r).any()]:
            values = measure(round_name, live[live["survey_round"] == round_name], panel[panel["survey_round"] == round_name],
                             flags, sample, sync, log)
            for metric, (standard, label, unit, target, direction) in METRICS.items():
                value = values[metric]
                if value is None:
                    continue
                met = value >= target if direction == "at least" else value <= target
                rows.append({"survey_round": round_name, "standard": standard, "metric": metric, "label": label,
                             "value": round(float(value), 4), "unit": unit, "target": float(target), "direction": direction, "met": bool(met)})
        store.upsert(con, "quality.dqa", ["survey_round", "metric"], rows)
    return pd.DataFrame(rows)
