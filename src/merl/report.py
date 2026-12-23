"""The quarterly MERL report, written from the marts and rendered by Quarto to HTML and PDF (Typst).

Python fills in the numbers and draws the charts, so Quarto needs no Jupyter kernel and the text and the
charts always come from the same run.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from merl import store
from merl.config import EXPORTS, ROOT

REPORTS = ROOT / "reports"
FIGURES = REPORTS / "figures"
QUARTO = ROOT / ".tools" / "quarto-1.8.26" / "bin" / "quarto"
TEAL, SAND, GREY, CORAL, INK = "#14708A", "#E0A458", "#A9B8BD", "#C8553D", "#14323A"
STYLE = {
    "font.family": "DejaVu Sans", "font.size": 9, "text.color": INK, "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK,
    "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#C9D4D7", "svg.hashsalt": "merl", "figure.dpi": 100,
}  # fmt: skip


def results() -> dict:
    return json.loads((EXPORTS / "results.json").read_text())


def save(fig, name: str) -> None:
    fig.savefig(FIGURES / f"{name}.png", dpi=180, bbox_inches="tight", metadata={"Software": None})
    plt.close(fig)


def chart_outcomes(itt: pd.DataFrame) -> None:
    d = itt[(itt["survey_round"] == "endline") & (itt["indicator_code"].str.startswith("OC"))].iloc[::-1]
    fig, ax = plt.subplots(figsize=(7, 2.7))
    y = range(len(d))
    ax.hlines(y, d["baseline"], d["actual"], color="#CBD6D9", lw=5, zorder=1)
    ax.scatter(d["baseline"], y, s=60, color=SAND, label="Baseline", zorder=3)
    ax.errorbar(d["actual"], y, xerr=d["margin_of_error"], fmt="o", ms=8, color=TEAL, capsize=3, label="Endline (95% interval)", zorder=3)
    ax.scatter(d["target"], y, marker="|", s=420, color=INK, label="Target", zorder=4)
    ax.set_yticks(list(y), d["indicator_name"])
    ax.set_xlim(0, 80)
    ax.set_ylim(-0.6, len(d) - 0.2)
    ax.set_xlabel("Index points, or % of supported facilities")
    ax.legend(frameon=False, ncols=3, loc="lower center", bbox_to_anchor=(0.35, 1.0), fontsize=8.5)
    save(fig, "outcomes")


def chart_evaluation(groups: pd.DataFrame, r: dict, trend: pd.DataFrame) -> None:
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(9.6, 2.9), gridspec_kw={"width_ratios": [1.1, 1, 1.2], "wspace": 0.38})
    for arm, colour in (("intervention", TEAL), ("comparison", GREY)):
        g = groups[groups["arm"] == arm].sort_values("survey_round")
        a.plot(["Baseline", "Endline"], g["value"], "o-", color=colour, lw=2.4, label=arm.capitalize())
        for x, v in zip(("Baseline", "Endline"), g["value"], strict=True):
            a.annotate(f"{v:.1f}", (x, v), textcoords="offset points", xytext=(0, 8 if arm == "intervention" else -14), ha="center", fontsize=8.5)
    a.set_ylim(50, 75)
    a.margins(x=0.25)
    a.set_title("Mean readiness index", fontsize=9.5, loc="left")
    a.legend(frameon=False, fontsize=8, loc="upper left")
    e = r["evaluation"]
    b.errorbar([0], [e["estimate"]], yerr=[[e["estimate"] - e["ci_low"]], [e["ci_high"] - e["estimate"]]], fmt="o", ms=9, color=TEAL, capsize=5, lw=2)
    b.axhline(e["injected"], color=CORAL, ls="--", lw=1.4)
    b.text(0.95, e["injected"] + 0.25, f"injected {e['injected']:.1f}", color=CORAL, fontsize=8.5, ha="right")
    b.text(0.08, e["estimate"] + 0.6, f"{e['estimate']:.1f}", fontsize=9.5)
    b.axhline(0, color="#C9D4D7", lw=1)
    b.set_xlim(-1, 1)
    b.set_ylim(-1, 15)
    b.set_xticks([])
    b.set_title("Estimated effect, points", fontsize=9.5, loc="left")
    c.errorbar(trend["assessment_year"], trend["difference"], yerr=trend["ci_high"] - trend["difference"], fmt="o-", color=SAND, capsize=4, lw=1.8)
    c.axhline(0, color="#C9D4D7", lw=1)
    c.set_xticks([2023, 2024, 2025])
    c.set_ylim(-6, 6)
    c.set_title("Gap between groups before 2026, against 2025", fontsize=9.5, loc="left")
    save(fig, "evaluation")


def chart_enumerators(d: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 2.6))
    wide = d.pivot(index="enumerator_id", columns="survey_round", values="rate").sort_index()
    trained = d.drop_duplicates("enumerator_id").set_index("enumerator_id")["retrained_after_baseline"]
    x = range(len(wide))
    ax.bar([k - 0.2 for k in x], wide["baseline"], 0.38, color=SAND, label="Baseline")
    ax.bar([k + 0.2 for k in x], wide["endline"], 0.38, color=TEAL, label="Endline")
    ax.axhline(30, color=CORAL, ls="--", lw=1.1)
    ax.text(4.55, 51, "Dashed line: retraining at 30%", color=CORAL, fontsize=8, ha="left")
    ax.set_xticks(list(x), [i.removeprefix("EN-") + ("*" if trained[i] else "") for i in wide.index])
    ax.set_ylabel("% of records flagged")
    ax.legend(frameon=False, ncols=2, fontsize=8.5, loc="upper right", bbox_to_anchor=(1, 1.18))
    save(fig, "enumerators")


def md_table(headers: list[str], rows: list[list], align: str) -> str:
    rule = {"l": ":--", "r": "--:"}
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(rule[a] for a in align) + "|"]
    return "\n".join(out + ["| " + " | ".join("" if c is None else str(c) for c in row) + " |" for row in rows])


def itt_rows(itt: pd.DataFrame) -> list[list]:
    """Rows of the tracking table for the endline."""
    out = []
    for r in itt[itt["survey_round"] == "endline"].itertuples():
        count = r.indicator_code.startswith("OP")
        show = lambda v, c=count: "" if pd.isna(v) else f"{v:,.0f}" if c else f"{v:.1f}"  # noqa: E731
        actual = show(r.actual) + ("" if pd.isna(r.margin_of_error) else f" (± {r.margin_of_error:.1f})")
        out.append([r.indicator_code, r.indicator_name, r.unit, show(r.baseline), show(r.target), actual, f"{r.achievement_pct:.0f}%",
                    "" if count or pd.isna(r.planned_change_pct) else f"{r.planned_change_pct:.0f}%", r.status])
    return out


def findings(con, r: dict) -> list[dict]:
    """Three learning findings. Each one names the action in the tracker that answers it."""
    before, after, n = r["retrained"]
    o_before, o_after, o_n = r["not_retrained"]
    low = con.execute(
        """select domain, mean from (unpivot (select avg(score_amenities) amenities, avg(score_equipment) equipment, avg(score_precautions) precautions,
                  avg(score_diagnostics) diagnostics, avg(score_medicines) medicines from marts.fct_facility_round where survey_round = 'endline' and facility_type = 'hc2')
           on amenities, equipment, precautions, diagnostics, medicines into name domain value mean) order by mean limit 1""").fetchone()
    share = con.execute("select share from evaluation.research order by share desc limit 1").fetchone()[0]
    kits, visits = r["itt"]["OP3"], r["itt"]["OP2"]
    return [
        {"title": "Retrained enumerators sent cleaner data", "action": "A1",
         "text": f"The {n} enumerators with 30% or more of their baseline records flagged had refresher training. Their flag rate went from {before}% to {after}%. "
                 f"The other {o_n} went from {o_before}% to {o_after}%. Part of the fall is expected anyway, because the worst scores in one round tend to improve in the next. "
                 "The generator also builds in the improvement, so this shows that the pipeline can see it."},
        {"title": f"{low[0].capitalize()} is the domain that separates strong and weak facilities", "action": "A5",
         "text": f"It explains {share:.0%} of the variation in the index, the largest share of the five domains. In Health Centre II it is also the lowest score, {low[1]:.0f} out of 100 at the endline."},
        {"title": "Deliveries and visits ended below target", "action": "A4",
         "text": f"The programme delivered {kits['actual']:,.0f} of {kits['target']:,.0f} equipment kits and held {visits['actual']:,.0f} of {visits['target']:,.0f} supervision visits. "
                 "The outcome targets were still met, so the next plan can ask whether every visit is needed."},
    ]  # fmt: skip


def build_text(con, r: dict) -> str:
    itt = con.execute("select * from marts.mart_itt order by level desc, indicator_code").df()
    dqa = con.execute("select * from marts.mart_dqa order by standard, label").df()
    hfc = con.execute("select * from quality.hfc_scores where check_name <> 'all_checks'").df()
    labels = pd.read_csv(EXPORTS / "checks.csv").set_index("check_name")["check_label"]
    tracker = pd.read_csv(ROOT / "docs" / "merl" / "action-tracker.csv").set_index("action_id")
    groups = con.execute(
        "select arm, survey_round, sum(analysis_weight * value) / sum(analysis_weight) as value from intermediate.int_indicator_values where indicator_code = 'OC1' group by all").df()
    enumerators = con.execute("select enumerator_id, survey_round, 100.0 * flagged / submissions as rate, retrained_after_baseline from marts.mart_enumerator_round").df()
    FIGURES.mkdir(parents=True, exist_ok=True)
    with plt.rc_context(STYLE):
        chart_outcomes(itt)
        chart_evaluation(groups, r, con.execute("select * from evaluation.event_study order by 1").df())
        chart_enumerators(enumerators)

    e, t = r["evaluation"], r["pre_trends"]
    met = sum(1 for v in r["itt"].values() if v["status"] == "Met")
    close = sum(1 for v in r["itt"].values() if v["status"] == "Close")
    b, d = r["hfc"]["baseline"], r["hfc"]["endline"]
    wide = dqa.pivot(index=["standard", "label", "unit", "direction", "target"], columns="survey_round", values=["value", "met"])
    both = dqa[~dqa["met"]].groupby("label")["survey_round"].nunique()
    missed = [label[0].lower() + label[1:] for label in both[both == 2].index]
    missed_text = f"These metrics missed their limit in both rounds: {'; '.join(missed)}." if missed else "No metric missed its limit in both rounds."
    dqa_rows = []
    for (standard, label, unit, direction, target), row in wide.iterrows():
        cell = lambda k, row=row, unit=unit: "" if pd.isna(row["value"][k]) else f"{row['value'][k]:.1f}{'%' if unit == '%' else ''}"  # noqa: E731
        ok = row["met"]["endline"]
        dqa_rows.append([standard.capitalize(), label, f"{direction} {target:.0f}{'%' if unit == '%' else ' ' + unit}", cell("baseline"), cell("endline"), "Met" if ok else "Not met"])
    hfc_rows = [[labels[c], *[int(v) for v in hfc[hfc["check_name"] == c].set_index("survey_round").loc[["baseline", "endline"], ["seeded", "flagged", "true_positive"]].to_numpy().ravel()]]
                for c in labels.index]
    learning = "\n\n".join(
        f"### {k}. {f['title']}\n\n{f['text']}\n\n**Action {f['action']}:** {tracker.loc[f['action'], 'decision']}. Owner: {tracker.loc[f['action'], 'owner']}. "
        f"Due {pd.Timestamp(tracker.loc[f['action'], 'due_on']):%-d %B %Y}. Status: {tracker.loc[f['action'], 'status'].lower()}."
        for k, f in enumerate(findings(con, r), 1))
    tracker_rows = [[i, a.decision, a.owner, f"{pd.Timestamp(a.due_on):%-d %b %Y}", a.status] for i, a in tracker.iterrows()]
    return f"""---
