"""Small aggregated files for Power BI, the report and the tracking table.

Nothing here is about a single facility. Results are sums over districts (about 20 facilities each) or over
facility types within a region and group (8 or more), so every result holds at least 5 facilities. The files by
enumerator and day count single visits, without answers or facilities. Keeping the numerator and the
denominator lets a tool roll the numbers up correctly.
"""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from datetime import UTC, datetime

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from merl import store
from merl.boundaries import district_shapes
from merl.config import EXPORTS, ROOT, programme
from merl.quality.hfc import rules

MINIMUM_CELL = 5
ARM_LABEL = {"intervention": "Intervention", "comparison": "Comparison"}


def tables(con) -> dict[str, pd.DataFrame]:
    q = lambda sql: con.execute(sql).df()  # noqa: E731
    p = programme()
    out: dict[str, pd.DataFrame] = {}

    out["indicators"] = q("select sort_order, indicator_code, indicator_name, level, unit, kind, scope, definition from reference.indicators order by 1")
    out["rounds"] = q("select round_order, survey_round, round_label, starts_on from reference.rounds order by 1")
    out["regions"] = pd.DataFrame({"region": p["regions"]})
    shapes = district_shapes()
    out["districts"] = pd.DataFrame(
        [{"district_code": d["code"], "district": d["name"], "region": d["region"], "study_group": ARM_LABEL[d["arm"]],
          "longitude": round(shapes[d["code"]].representative_point().x, 2), "latitude": round(shapes[d["code"]].representative_point().y, 2)}
         for d in p["districts"]]
    )
    out["facility_types"] = q("select sort_order, facility_type, facility_type_label from reference.facility_types order by 1")
    out["checks"] = pd.DataFrame(
        [{"check_name": k, "check_label": v["label"], "standard": v["standard"].capitalize(), "rule": v["rule"]} for k, v in rules()["checks"].items()]
    )

    sums = """count(*) as facilities, round(sum(analysis_weight), 6) as weight, round(sum(analysis_weight * value), 6) as weighted_sum"""
    out["results_by_district"] = q(
        f"select survey_round, district_code, indicator_code, {sums} from intermediate.int_indicator_values group by all order by all")
    out["results_by_type"] = q(
        f"""select survey_round, region, arm as study_group, facility_type, indicator_code, {sums}
            from intermediate.int_indicator_values group by all order by all""")
    out["results_by_type"]["study_group"] = out["results_by_type"]["study_group"].map(ARM_LABEL)
    domains = " union all ".join(
        f"select survey_round, district_code, '{d}' as domain, analysis_weight, score_{d} as value from marts.fct_facility_round"
        for d in ("amenities", "equipment", "precautions", "diagnostics", "medicines"))
    out["domains_by_district"] = q(f"select survey_round, district_code, domain, {sums} from ({domains}) group by all order by all")
    out["output_counts"] = q("select survey_round, district_code, indicator_code, value from marts.mart_output_counts order by all")
    out["itt"] = q(
        """select indicator_code, survey_round, baseline, target, actual, margin_of_error, achievement_pct, planned_change_pct, status
           from marts.mart_itt order by indicator_code, round_order""")
    out["hfc_daily"] = q(
        """unpivot (select field_day, survey_round, enumerator_id, submissions, duplicate, speeder, out_of_range, gps_outside, logic_break, late_edit
                    from marts.mart_hfc_daily)
           on duplicate, speeder, out_of_range, gps_outside, logic_break, late_edit into name check_name value flagged""")
    out["enumerator_days"] = q(
        "select field_day, survey_round, enumerator_id, submissions, flagged_submissions from marts.mart_hfc_daily order by all")
    out["hfc_daily"] = out["hfc_daily"][out["hfc_daily"]["flagged"] > 0].drop(columns="submissions").sort_values(["field_day", "enumerator_id", "check_name"])
    for name in ("hfc_daily", "enumerator_days"):
        out[name]["field_day"] = pd.to_datetime(out[name]["field_day"]).dt.strftime("%Y-%m-%d")
    out["enumerators"] = q(
        """select enumerator_id, any_value(region) as region, bool_or(retrained_after_baseline) as retrained from marts.mart_enumerator_round
           join (select distinct s.enumerator_id, facility_sample.region from reference.facility_sample join silver.submissions s using (facility_id)
                 where s.source = 'odk_central') using (enumerator_id) group by 1 order by 1""")
    out["hfc_scores"] = q("select * from quality.hfc_scores order by 1, 2")
    out["dqa"] = q("select survey_round, standard, metric, label, value, unit, target, direction, met from marts.mart_dqa order by 1, 2, 3")
    out["dqa"]["standard"] = out["dqa"]["standard"].str.capitalize()
    out["evaluation_effects"] = q(
        """select analysis, outcome, label, estimate, se, ci_low, ci_high, p_value, p_holm, p_wild, injected, n
           from evaluation.effects order by case analysis when 'primary' then 1 when 'secondary' then 2 else 3 end, outcome""")
    out["evaluation_event_study"] = q("select * from evaluation.event_study order by 1")
    out["evaluation_research"] = q("select * from evaluation.research order by share desc")
    out["evaluation_attrition"] = q("select * from evaluation.attrition order by all")
    out["evaluation_balance"] = q("select * from evaluation.balance")
    out["action_tracker"] = pd.read_csv(ROOT / "docs" / "merl" / "action-tracker.csv")
    out["run_info"] = pd.DataFrame([{"run_date": today()}])
    return out


