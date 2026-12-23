"""Write powerbi/tests/dax_tests.json: DAX queries with the answers worked out in DuckDB.

    uv run python powerbi/tools/expected_values.py

The answers come from the facility-level tables in the warehouse, not from the exported files that the
model reads. So a passing test shows that the export, the model and the DAX agree with the warehouse.
"""

from __future__ import annotations

import json
from pathlib import Path

from merl import store

OUT = Path(__file__).resolve().parents[1] / "tests" / "dax_tests.json"
VALUES = "intermediate.int_indicator_values"
WEIGHTED = "sum(analysis_weight * value) / sum(analysis_weight)"


def one(measure: str, *filters: str) -> str:
    inside = ", ".join([f"[{measure}]", *filters])
    return f'EVALUATE ROW ( "v", CALCULATE ( {inside} ) )' if filters else f'EVALUATE ROW ( "v", [{measure}] )'


def tidy(value):
    return round(value, 9) if isinstance(value, float) else value


def build(con) -> list[dict]:
    tests: list[dict] = []

    def scalar(name: str, dax: str, sql: str, tolerance: float = 1e-6) -> None:
        tests.append({"name": name, "kind": "scalar", "dax": dax, "expected": tidy(con.execute(sql).fetchone()[0]), "tolerance": tolerance})

    def rows(name: str, dax: str, sql: str, tolerance: float = 1e-6) -> None:
        tests.append({"name": name, "kind": "table", "dax": dax, "expected": [[tidy(v) for v in r] for r in con.execute(sql).fetchall()], "tolerance": tolerance})

    # every indicator: actual, target and achievement at the endline, baseline where there is one
    for code, kind, scope, base in con.execute("select indicator_code, kind, scope, baseline_round from reference.indicators order by sort_order").fetchall():
        arm = "and arm = 'intervention'" if scope == "supported facilities" else ""
        if kind == "count":
            source = {"OP1": "select count(distinct facility_id) from marts.fct_facility_round where survey_round = '{r}'",
                      "OP2": "select count(*) from reference.programme_log where activity = 'supervision_visit'",
                      "OP3": "select count(*) from reference.programme_log where activity = 'kit_delivered'"}[code]  # fmt: skip
        else:
            source = f"select {WEIGHTED} from {VALUES} where indicator_code = '{code}' and survey_round = '{{r}}' {arm}"
        end = source.format(r="endline")
        target = f"(select target_endline from reference.indicators where indicator_code = '{code}')"
        scalar(f"{code}_actual", one(f"{code} Actual"), end)
        scalar(f"{code}_target", one(f"{code} Target"), f"select {target}")
        scalar(f"{code}_achievement", one(f"{code} Achievement %"), f"select ({end}) / {target}")
        if base:
            scalar(f"{code}_baseline", one(f"{code} Baseline"), source.format(r="baseline"))

    oc1 = "Indicators[Indicator Code] = \"OC1\""
    # disaggregations
    rows("index_by_district", f"EVALUATE CALCULATETABLE ( SUMMARIZECOLUMNS ( Districts[District Code], \"v\", [Indicator Value] ), {oc1} ) ORDER BY Districts[District Code]",
         f"select district_code, {WEIGHTED} from {VALUES} where indicator_code = 'OC1' and survey_round = 'endline' group by 1 order by 1")
    rows("index_by_type_and_group", "EVALUATE CALCULATETABLE ( SUMMARIZECOLUMNS ( 'Study Groups'[Study Group], 'Facility Types'[Facility Type Code], \"v\", [Value by Type] ), "
         f"{oc1} ) ORDER BY 'Study Groups'[Study Group], 'Facility Types'[Facility Type Code]",
         f"""select upper(arm[1]) || arm[2:], facility_type, {WEIGHTED} from {VALUES} where indicator_code = 'OC1' and survey_round = 'endline' group by 1, 2 order by 1, 2""")
    rows("index_by_group_and_round", "EVALUATE SUMMARIZECOLUMNS ( 'Study Groups'[Study Group], Rounds[Survey Round], \"v\", [OC1 Group Value] ) ORDER BY 'Study Groups'[Study Group], Rounds[Survey Round]",
         f"select upper(arm[1]) || arm[2:], survey_round, {WEIGHTED} from {VALUES} where indicator_code = 'OC1' group by 1, 2 order by 1, 2")
    rows("domain_scores_endline", "EVALUATE SUMMARIZECOLUMNS ( 'Domain Results'[Domain], \"v\", [Domain Score] ) ORDER BY 'Domain Results'[Domain]",
         " union all ".join(f"select '{d.capitalize()}', sum(analysis_weight * score_{d}) / sum(analysis_weight) from marts.fct_facility_round where survey_round = 'endline'"
                            for d in ("amenities", "diagnostics", "equipment", "medicines", "precautions")))
    # the region roles filter the same table as a region slicer
    scalar("index_northern_region", one("Actual", oc1, 'Regions[Region] = "Northern"'),
           f"select {WEIGHTED} from {VALUES} where indicator_code = 'OC1' and survey_round = 'endline' and arm = 'intervention' and region = 'Northern'")
    # data quality
    both = "(select * from marts.mart_hfc_daily)"
    scalar("submissions", one("Submissions"), f"select sum(submissions)::int from {both}")
    scalar("flag_rate_baseline", one("Flag Rate %", 'Rounds[Survey Round] = "baseline"'), f"select sum(flagged_submissions) / sum(submissions) from {both} where survey_round = 'baseline'")
    rows("flag_rate_by_enumerator_endline",
         "EVALUATE CALCULATETABLE ( SUMMARIZECOLUMNS ( Enumerators[Enumerator], \"v\", [Flag Rate %] ), Rounds[Survey Round] = \"endline\" ) ORDER BY Enumerators[Enumerator]",
         "select enumerator_id, flagged / submissions from marts.mart_enumerator_round where survey_round = 'endline' order by 1")
    rows("flags_by_check", "EVALUATE SUMMARIZECOLUMNS ( Checks[Check Code], \"v\", [Flag Count] ) ORDER BY Checks[Check Code]",
         "select f.check_name, count(*) from quality.hfc_flags f join silver.submissions s using (instance_id) where s.deleted_at is null group by 1 order by 1")
    for m, column in (("Precision", "flagged"), ("Recall", "seeded")):
        scalar(f"check_{m.lower()}_baseline", one(f"Check {m} %", 'Rounds[Survey Round] = "baseline"'),
               f"select sum(true_positive) / sum({column}) from quality.hfc_scores where survey_round = 'baseline' and check_name <> 'all_checks'")
    rows("dqa_metrics_met", "EVALUATE SUMMARIZECOLUMNS ( Rounds[Survey Round], \"v\", [DQA Metrics Met] ) ORDER BY Rounds[Survey Round]",
         "select survey_round, count(*) filter (where met) from quality.dqa group by 1 order by 1")
    # evaluation
    for name, column in (("Effect Estimate", "estimate"), ("Effect Low", "ci_low"), ("Effect High", "ci_high"), ("Injected Effect", "injected")):
        scalar(name.lower().replace(" ", "_"), one(name), f"select {column} from evaluation.effects where analysis = 'primary'")
    scalar("simple_did", one("Simple Difference in Differences"),
           f"""with g as (select arm, survey_round, {WEIGHTED} as v from {VALUES} where indicator_code = 'OC1' group by all)
               select sum(v * case when survey_round = 'endline' then 1 else -1 end * case when arm = 'intervention' then 1 else -1 end) from g""")
    return tests


def main() -> None:
    with store.connect(read_only=True) as con:
        tests = build(con)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"source": "facility-level tables in the local DuckDB warehouse", "tests": tests}, indent=1) + "\n")
    print(f"{len(tests)} DAX tests written")


if __name__ == "__main__":
    main()
