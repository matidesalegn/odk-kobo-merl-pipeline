import numpy as np
import pandas as pd
import pytest

from merl.estimate import stratified_mean
from merl.quality import dqa
from merl.quality.hfc import rules


def test_every_check_serves_one_of_the_five_standards():
    used = {c["standard"] for c in [*rules()["checks"].values(), *rules()["enumerator_checks"].values()]}
    assert used <= set(dqa.STANDARDS)
    assert {m[0] for m in dqa.METRICS.values()} == set(dqa.STANDARDS)


def test_weighted_mean_with_equal_weights_is_the_plain_mean():
    y = np.array([1.0, 2, 3, 4, 5, 6])
    e = stratified_mean(y, np.ones(6), np.zeros(6), np.full(6, 10**9))
    assert e.value == pytest.approx(3.5)
    assert e.se == pytest.approx(y.std(ddof=1) / np.sqrt(6), rel=1e-6)


def test_a_full_census_has_no_sampling_error():
    e = stratified_mean([10, 20, 30, 50], np.ones(4), ["a", "a", "b", "b"], [2, 2, 2, 2])
    assert e.se == 0


def test_standard_error_matches_repeated_sampling():
    rng = np.random.default_rng(1)
    population = {"a": rng.normal(50, 10, 60), "b": rng.normal(70, 5, 30)}
    sizes = {"a": 12, "b": 9}
    values, errors = [], []
    for _ in range(1500):
        rows = [(v, len(p) / sizes[h], h, len(p)) for h, p in population.items() for v in rng.choice(p, sizes[h], replace=False)]
        e = stratified_mean(*zip(*rows, strict=True))
        values.append(e.value)
        errors.append(e.se)
    assert np.mean(errors) == pytest.approx(np.std(values), rel=0.08)
    truth = np.concatenate(list(population.values())).mean()
    assert np.mean(values) == pytest.approx(truth, abs=0.2)


def test_share_without_counts_records_not_flags():
    df = pd.DataFrame({"instance_id": list("abcd")})
    flags = pd.DataFrame({"instance_id": ["a", "a", "b"], "check_name": ["speeder", "speeder", "duplicate"]})
    assert dqa.share_without(df, flags, "speeder") == 75