def today() -> str:
    return datetime.now(UTC).strftime("%d %B %Y").lstrip("0")


def check_cells(frames: dict[str, pd.DataFrame]) -> None:
    """Refuse to write a file with a cell of fewer than 5 facilities."""
    for name in ("results_by_district", "results_by_type", "domains_by_district"):
        small = frames[name][frames[name]["facilities"] < MINIMUM_CELL]
        if len(small):
            raise SystemExit(f"{name} has {len(small)} cells with fewer than {MINIMUM_CELL} facilities")


def write_tracking_table(itt: pd.DataFrame, indicators: pd.DataFrame) -> None:
    df = indicators[["indicator_code", "indicator_name", "level", "unit"]].merge(itt, on="indicator_code")
    df.to_csv(EXPORTS / "indicator_tracking_table.csv", index=False, float_format="%.2f", lineterminator="\n")
    wb = Workbook()
    wb.properties.created = wb.properties.modified = datetime(2026, 1, 1)
    ws = wb.active
    ws.title = "ITT"
    ws.append(["Indicator tracking table. Fictional programme, synthetic data."])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append(["Outcomes are weighted estimates for supported facilities, with a 95% margin of error."])
    ws.append([])
    heads = ["Code", "Indicator", "Level", "Unit", "Round", "Baseline", "Target", "Actual", "Margin of error", "Achievement %", "Planned change reached %", "Status"]
    ws.append(heads)
    fill = {"Met": "D7EFE3", "Close": "FCEFC9", "Not met": "F7D9CF"}
    for r in df.itertuples():
        ws.append([r.indicator_code, r.indicator_name, r.level, r.unit, r.survey_round.capitalize(),
                   *[None if pd.isna(v) else round(float(v), 1) for v in (r.baseline, r.target, r.actual, r.margin_of_error, r.achievement_pct, r.planned_change_pct)], r.status])
        if r.status in fill:
            ws.cell(ws.max_row, 12).fill = PatternFill("solid", fgColor=fill[r.status])
    for c in ws[4]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="14465A")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for k, width in enumerate([8, 46, 10, 11, 10, 10, 10, 10, 11, 13, 15, 11], 1):
        ws.column_dimensions[get_column_letter(k)].width = width
    ws.freeze_panes = "A5"
    save_stable(wb, EXPORTS / "indicator_tracking_table.xlsx")


def save_stable(wb: Workbook, path) -> None:
    """Save with fixed dates inside, so the same numbers always give the same file."""
    first = io.BytesIO()
    wb.save(first)
    with zipfile.ZipFile(first) as old, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as new:
        for name in old.namelist():
            body = old.read(name)
            if name == "docProps/core.xml":
                body = re.sub(rb"(<dcterms:modified[^>]*>)[^<]*", rb"\g<1>2026-01-01T00:00:00Z", body)
            new.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), body, zipfile.ZIP_DEFLATED)


