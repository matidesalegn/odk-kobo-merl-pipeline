"""The Power BI project, checked without Power BI: structure, freshness and the answers in the exported files."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "powerbi" / "tools"))

import build_model  # noqa: E402
import measures  # noqa: E402
from check_model import Checker  # noqa: E402

TESTS = {t["name"]: t for t in json.loads((ROOT / "powerbi" / "tests" / "dax_tests.json").read_text())["tests"]}


def test_model_passes_the_static_checks():
    checker = Checker(ROOT / "powerbi" / "Merl.SemanticModel" / "definition")
    checker.run()
    assert not checker.errors


def test_committed_model_matches_the_indicator_list(tmp_path, monkeypatch):
    monkeypatch.setattr(build_model, "MODEL", tmp_path)
    build_model.main()
    made = {p.relative_to(tmp_path): p.read_text() for p in tmp_path.rglob("*") if p.is_file()}
    kept = {p.relative_to(ROOT / "powerbi/Merl.SemanticModel"): p.read_text() for p in (ROOT / "powerbi/Merl.SemanticModel").rglob("*") if p.is_file()}
    assert made == kept


def test_every_indicator_has_its_measures():
    text = (ROOT / "powerbi/Merl.SemanticModel/definition/tables/_Measures.tmdl").read_text()
    for code in measures.data()["indicators"]["indicator_code"]:
        for part in ("Actual", "Target", "Achievement %"):
            assert f"measure '{code} {part}'" in text


def test_one_role_for_each_region():
    from merl.config import programme

    roles = {p.stem for p in (ROOT / "powerbi/Merl.SemanticModel/definition/roles").glob("*.tmdl")}
    assert roles == {f"{r} region" for r in programme()["regions"]}


@pytest.mark.parametrize("name", [n for n, t in TESTS.items() if t["kind"] == "scalar"])
def test_exported_files_give_the_expected_answer(name):
    """Same filters as the DAX test, same answer, from the files that the model reads."""
    t = TESTS[name]
    call = re.search(r"\[([^\]]+)\](.*)", t["dax"])
    ctx = {}
    for table, column, value in re.findall(r"'?([A-Za-z ]+?)'?\[([^\]]+)\] = \"([^\"]+)\"", call[2]):
        key = "indicator_code" if column == "Indicator Code" else measures.KEYS[table.strip(), column]
        ctx[key] = value.capitalize() if key == "round" else value
    assert measures.evaluate(call[1], ctx) == pytest.approx(t["expected"], rel=t["tolerance"])


def test_exported_files_give_the_expected_district_values():
    for code, value in TESTS["index_by_district"]["expected"]:
        assert measures.evaluate("Indicator Value", {"indicator_code": "OC1", "district_code": code}) == pytest.approx(value, rel=1e-6)
    for check, value in TESTS["flags_by_check"]["expected"]:
        assert measures.evaluate("Flag Count", {"check_code": check}) == value
    for enumerator, value in TESTS["flag_rate_by_enumerator_endline"]["expected"]:
        assert measures.evaluate("Flag Rate %", {"enumerator": enumerator, "round": "Endline"}) == pytest.approx(value, rel=1e-6)
