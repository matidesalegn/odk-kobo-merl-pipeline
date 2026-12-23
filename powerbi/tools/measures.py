"""The DAX measures again in pandas, reading only the exported files.

Two uses: the offline tests compare these values with the answers in dax_tests.json, and preview.py draws
the report pages from them. It is not a DAX engine. It shows that the exported files hold the right answers.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

import pandas as pd
import yaml

EXPORTS = Path(__file__).resolve().parents[2] / "exports"
INDICATORS = Path(__file__).resolve().parents[2] / "config" / "indicators.yaml"
ROUND_ORDER = {"Baseline": 0, "Endline": 1}
# model column -> filter key
KEYS = {
    ("Rounds", "Round"): "round", ("Rounds", "Survey Round"): "round", ("Regions", "Region"): "region", ("Study Groups", "Study Group"): "group",
    ("Districts", "District"): "district", ("Districts", "District Code"): "district_code", ("Facility Types", "Facility Type"): "type",
    ("Facility Types", "Facility Type Code"): "type_code", ("Indicators", "Indicator"): "indicator", ("Indicators", "Short Name"): "short", ("Indicators", "Unit"): "unit", ("Indicators", "Level"): "level",
    ("Domain Results", "Domain"): "domain", ("Enumerators", "Enumerator"): "enumerator", ("Checks", "Check"): "check", ("Checks", "Check Code"): "check_code",
    ("Date", "Date"): "date", ("DQA Results", "Standard"): "standard", ("DQA Results", "Metric"): "metric", ("DQA Results", "Direction"): "direction",
    ("DQA Results", "Unit"): "dqa_unit", ("Evaluation Effects", "Analysis"): "analysis", ("Evaluation Effects", "Outcome"): "outcome",
    ("Pre-programme Trend", "Assessment Year"): "year", ("Research Shares", "Domain"): "research_domain",
    ("Action Tracker", "Action"): "action", ("Action Tracker", "Decision"): "decision", ("Action Tracker", "Owner"): "owner",
    ("Action Tracker", "Due"): "due", ("Action Tracker", "Status"): "action_status",
}  # fmt: skip


@cache
def data() -> dict[str, pd.DataFrame]:
    raw = {p.stem: pd.read_csv(p) for p in EXPORTS.glob("*.csv")}
    short = {i["code"]: i["short"] for i in yaml.safe_load(INDICATORS.read_text())["indicators"]}
    ind = raw["indicators"].rename(columns={"indicator_name": "indicator"}).assign(short=lambda d: d["indicator_code"].map(short))
    dist = raw["districts"].rename(columns={"study_group": "group"})[["district_code", "district", "region", "group"]]
    types = raw["facility_types"].rename(columns={"facility_type": "type_code", "facility_type_label": "type"})
    checks = raw["checks"].rename(columns={"check_name": "check_code", "check_label": "check"})
    out = {
        "district": raw["results_by_district"].merge(dist, on="district_code").merge(ind, on="indicator_code"),
        "type": raw["results_by_type"].rename(columns={"study_group": "group", "facility_type": "type_code"}).merge(types, on="type_code").merge(ind, on="indicator_code"),
        "domain": raw["domains_by_district"].merge(dist, on="district_code").assign(domain=lambda d: d["domain"].str.capitalize()),
        "counts": raw["output_counts"].merge(dist, on="district_code").merge(ind, on="indicator_code"),
        "itt": raw["itt"].merge(ind, on="indicator_code"),
        "flags": raw["hfc_daily"].merge(checks, left_on="check_name", right_on="check_code"),
        "days": raw["enumerator_days"],
        "scores": raw["hfc_scores"][raw["hfc_scores"]["check_name"] != "all_checks"].merge(checks, left_on="check_name", right_on="check_code"),
        "dqa": raw["dqa"].rename(columns={"label": "metric", "metric": "metric_code", "unit": "dqa_unit"}),
        "effects": raw["evaluation_effects"].rename(columns={"outcome": "outcome_code", "label": "outcome"}).assign(analysis=lambda d: d["analysis"].str.capitalize()),
        "trend": raw["evaluation_event_study"].rename(columns={"assessment_year": "year"}),
        "research": raw["evaluation_research"].rename(columns={"domain": "research_domain"}).assign(research_domain=lambda d: d["research_domain"].str.capitalize()),
        "actions": raw["action_tracker"].rename(columns={"action_id": "action", "status": "action_status"}).assign(due=lambda d: pd.to_datetime(d["due_on"]).dt.strftime("%d %b %Y").str.lstrip("0")),
        "indicators": ind, "run": raw["run_info"], "enumerators": raw["enumerators"],
    }  # fmt: skip
    region_of = raw["enumerators"].set_index("enumerator_id")["region"]
    for name, frame in out.items():
        if "survey_round" in frame:
            frame["round"] = frame["survey_round"].str.capitalize()
        if "enumerator_id" in frame and name in ("flags", "days"):
            frame["enumerator"] = frame["enumerator_id"]
            frame["region"] = frame["enumerator_id"].map(region_of)
            frame["date"] = pd.to_datetime(frame["field_day"])
    return out


def pick(table: str, ctx: dict, latest: bool = False) -> pd.DataFrame:
    """Rows of a table under the filters that reach it. latest keeps only the last round in the filter."""
    frame = data()[table]
    for key, value in ctx.items():
        if key in frame:
            frame = frame[frame[key].isin(value) if isinstance(value, list) else frame[key] == value]
    if latest:
        last = ctx.get("round", "Endline")
        frame = frame[frame["round"] == last]
    return frame


def ratio(a: float, b: float) -> float | None:
    return None if not b else float(a) / float(b)


def the_indicator(ctx: dict) -> pd.Series | None:
    rows = pick("indicators", ctx)
    return rows.iloc[0] if len(rows) == 1 else None


def indicator_value(ctx: dict):
    ind = the_indicator(ctx)
    if ind is None:
        return None
    if ind["kind"] == "count":
        rows = pick("counts", ctx, latest=True)
        return float(rows["value"].sum()) if len(rows) else None
    rows = pick("district", ctx, latest=True)
    return ratio(rows["weighted_sum"].sum(), rows["weight"].sum())


def actual(ctx: dict):
    ind = the_indicator(ctx)
    if ind is not None and ind["scope"] == "supported facilities":
        if ctx.get("group", "Intervention") != "Intervention":
            return None
        ctx = {**ctx, "group": "Intervention"}
    return indicator_value(ctx)


def tracking(column: str):
    def value(ctx: dict):
        ind = the_indicator(ctx)
        if ind is None or (column == "target" and ind["kind"] == "count" and "region" in ctx):
            return None
        rows = pick("itt", {k: v for k, v in ctx.items() if k in ("indicator", "short", "indicator_code", "round")}, latest=True)[column].dropna()
        return float(rows.sum()) if len(rows) else None

    return value


def baseline(ctx: dict):
    return actual({**ctx, "round": "Baseline"})


def planned(ctx: dict):
    ind = the_indicator(ctx)
    a, b, t = actual(ctx), baseline(ctx), tracking("target")(ctx)
    return None if ind is None or ind["kind"] == "count" or None in (a, b, t) else (a - b) / (t - b)


def status(ctx: dict):
    a, t = actual(ctx), tracking("target")(ctx)
    if a is None or t is None:
        return "No target"
    return "Met" if a >= t else "Close" if a >= 0.9 * t else "Not met"


def total(table: str, column: str):
    return lambda ctx: float(pick(table, ctx)[column].sum()) if len(pick(table, ctx)) else None


def divide(table: str, a: str, b: str, latest: bool = False):
    return lambda ctx: ratio(pick(table, ctx, latest)[a].sum(), pick(table, ctx, latest)[b].sum())


def achievement(ctx: dict):
    a, t = actual(ctx), tracking("target")(ctx)
    return None if a is None or not t else a / t


def first(column: str):
    return lambda ctx: float(data()["effects"].query("analysis == 'Primary'")[column].iloc[0])


def outcome(column: str):
    def value(ctx: dict):
        v = pick("effects", ctx)[column].dropna()
        return float(v.max()) if len(v) else None

    return value


def dqa_result(ctx: dict):
    rows = pick("dqa", ctx)
    met = int(rows["met"].sum())
    return ("Met" if met else "Not met") if len(rows) == 1 else f"{met} of {len(rows)} met"


def group_value(ctx: dict):
    return indicator_value({**{k: v for k, v in ctx.items() if k not in ("indicator", "short", "level")}, "indicator_code": "OC1"})


def simple_did(ctx: dict):
    v = {(g, r): group_value({**ctx, "group": g, "round": r}) for g in ("Intervention", "Comparison") for r in ROUND_ORDER}
    return (v["Intervention", "Endline"] - v["Intervention", "Baseline"]) - (v["Comparison", "Endline"] - v["Comparison", "Baseline"])


def headline(ctx: dict):
    e = {c: first(c)(ctx) for c in ("estimate", "ci_low", "ci_high", "injected")}
    return f"The estimate is {e['estimate']:.1f} points (95% interval {e['ci_low']:.1f} to {e['ci_high']:.1f}). The generator put in {e['injected']:.1f} points."


MEASURES = {
    "Indicator Value": indicator_value, "Actual": actual, "Baseline Value": baseline, "Target": tracking("target"), "Margin of Error": tracking("margin_of_error"),
    "Achievement %": achievement, "Planned Change Reached %": planned, "Target Status": status,
    "Value by Type": divide("type", "weighted_sum", "weight", True), "Domain Score": divide("domain", "weighted_sum", "weight", True),
    "OC1 Group Value": group_value, "Simple Difference in Differences": simple_did,
    "Facilities Assessed": lambda ctx: float(pick("district", {**ctx, "indicator_code": "OC1"}, True)["facilities"].sum()),
    "Submissions": total("days", "submissions"), "Flagged Records": total("days", "flagged_submissions"), "Flag Rate %": divide("days", "flagged_submissions", "submissions"),
    "Flag Count": total("flags", "flagged"), "Check Precision %": divide("scores", "true_positive", "flagged"), "Check Recall %": divide("scores", "true_positive", "seeded"),
    "DQA Value": total("dqa", "value"), "DQA Limit": total("dqa", "target"), "DQA Result": dqa_result, "DQA Metrics Met": lambda ctx: float(pick("dqa", ctx)["met"].sum()),
    "Effect Estimate": first("estimate"), "Effect Low": first("ci_low"), "Effect High": first("ci_high"), "Injected Effect": first("injected"),
    "Outcome Effect": outcome("estimate"), "Outcome Low": outcome("ci_low"), "Outcome High": outcome("ci_high"), "Outcome Injected": outcome("injected"),
    "Pre-programme Difference": total("trend", "difference"), "Variation Share %": total("research", "share"), "Evaluation Headline": headline,
    "Data As Of": lambda ctx: f"Synthetic data, pipeline run of {data()['run']['run_date'].iloc[0]}",
    "Indicator Definition": lambda ctx: "Choose one indicator" if the_indicator(ctx) is None else the_indicator(ctx)["definition"],
}  # fmt: skip


def evaluate(name: str, ctx: dict):
    """Value of a measure under a filter context. The generated indicator measures start with the code."""
    code, _, rest = name.partition(" ")
    if code in set(data()["indicators"]["indicator_code"]) and name not in MEASURES:
        ctx = {**{k: v for k, v in ctx.items() if k not in ("indicator", "short", "level")}, "indicator_code": code}
        if rest == "Card Note":
            t = tracking("target")(ctx)
            digits = ",.0f" if the_indicator(ctx)["kind"] == "count" else ".0f"
            return "No target in this round" if t is None else f"Target {t:{digits}}, {achievement(ctx):.0%} reached"
        return MEASURES[{"Baseline": "Baseline Value"}.get(rest, rest)](ctx)
    return MEASURES[name](ctx)