title: "Quarterly MERL report"
subtitle: "Facility readiness programme (fictional), endline quarter, October to December 2026"
date: "{r['run_date']}"
date-format: "D MMMM YYYY"
lang: en
format:
  html:
    embed-resources: true
    toc: true
    theme: cosmo
    css: report.css
  typst:
    papersize: a4
    margin:
      x: 2cm
      y: 2cm
    mainfont: "DejaVu Sans"
    fontsize: 9pt
    include-in-header:
      text: '#set text(font: "DejaVu Sans")'
    include-before-body:
      text: '#set par(justify: false)'
---

> **Synthetic data.** This programme does not exist. A generator made every facility, answer and enumerator, and it put in a known effect.
> The report shows what the synthetic data shows. It is not evidence about any real programme. All numbers come from the pipeline run of {r['run_date']}.

## Summary

- **Targets:** {met} of {len(r['itt'])} indicators met their endline target. {close} more came within 10% of it.
- **Evaluation:** the estimated effect on the readiness index is {e['estimate']:.1f} points (95% interval {e['ci_low']:.1f} to {e['ci_high']:.1f}). The generator put in {e['injected']:.1f}.
- **Data quality:** the checks flagged {d['flagged']:.0f} of the endline records. {r['dqa']['endline']['met']} of {r['dqa']['endline']['total']} data quality metrics met their limit, against {r['dqa']['baseline']['met']} of {r['dqa']['baseline']['total']} at baseline.

