"""The indicator definitions, and the SQL marts against the same numbers computed in Python."""

import pytest

from merl import reference, warehouse
from merl.config import DB_PATH
from merl.estimate import analysis_table, stratified_mean
from merl.reference import indicators
from merl.store import connect


def test_every_indicator_is_fully_defined():
    needed = {"code", "name", "level", "unit", "kind", "definition", "numerator", "denominator", "method", "source", "frequency",
              "scope", "baseline_round", "targets", "disaggregation", "dqa_notes", "limitations"}
    for i in indicators():
        assert needed <= set(i), i["code"]
        assert i["kind"] == "count" or i["column"]
    assert {i["level"] for i in indicators()} == {"Output", "Outcome"}


@pytest.mark.skipif(not DB_PATH.exists(), reason="needs a pipeline run")
def test_dbt_and_python_agree_on_every_estimate():
    with connect(read_only=True) as con:
        table = analysis_table(con)
        mart = con.execute("select * from marts.mart_indicator_estimates where indicator_code = 'OC1' and not is_suppressed").df()
        facts = con.execute("select instance_id, readiness_index from marts.fct_facility_round").df()
    merged = table.merge(facts, on="instance_id", suffixes=("_py", "_sql"))
    assert len(merged) == len(table) == len(facts)
    assert (merged["readiness_index_py"] - merged["readiness_index_sql"]).abs().max() < 1e-9
    columns = {"all": None, "arm": "arm", "region": "region", "district": "district_code", "facility_type": "facility_type"}
    checked = 0
    for row in mart[mart["disaggregation"].isin(columns)].itertuples():
        g = table[table["survey_round"] == row.survey_round]
        if columns[row.disaggregation]:
            g = g[g[columns[row.disaggregation]] == row.group_value]
        e = stratified_mean(g["readiness_index"], g["weight"], g["stratum"], g["stratum_frame_n"])
        assert (row.estimate, row.standard_error, row.margin_of_error) == pytest.approx((e.value, e.se, e.margin), rel=1e-9)
        checked += 1
    assert checked >= 26


def test_reference_rows_match_the_yaml():
    assert list(reference.indicator_rows()["indicator_code"]) == [i["code"] for i in indicators()]
    assert callable(warehouse.dbt_build)
