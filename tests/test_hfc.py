"""Each check on small hand-made records, one that should be flagged and one that should not."""

import pandas as pd
import pytest

from merl.quality import hfc, score, writeback

START = pd.Timestamp("2026-02-03 09:00", tz="Africa/Kampala")


def record(n: int, **changes) -> dict:
    base = {
        "source": "test", "instance_id": f"uuid:{n}", "submitted_at": START, "started_at": START + pd.Timedelta(hours=n),
        "minutes_long": 45, "survey_round": "baseline", "enumerator_id": "EN-C1", "facility_id": f"C1{n:03d}",
        "facility_type": "hc2", "district_code": "C1", "lon": 32.58012, "lat": 0.93204, "consent": "yes",
        "catchment_population": 5000, "outpatient_visits_last_month": 400, "respondent_phone_token": "p_x",
        "staff_total": 5, "staff_present": 4, "supervision_visits_last_quarter": 1,
        "equipment_available": "light thermometer", "equipment_functional": "thermometer",
        "kit_received": None, "kit_condition": None,
    }
    row = base | changes
    row["ended_at"] = row["started_at"] + pd.Timedelta(minutes=row.pop("minutes_long"))
    return row


NO_DIFFS = pd.DataFrame(columns=["source", "instance_id", "version_id", "path", "old_value", "new_value"])


def flagged(rows: list[dict], check: str, diffs: pd.DataFrame = NO_DIFFS) -> set[str]:
    flags = hfc.run_checks(pd.DataFrame(rows), diffs)
    return set(flags.loc[flags["check_name"] == check, "instance_id"])


CROWD = [record(n) for n in range(10, 20)]


def test_clean_records_raise_no_flags():
    assert hfc.run_checks(pd.DataFrame(CROWD), NO_DIFFS).empty


def test_duplicate_flags_the_later_visit_only():
    rows = [record(1, facility_id="C1001"), record(2, facility_id="C1001"), *CROWD]
    assert flagged(rows, "duplicate") == {"uuid:2"}


def test_same_facility_in_another_round_is_not_a_duplicate():
    rows = [record(1, facility_id="C1001"), record(2, facility_id="C1001", survey_round="endline"), *CROWD]
    assert flagged(rows, "duplicate") == set()


@pytest.mark.parametrize(("minutes", "consent", "expected"), [(9, "yes", {"uuid:1"}), (30, "yes", set()), (4, "no", set())])
def test_speeder(minutes, consent, expected):
    assert flagged([record(1, minutes_long=minutes, consent=consent), *CROWD], "speeder") == expected


@pytest.mark.parametrize(
    ("change", "expected"),
    [({"catchment_population": 500000}, {"uuid:1"}), ({"catchment_population": 499}, {"uuid:1"}),
     ({"outpatient_visits_last_month": 4000}, {"uuid:1"}), ({"outpatient_visits_last_month": 900}, set()),
     ({"catchment_population": None}, set())],
)
def test_out_of_range(change, expected):
    assert flagged([record(1, **change), *CROWD], "out_of_range") == expected


@pytest.mark.parametrize(("lon", "expected"), [(34.5, {"uuid:1"}), (32.58, set()), (None, set())])
def test_gps_outside(lon, expected):
    assert flagged([record(1, lon=lon), *CROWD], "gps_outside") == expected


@pytest.mark.parametrize(
    ("change", "expected"),
    [({"equipment_functional": "thermometer adult_scale"}, {"uuid:1"}), ({"staff_present": 6}, {"uuid:1"}),
     ({"kit_received": "yes"}, {"uuid:1"}), ({"kit_received": "yes", "survey_round": "endline"}, set()),
     ({"equipment_functional": "none"}, set())],
)
def test_logic_break(change, expected):
    assert flagged([record(1, **change), *CROWD], "logic_break") == expected


@pytest.mark.parametrize(("path", "expected"), [("medicines_group/medicines", {"uuid:10"}), ("remarks", set())])
def test_late_edit_looks_only_at_scored_answers(path, expected):
    diffs = pd.DataFrame([{"source": "test", "instance_id": "uuid:10", "version_id": "v", "path": path, "old_value": "a", "new_value": "b"}])
    assert flagged(CROWD, "late_edit", diffs) == expected


def test_enumerator_checks():
    busy = [record(n, enumerator_id="EN-C2", started_at=START + pd.Timedelta(minutes=50 * n)) for n in range(6)]
    blank = [record(n, enumerator_id="EN-C3", catchment_population=None, respondent_phone_token=None) for n in range(30, 34)]
    calm = [record(24 * n, enumerator_id="EN-C1") for n in range(1, 6)]
    out = hfc.enumerator_checks(pd.DataFrame(busy + blank + calm))
    assert {("EN-C2", "productivity"), ("EN-C3", "missingness")} <= set(zip(out["enumerator_id"], out["check_name"], strict=True))
    assert "EN-C1" not in set(out["enumerator_id"])


def test_precision_and_recall():
    truth = {"submissions": [
        {"instance_id": "a", "problems": ["speeder"]}, {"instance_id": "b", "problems": ["speeder"]}, {"instance_id": "c", "problems": []}]}
    flags = pd.DataFrame({"instance_id": ["a", "c"], "check_name": ["speeder", "speeder"]})
    row = score.score(flags, truth, "baseline").set_index("check_name").loc["speeder"]
    assert (row["precision"], row["recall"]) == (0.5, 0.5)


def test_comment_names_every_check():
    text = writeback.comment([("duplicate", "C1001 was already surveyed"), ("speeder", "Interview took 9 minutes")])
    assert text.startswith("HFC: 2 checks failed.")
    assert "(duplicate)" in text and "(speeder)" in text
