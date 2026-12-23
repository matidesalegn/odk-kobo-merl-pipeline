"""The estimators on made-up data with known answers. These tests never touch the survey rounds."""

import numpy as np
import pandas as pd
import pytest
import statsmodels.formula.api as smf

from merl import evaluation, reference


def toy_panel(effect: float, seed: int = 0, districts: int = 16, per: int = 20, district_sd: float = 1.5) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for d in range(districts):
        shock = rng.normal(0, district_sd)
        for i in range(per):
            arm = "intervention" if d % 2 else "comparison"
            rows.append({"facility_id": f"{d}-{i}", "district_code": f"D{d:02d}", "region": f"R{(d // 2) % 4}", "arm": arm, "weight": rng.uniform(1, 4),
                         "change": 2 + effect * (arm == "intervention") + shock + rng.normal(0, 9)})
    return pd.DataFrame(rows)


def test_point_estimate_matches_statsmodels():
    p = toy_panel(5).assign(treated=lambda d: (d["arm"] == "intervention").astype(int))
    fit = smf.wls("change ~ treated + C(region)", p, weights=p["weight"]).fit()
    assert evaluation.did(p)["estimate"] == pytest.approx(fit.params["treated"], abs=1e-9)


def test_cr2_equals_the_hand_formula_for_two_groups_of_equal_clusters():
    # With balanced clusters and only a group dummy, CR2 is the two-sample variance of the cluster means.
    p = toy_panel(3, per=10).assign(weight=1.0)
    means = p.groupby(["arm", "district_code"])["change"].mean()
    expected = np.sqrt(means["intervention"].var(ddof=1) / 8 + means["comparison"].var(ddof=1) / 8)
    assert evaluation.did(p, regions=False)["se"] == pytest.approx(expected, rel=1e-9)


def test_interval_covers_the_effect_about_95_times_in_100():
    covered = 0
    for seed in range(400):
        r = evaluation.did(toy_panel(6, seed=seed, per=12))
        covered += r["ci_low"] <= 6 <= r["ci_high"]
    assert 0.92 <= covered / 400 <= 0.98


def test_wild_bootstrap_separates_an_effect_from_none():
    assert evaluation.wild_bootstrap_p(toy_panel(8, seed=1), draws=999) < 0.02
    assert evaluation.wild_bootstrap_p(toy_panel(0, seed=2), draws=999) > 0.05


def test_holm():
    assert evaluation.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def _history(gap: float) -> pd.DataFrame:
    sample = pd.read_csv(reference.SAMPLE)[["facility_id", "arm", "district_code", "design_weight"]]
    return reference.write_history(gap).merge(sample, on="facility_id")


def test_pre_trend_check_passes_when_trends_are_parallel():
    _, summary = evaluation.pre_trends(_history(0.0))
    assert summary["passes"]


def test_pre_trend_check_fails_when_trends_differ():
    _, summary = evaluation.pre_trends(_history(2.5))
    assert not summary["passes"]
    assert summary["slope"] == pytest.approx(2.5, abs=0.8)


def test_variance_shares_add_up_to_one():
    rng = np.random.default_rng(3)
    scores = rng.normal(size=(200, 5)) * [1, 2, 3, 4, 5]
    shares = evaluation.variance_shares(scores, rng.uniform(1, 3, 200))
    assert shares.sum() == pytest.approx(1)
    assert shares.argmax() == 4