## Indicator tracking table

{md_table(["Code", "Indicator", "Unit", "Baseline", "Target", "Actual", "Achieved", "Planned change", "Status"], itt_rows(itt), "lllrrrrrl")}

: {{tbl-colwidths="[7,29,10,10,8,14,10,10,8]"}}

Outcomes (OC) are weighted estimates for supported facilities, with a 95% margin of error. Outputs (OP) are counts. "Achieved" is the actual value divided by the target.
"Planned change" is the share of the change from baseline to target that happened.

![Outcomes at baseline and endline, with targets](figures/outcomes.png){{width=88%}}

## Evaluation result

The evaluation compares the change in supported districts with the change in comparison districts, for the {e['n']:.0f} facilities seen in both rounds.
The plan was committed before the endline data existed.

- The estimated effect is **{e['estimate']:.1f} points** (95% interval {e['ci_low']:.1f} to {e['ci_high']:.1f}, p = {e['p_value']:.3f}).
- The generator put in {e['injected']:.1f} points. The interval contains it.
- Routine assessments from 2023 to 2025 show no sign that the groups were already drifting apart (joint test p = {float(t['joint_p']):.2f}). This supports the main assumption but cannot prove it for 2026.
- With 16 districts, the interval is wide. The study could not tell a 5-point effect from a 12-point one.

