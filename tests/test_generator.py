"""The generator: reproducible, on target, and honest about what it seeded."""

import copy

import numpy as np
import pytest
from lxml import etree

from merl import boundaries
from merl.config import programme
from merl.synth import frame, generate, model


@pytest.fixture(scope="module")
def baseline():
    return generate.generate("baseline")


def test_frame_and_sample_are_committed_as_generated():
    rows = frame.build_frame()
    assert [r["facility_id"] for r in frame.draw_sample(rows)] == [r["facility_id"] for r in frame.read_sample()]
    assert len({r["facility_name"] for r in rows}) == len(rows)


def test_design_weights_add_up_to_the_frame():
    weights = sum(r["design_weight"] for r in frame.read_sample())
    assert weights == pytest.approx(len(frame.build_frame()), abs=0.01)


def test_every_frame_facility_is_inside_its_district():
    assert all(boundaries.metres_outside(r["district_code"], r["lon"], r["lat"]) == 0 for r in frame.build_frame())


def test_injected_effect_equals_the_target():
    assert model.build().achieved_att == pytest.approx(programme()["effect"]["target_att_points"], abs=1e-6)


def test_drawn_items_match_their_probabilities_at_baseline():
    m = model.build()
    assert model.draw_items(m, 0).mean() == pytest.approx(m.probabilities(0).mean(), abs=0.01)


def test_same_seed_gives_the_same_round(baseline):
    again = generate.generate("baseline")
    assert [e.get("xml") for e in again[0]] == [e.get("xml") for e in baseline[0]]
    assert again[1]["submissions"] == baseline[1]["submissions"]


def test_every_problem_is_seeded_and_ids_are_unique(baseline):
    events, truth = baseline
    kinds = {p for s in truth["submissions"] for p in s["problems"]}
    assert kinds == {"duplicate", "speeder", "out_of_range", "gps_displaced", "logic_break", "late_edit"}
    ids = [e["instance_id"] for e in events if e["kind"] in ("submit", "edit")]
    assert len(ids) == len(set(ids))


def test_xml_has_the_published_structure(baseline):
    events, _ = baseline
    root = etree.fromstring(events[0]["xml"])
    assert root.get("id") == "facility_readiness"
    template = copy.deepcopy(generate._template(root.get("version")))
    paths = lambda r: {"/".join(etree.QName(n).localname for n in [*reversed(list(e.iterancestors())), e]) for e in r.iter()}  # noqa: E731
    assert paths(root) == paths(template)


def test_refusals_carry_no_answers(baseline):
    events, truth = baseline
    refused = [e["xml"] for e in events if e["kind"] == "submit" and "<consent>no</consent>" in e["xml"]]
    assert len(refused) >= len(truth["refused_facilities"]) > 0
    for xml in refused:
        root = etree.fromstring(xml)
        for name in ("respondent_name", "medicines", "staff_total", "readiness_index_device"):
            assert not root.xpath(f"//*[local-name()='{name}']/text()")


def test_retraining_lowers_the_error_rate():
    before = generate.error_multipliers(set())
    after = generate.error_multipliers({"EN-C1"})
    assert after["EN-C1"] == pytest.approx(before["EN-C1"] * programme()["problems"]["retraining_multiplier"])
    assert {k: v for k, v in after.items() if k != "EN-C1"} == {k: v for k, v in before.items() if k != "EN-C1"}


def test_endline_waits_for_the_pre_analysis_plan(monkeypatch, tmp_path):
    monkeypatch.setattr(generate, "PRE_ANALYSIS_PLAN", tmp_path / "missing.md")
    with pytest.raises(SystemExit, match="pre-analysis-plan"):
        generate.write("endline")


def test_persistence_makes_a_panel():
    m = model.build()
    index = [m.expected_index(model.draw_items(m, r).astype(float)) for r in (0,)]
    assert np.std(index[0]) > 5
