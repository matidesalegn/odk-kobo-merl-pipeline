"""The model behind the synthetic answers, with a known programme effect.

Each item in each facility and round is present with a known probability. The programme raises that
probability in intervention districts after the baseline. The size of the raise is solved so that the
average effect on the readiness index, over all supported facilities in the frame, equals the target
in config/programme.yaml. That target is the truth the evaluation is checked against.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass

import numpy as np
from scipy.optimize import brentq
from scipy.special import expit, logit, ndtr

from merl.config import items, programme
from merl.synth.frame import FRAME

DOMAINS = ["amenities", "equipment", "precautions", "diagnostics", "medicines"]
FACILITY_SD = 0.55      # facility effect on the logit scale
DISTRICT_SD = 0.25      # fixed district effect
PERSISTENCE = 0.6       # how much of an item's luck carries over between rounds


@dataclass
class Model:
    facilities: list[dict]
    item_names: list[tuple[str, str]]
    base: np.ndarray        # facility by item, logit scale
    shock: np.ndarray       # facility by round
    lift: np.ndarray        # item, logit scale, already solved to hit the target effect
    treated: np.ndarray
    sticky: np.ndarray      # facility by item, the part of the luck that persists
    achieved_att: float

    def probabilities(self, round_index: int, treated: np.ndarray | None = None) -> np.ndarray:
        treated = self.treated if treated is None else treated
        eta = self.base + self.shock[:, [round_index]]
        if round_index == 1:
            eta = eta + np.outer(treated, self.lift)
        return expit(eta)

    def expected_index(self, probabilities: np.ndarray) -> np.ndarray:
        return expected_index(probabilities, self.item_names)


def expected_index(p: np.ndarray, item_names: list[tuple[str, str]]) -> np.ndarray:
    domains = np.array([d for d, _ in item_names])
    return 100 * np.mean([p[:, domains == d].mean(axis=1) for d in DOMAINS], axis=0)


def build() -> Model:
    p = programme()
    rng = np.random.default_rng([p["seed"], 3])
    with FRAME.open() as fh:
        facilities = list(csv.DictReader(fh))
    names = [(d, i) for d in DOMAINS for i in items()[d]["items"]]
    key = {"hc2": "p2", "hc3": "p3", "hc4": "p4"}
    item_logit = np.array(
        [[logit(items()[d]["items"][i][key[f["facility_type"]]]) for d, i in names] for f in facilities]
    )
    codes = [d["code"] for d in p["districts"]]
    d_index = np.array([codes.index(f["district_code"]) for f in facilities])
    district = rng.normal(0, DISTRICT_SD, len(codes))
    facility = rng.normal(0, FACILITY_SD, len(facilities))
    shocks = rng.normal(0, p["effect"]["district_shock_sd"], (len(codes), 2))
    shocks[:, 1] += p["effect"]["secular_trend_logit"]
    base = item_logit + (district[d_index] + facility)[:, None]
    shock = shocks[d_index]
    treated = np.array([f["arm"] == "intervention" for f in facilities], dtype=float)
    weights = np.array([p["effect"]["domain_weights"][d] for d, _ in names])

    def att(scale: float) -> float:
        eta = base + shock[:, [1]]
        diff = expected_index(expit(eta + scale * weights), names) - expected_index(expit(eta), names)
        return float(diff[treated == 1].mean())

    target = p["effect"]["target_att_points"]
    scale = brentq(lambda s: att(s) - target, 0.0, 5.0, xtol=1e-10)
    sticky = rng.normal(size=base.shape)
    return Model(facilities, names, base, shock, scale * weights, treated, sticky, att(scale))


def draw_items(model: Model, round_index: int) -> np.ndarray:
    """Present or absent, facility by item. Luck partly persists, so a panel gains precision."""
    rng = np.random.default_rng([programme()["seed"], 4, round_index])
    fresh = rng.normal(size=model.base.shape)
    z = np.sqrt(PERSISTENCE) * model.sticky + np.sqrt(1 - PERSISTENCE) * fresh
    return ndtr(z) < model.probabilities(round_index)