![Change by group, estimated effect and the years before the programme](figures/evaluation.png)

## Data quality assessment

{md_table(["Standard", "Metric", "Limit", "Baseline", "Endline", "Endline status"], dqa_rows, "lllrrl")}

: {{tbl-colwidths="[13,38,19,10,10,10]"}}

The kit check is 100% because the generator does not create false delivery records. {missed_text}

## High-frequency checks

The checks ran on every record. The generator keeps a list of the problems it put in, so the checks can be scored.
At baseline, {b['precision']:.0%} of flagged records had a real problem and the checks found {b['recall']:.0%} of the problems. At the endline the figures were {d['precision']:.0%} and {d['recall']:.0%}.

{md_table(["Check", "Seeded, baseline", "Flagged", "Right", "Seeded, endline", "Flagged", "Right"], hfc_rows, "lrrrrrr")}

: {{tbl-colwidths="[34,11,11,11,11,11,11]"}}

![Records flagged by enumerator. A star marks refresher training after the baseline.](figures/enumerators.png){{width=92%}}

## Learning brief

What the synthetic data shows, and what the programme would do about it.

{learning}

## Action tracker

{md_table(["No.", "Decision", "Owner", "Due", "Status"], tracker_rows, "lllll")}

: {{tbl-colwidths="[6,46,18,15,15]"}}

## Notes

Not affiliated with ODK, KoboToolbox, WHO or Microsoft. The readiness index follows the style of the WHO SARA survey with a shorter list of items, so it cannot be compared with SARA results.
District boundaries are from Natural Earth (public domain). Methods are in `docs/merl/evaluation.md` and the indicator sheets in `docs/merl/pirs`.
"""


def quarto() -> str:
    """Quarto from .tools, or the one on the PATH, or QUARTO."""
    found = os.environ.get("QUARTO") or (str(QUARTO) if QUARTO.exists() else shutil.which("quarto"))
    if not found:
        raise SystemExit("Quarto is missing. Run tools/get_quarto.sh, which unpacks it into .tools/.")
    return found


def main() -> dict:
    r = results()
    with store.connect(read_only=True) as con:
        text = build_text(con, r)
    source = REPORTS / "quarterly-report.qmd"
    source.write_text(text, encoding="utf-8")
    epoch = str(int(pd.Timestamp(r["run_date"], tz="UTC").timestamp()))  # a fixed date inside the PDF
    for kind in ("html", "typst"):
        done = subprocess.run([quarto(), "render", source.name, "--to", kind], cwd=REPORTS, capture_output=True, text=True,
                              env=os.environ | {"SOURCE_DATE_EPOCH": epoch})
        if done.returncode:  # the report uses no Typst packages, so this step needs no network
            raise SystemExit(f"Quarto could not make the {kind} report:\n{done.stderr[-2000:]}")
    made = [REPORTS / "quarterly-report.html", REPORTS / "quarterly-report.pdf"]
    return {"run_date": r["run_date"], **{p.name: f"{p.stat().st_size // 1024} KB" for p in made}}


if __name__ == "__main__":
    print(json.dumps(main(), indent=1), Path.cwd())
