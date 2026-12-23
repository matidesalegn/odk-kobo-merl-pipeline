from openpyxl import load_workbook
from pyxform.xls2xform import convert

from merl.config import ROOT, items
from merl.form import build


def _xform(version):
    return convert(xlsform=str(ROOT / "forms" / version["file"]), validate=False).xform


def test_built_forms_match_their_sources(tmp_path):
    for version in build.versions():
        path = tmp_path / version["file"]
        build.workbook_for(version).save(path)
        built, committed = load_workbook(path), load_workbook(ROOT / "forms" / version["file"])
        for sheet in ("survey", "choices", "settings"):
            assert list(built[sheet].values) == list(committed[sheet].values)


def test_form_uses_the_features_the_pipeline_relies_on():
    xml = _xform(build.versions()[0])
    for text in ("jr:requiredMsg", "relevant=", "constraint=", "calculate=", "<repeat", 'type="geopoint"', "itemset"):
        assert text in xml
    assert "[district =  /data/visit/district ]" in " ".join(xml.split()) or "district=" in xml.replace(" ", "")


def test_version_2_renames_one_field_and_nothing_else():
    v1, v2 = build.versions()
    names = [{r[1] for r in build.workbook_for(v)["survey"].iter_rows(values_only=True)} for v in (v1, v2)]
    assert names[0] - names[1] == {"outpatient_visits_last_month"}
    assert names[1] - names[0] == {"opd_visits_last_month"}


def test_device_score_divides_by_the_number_of_items():
    rows = {r["name"]: r for r in build._read("survey.csv") if r["name"].startswith("score_")}
    for domain, spec in items().items():
        assert f"div {len(spec['items'])} * 100" in rows[f"score_{domain}"]["calculation"]