def results_summary(con, frames: dict[str, pd.DataFrame]) -> dict:
    """The headline numbers. README, docs and the report all read this file."""
    one = lambda sql: con.execute(sql).fetchone()  # noqa: E731
    primary = frames["evaluation_effects"].iloc[0]
    summary = dict(con.execute("select name, value from evaluation.summary").fetchall())
    scores = frames["hfc_scores"][frames["hfc_scores"]["check_name"] == "all_checks"].set_index("survey_round")
    return {
        "run_date": today(),
        "frame_facilities": one("select count(*) from reference.sampling_frame")[0],
        "sample_facilities": one("select count(*) from reference.facility_sample")[0],
        "live_submissions": one("select count(*) from silver.submissions where deleted_at is null and source = 'odk_central'")[0],
        "deleted_submissions": one("select count(*) from silver.submissions where deleted_at is not null and source = 'odk_central'")[0],
        "edited_submissions": one("select count(*) from silver.submissions where edits > 0 and source = 'odk_central'")[0],
        "staff_rows": one("select count(*) from silver.staff where source = 'odk_central'")[0],
        "form_versions": one("select count(distinct form_version) from silver.submissions where source = 'odk_central'")[0],
        "records_written_back": one("select count(*) from ops.writebacks where source = 'odk_central'")[0],
        "hfc": {r: {k: float(scores.loc[r, k]) for k in ("seeded", "flagged", "precision", "recall")} for r in scores.index},
        "dqa": {r: {"met": int(g["met"].sum()), "total": len(g)} for r, g in frames["dqa"].groupby("survey_round")},
        "evaluation": {k: float(primary[k]) for k in ("estimate", "ci_low", "ci_high", "p_value", "p_wild", "injected", "n")},
        "pre_trends": {k.removeprefix("trend_"): v for k, v in summary.items() if k.startswith("trend_")},
        "research": {k.removeprefix("research_"): v for k, v in summary.items() if k.startswith("research_")},
        "itt": {r.indicator_code: {"baseline": None if pd.isna(r.baseline) else float(r.baseline), "target": float(r.target), "actual": float(r.actual),
                                   "margin": None if pd.isna(r.margin_of_error) else float(r.margin_of_error), "status": r.status}
                for r in frames["itt"][frames["itt"]["survey_round"] == "endline"].itertuples()},
        "retrained": con.execute(
            """select round(100.0 * sum(flagged) filter (where survey_round = 'baseline') / sum(submissions) filter (where survey_round = 'baseline'), 1),
                      round(100.0 * sum(flagged) filter (where survey_round = 'endline') / sum(submissions) filter (where survey_round = 'endline'), 1),
                      count(distinct enumerator_id)::int
               from marts.mart_enumerator_round where retrained_after_baseline""").fetchone(),
        "not_retrained": con.execute(
            """select round(100.0 * sum(flagged) filter (where survey_round = 'baseline') / sum(submissions) filter (where survey_round = 'baseline'), 1),
                      round(100.0 * sum(flagged) filter (where survey_round = 'endline') / sum(submissions) filter (where survey_round = 'endline'), 1),
                      count(distinct enumerator_id)::int
               from marts.mart_enumerator_round where not retrained_after_baseline""").fetchone(),
    }


def tidy(value):
    """Round every float to 6 places, so that the last digits of a sum do not change the file."""
    if isinstance(value, dict):
        return {k: tidy(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [tidy(v) for v in value]
    if isinstance(value, str) and re.fullmatch(r"-?\d+\.\d+(e-?\d+)?", value):
        return round(float(value), 6)
    return round(value, 6) if isinstance(value, float) else value


def main() -> dict:
    EXPORTS.mkdir(parents=True, exist_ok=True)
    with store.connect(read_only=True) as con:
        frames = tables(con)
        check_cells(frames)
        for name, df in frames.items():
            df.to_csv(EXPORTS / f"{name}.csv", index=False, float_format="%.6f", lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
        write_tracking_table(frames["itt"], frames["indicators"])
        summary = results_summary(con, frames)
    (EXPORTS / "results.json").write_text(json.dumps(tidy(summary), indent=1) + "\n")
    return {"files": len(frames) + 3, "rows": sum(len(f) for f in frames.values()), "run_date": summary["run_date"]}

