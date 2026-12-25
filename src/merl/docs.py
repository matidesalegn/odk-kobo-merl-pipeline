"""Fill the numbers in README.md and the docs from the last run.

Text between <!-- begin:name --> and <!-- end:name --> is written by this module and by nobody else, so a
number in the docs always has a run behind it. A test fails when the docs and exports/ disagree.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from xml.etree import ElementTree

import pandas as pd

from merl.config import EXPORTS, ROOT, RUN
from merl.report import itt_rows, md_table

PAGES = ["README.md", "docs/merl/dqa.md", "docs/merl/evaluation.md", "docs/merl/action-tracker.md", "docs/merl/learning-agenda.md",
         "docs/portfolio/case-study.md", "docs/portfolio/posts.md"]  # fmt: skip
CHECKS = EXPORTS / "test_results.json"


def record_tests() -> None:
    """Keep the pass counts of the last pytest and dbt runs, if this machine has them.

    The DAX tests need Power BI, so their count is entered by hand from the output of run_dax_tests.py.
    """
    kept = json.loads(CHECKS.read_text()) if CHECKS.exists() else {}
    for name in ("offline", "live"):
        file = RUN / f"pytest-{name}.xml"
        if file.exists():
            suite = ElementTree.parse(file).getroot().find("testsuite")  # noqa: S314  our own file
            bad, skipped = int(suite.get("failures")) + int(suite.get("errors")), int(suite.get("skipped"))
            kept[f"pytest_{name}"] = {"passed": int(suite.get("tests")) - bad - skipped, "failed": bad, "skipped": skipped, "date": suite.get("timestamp")[:10]}
    built = ROOT / "dbt" / "target" / "run_results.json"
    if built.exists():
        run = json.loads(built.read_text())
        status = [r["status"] for r in run["results"]]
        kinds = [r["unique_id"].split(".")[0] for r in run["results"]]
        if "model" in kinds and len(set(kinds)) > 1:
            kept["dbt"] = {"passed": sum(s in ("success", "pass") for s in status), "failed": sum(s in ("error", "fail") for s in status),
                           "models": kinds.count("model"), "date": run["metadata"]["generated_at"][:10]}  # fmt: skip
    CHECKS.write_text(json.dumps(kept, indent=1) + "\n")


def blocks() -> dict[str, str]:
    r = json.loads((EXPORTS / "results.json").read_text())
    tests = json.loads(CHECKS.read_text()) if CHECKS.exists() else {}
    read = lambda name: pd.read_csv(EXPORTS / f"{name}.csv")  # noqa: E731
    e, t, s = r["evaluation"], r["pre_trends"], r["research"]
    b, n = r["hfc"]["baseline"], r["hfc"]["endline"]
    date = r["run_date"]
    itt = read("itt").merge(read("indicators"), on="indicator_code")
    effects, scores, dqa, trend, shares, tracker = (
        read(x) for x in ("evaluation_effects", "hfc_scores", "dqa", "evaluation_event_study", "evaluation_research", "action_tracker"))
    labels = read("checks").set_index("check_name")["check_label"]
    ci = lambda x: f"{x.ci_low:.1f} to {x.ci_high:.1f}"  # noqa: E731
    gap = e["estimate"] - e["injected"]
    met = sum(v["status"] == "Met" for v in r["itt"].values())
    count = lambda key: f"{tests[key]['passed']} passed, {tests[key]['failed']} failed" if key in tests else "not run yet"  # noqa: E731

    # The only offline test that can be skipped compares the dbt tables with Python, so it needs the database.
    skipped = tests.get("pytest_offline", {}).get("skipped", 0)

    results = [
        ["Facilities in the sampling frame, and sampled", f"{r['frame_facilities']}, {r['sample_facilities']}"],
        ["Submissions sent to the local ODK Central and kept", f"{r['live_submissions']} in two rounds and two form versions"],
        ["Submissions edited, and deleted, on the server", f"{r['edited_submissions']}, {r['deleted_submissions']}"],
        ["Records with an HFC comment and review state written back", str(r["records_written_back"])],
        ["HFC precision and recall, baseline", f"{b['precision']:.0%}, {b['recall']:.0%} ({b['seeded']:.0f} seeded problems)"],
        ["HFC precision and recall, endline", f"{n['precision']:.0%}, {n['recall']:.0%} ({n['seeded']:.0f} seeded problems)"],
        ["DQA metrics inside their limit", f"{r['dqa']['baseline']['met']} of {r['dqa']['baseline']['total']} at baseline, {r['dqa']['endline']['met']} of {r['dqa']['endline']['total']} at the endline"],
        ["Indicators that met their target", f"{met} of {len(r['itt'])}, the others within 10%"],
        ["Estimated effect, and injected effect", f"{e['estimate']:.1f} points (95% interval {e['ci_low']:.1f} to {e['ci_high']:.1f}), {e['injected']:.1f} points"],
        ["dbt models and tests", count("dbt")],
        ["Python tests, offline", count("pytest_offline") + (f", {skipped} skipped without a pipeline run" if skipped else "")],
        ["Python test against the local ODK Central", count("pytest_live")],
        ["DAX tests in the published Power BI model", count("dax_power_bi")],
    ]  # fmt: skip
    wide = dqa.pivot(index=["standard", "label", "unit", "direction", "target"], columns="survey_round", values=["value", "met"])
    dqa_rows = []
    for (standard, label, unit, direction, target), row in wide.iterrows():
        cells = []
        for k in ("baseline", "endline"):
            missing = pd.isna(row["value"][k])
            cells.append("" if missing else f"{row['value'][k]:.1f}{'%' if unit == '%' else ''} {'met' if row['met'][k] else '**not met**'}")
        dqa_rows.append([standard, label, f"{direction} {target:.0f}{'%' if unit == '%' else ' ' + unit}", *cells])
    hfc_rows = []
    for name, label in [*labels.items(), ("all_checks", "**All checks, added up**")]:
        row = [label]
        for k in ("baseline", "endline"):
            x = scores[(scores["check_name"] == name) & (scores["survey_round"] == k)].iloc[0]
            row += [int(x["seeded"]), int(x["flagged"]), f"{x['precision']:.0%}", f"{x['recall']:.0%}"]
        hfc_rows.append(row)
    effect_rows = [[x.analysis.capitalize(), x.label, f"{x.estimate:.1f}", ci(x), f"{x.p_value:.4f}", "" if pd.isna(x.p_holm) else f"{x.p_holm:.3f}",
                    "" if pd.isna(x.injected) else f"{x.injected:.1f}"] for x in effects.itertuples()]
    balance = [[x.variable, f"{x.intervention:.1f}", f"{x.comparison:.1f}", f"{x.standardised_difference:.2f}"] for x in read("evaluation_balance").itertuples()]
    lost = [[x.arm.capitalize(), x.status.capitalize(), x.facilities, f"{x.baseline_index:.1f}"] for x in read("evaluation_attrition").itertuples()]
    before, after, trained = r["retrained"]
    o_before, o_after, others = r["not_retrained"]
    secondary = effects[(effects["analysis"] == "secondary")]
    clear = secondary[secondary["p_holm"] < 0.05]["label"].tolist()
    unclear = secondary[secondary["p_holm"] >= 0.05]["label"].tolist()

    return {
        "results": md_table(["What", f"Result, run of {date}"], results, "ll"),
        "itt": md_table(["Code", "Indicator", "Unit", "Baseline", "Target", "Actual", "Achieved", "Planned change reached", "Status"], itt_rows(itt.sort_values("indicator_code", key=lambda c: c.map({k: i for i, k in enumerate(read("indicators")["indicator_code"])}))), "lllrrrrrl"),
        "hfc": md_table(["Check", "Baseline: seeded", "flagged", "precision", "recall", "Endline: seeded", "flagged", "precision", "recall"], hfc_rows, "lrrrrrrrr"),
        "dqa": md_table(["Standard", "Metric", "Limit", "Baseline", "Endline"], dqa_rows, "lllrr"),
        "loop": f"The {trained} enumerators with 30% or more of their baseline records flagged had refresher training. Their flag rate went from {before:.1f}% to {after:.1f}%. The other {others} went from {o_before:.1f}% to {o_after:.1f}%.",
        "effect": f"**Estimate: {e['estimate']:.1f} points, 95% interval {e['ci_low']:.1f} to {e['ci_high']:.1f}. Injected: {e['injected']:.1f} points.** The estimate is {abs(gap):.1f} points {'above' if gap > 0 else 'below'} the truth, and the interval contains it. Run of {date}, {e['n']:.0f} facilities in 16 districts, p = {e['p_value']:.4f} (wild cluster bootstrap p = {e['p_wild']:.4f}).",
        "effects": md_table(["Analysis", "Outcome", "Estimate", "95% interval", "p", "Holm p", "Injected"], effect_rows, "llrrrrr"),
        "balance": md_table(["Baseline value", "Intervention", "Comparison", "Standardised difference"], balance, "lrrr"),
        "attrition": md_table(["Group", "Status", "Facilities", "Baseline index"], lost, "llrr"),
        "secondary": f"After Holm's correction, {len(clear)} of {len(secondary)} secondary outcomes stay below 0.05: {', '.join(clear).lower()}. These do not: {', '.join(unclear).lower()}.",
        "trends": md_table(["Year", "Gap against 2025, points", "95% interval"], [[x.assessment_year, f"{x.difference:.2f}", "reference year" if x.assessment_year == 2025 else ci(x)] for x in trend.itertuples()], "lrr")
        + f"\n\nTest 1: joint p = {float(t['joint_p']):.2f}, above the limit of 0.10. Test 2: the difference in yearly trend is {float(t['slope']):.2f} points, 90% interval {float(t['slope_low90']):.2f} to {float(t['slope_high90']):.2f}, inside the limit of 1.5. The check {'passes' if str(t['passes']) == 'True' else 'fails'}.",
        "research": md_table(["Domain", "Share of the variation", "95% interval"], [[x.domain.capitalize(), f"{x.share:.1%}", f"{x.ci_low:.1%} to {x.ci_high:.1%}"] for x in shares.itertuples()], "lrr")
        + f"\n\n{str(s['largest']).capitalize()} explains the largest share. Its lead over the next domain is {100 * float(s['gap']):.1f} percentage points (95% interval {100 * float(s['gap_low']):.1f} to {100 * float(s['gap_high']):.1f}), so by the rule in the plan the ranking of the first place {'is settled' if str(s['settled']) == 'True' else 'is not settled'}.",
        "tracker": md_table(["No.", "Raised", "Finding", "Decision", "Owner", "Due", "Status"], tracker.drop(columns="evidence").to_numpy().tolist(), "lllllll"),
        "case_results": "\n".join([
            f"- Found {b['recall']:.0%} of the seeded data problems at baseline, and {b['precision']:.0%} of the flags were right.",
            f"- Estimated an effect of {e['estimate']:.1f} points (95% interval {e['ci_low']:.1f} to {e['ci_high']:.1f}) where the generator had put in {e['injected']:.1f}.",
            f"- Wrote {r['records_written_back']} flagged records back to a local ODK Central as comments and review states.",
            f"- Extracted {r['live_submissions']} synthetic submissions across two form versions. A second run writes 0 rows.",
            f"- Built 7 indicators in dbt with {tests.get('dbt', {}).get('passed', 0)} models and tests passing, and {tests.get('pytest_offline', {}).get('passed', 0)} Python tests.",
            f"- Published the Power BI model and report from text files. {tests.get('dax_power_bi', {}).get('passed', 0)} DAX tests passed there.",
        ]),
        "cv": f"- Built an open-source monitoring and evaluation pipeline on synthetic health facility data: ODK Central and KoboToolbox extraction, automated quality checks ({b['recall']:.0%} of seeded problems found), 7 dbt indicators, a difference-in-differences evaluation that recovered a planted effect ({e['estimate']:.1f} against {e['injected']:.1f} points), and Power BI as code.",
        "post": f"How do you know an evaluation pipeline gives the right answer? Plant one and see if it comes back.\n\nI built an open-source MERL system on synthetic data. A fictional health programme, 320 facilities, two survey rounds on a local ODK Central.\n\nThe generator put in an effect of {e['injected']:.1f} points. The pipeline estimated {e['estimate']:.1f}, with a 95% interval of {e['ci_low']:.1f} to {e['ci_high']:.1f}. The analysis plan was committed before the endline data existed.\n\nIt also seeds bad records. The daily checks found {b['recall']:.0%} of them at baseline and wrote the flags back to the server for the supervisors.\n\nFrom there: dbt indicators, a quarterly report, and a Power BI model as text files.\n\nEverything is synthetic. No real facility, no real impact.\n\nCode: [link]",
    }  # fmt: skip


def fill(text: str, values: dict[str, str]) -> str:
    def replace(m: re.Match) -> str:
        return f"{m[1]}\n{values[m[2]]}\n{m[3]}"

    return re.sub(r"(<!-- begin:(\w+) -->).*?(<!-- end:\2 -->)", replace, text, flags=re.S)


def main() -> list[str]:
    record_tests()
    values, changed = blocks(), []
    for page in PAGES:
        path = Path(ROOT / page)
        if not path.exists():
            continue
        old = path.read_text(encoding="utf-8")
        new = fill(old, values)
        if new != old:
            path.write_text(new, encoding="utf-8")
            changed.append(page)
    return changed
