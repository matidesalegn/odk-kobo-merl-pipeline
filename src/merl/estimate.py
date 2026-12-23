"""Weighted estimates for a stratified sample, with linearised standard errors.

dbt computes the same numbers in SQL. A test compares the two.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

from merl import normalise


@dataclass
class Estimate:
    value: float
    se: float
    n: int
    df: int

    @property
    def margin(self) -> float:
        return float(stats.t.ppf(0.975, self.df) * self.se) if self.df > 0 else float("nan")


def stratified_mean(y, weight, stratum, frame_n) -> Estimate:
    """Ratio mean with a finite population correction. Strata with one unit add no variance."""
    d = pd.DataFrame({"y": np.asarray(y, float), "w": np.asarray(weight, float), "h": np.asarray(stratum), "N": np.asarray(frame_n, float)})
    total = d["w"].sum()
    mean = float((d["w"] * d["y"]).sum() / total)
    d["z"] = d["w"] * (d["y"] - mean) / total
    g = d.groupby("h")
    n, spread = g.size(), g["z"].var(ddof=1).fillna(0) * g.size()
    fpc = (1 - n / g["N"].first()).clip(lower=0)
    return Estimate(mean, float(np.sqrt((fpc * spread).sum())), len(d), int(len(d) - len(n)))


def analysis_table(con) -> pd.DataFrame:
    """One row per facility and round: the first live, consented visit, with scores and weights.

    The weight is the design weight, raised in each stratum for the facilities that did not respond.
    """
    df = con.execute(
        """
        select s.* exclude (region, district_code, facility_type), f.region, f.district_code, f.facility_type, f.arm, f.stratum, f.stratum_frame_n, f.stratum_sample_n, f.design_weight, f.facility_name
        from silver.submissions s join reference.facility_sample f using (facility_id)
        where s.deleted_at is null and s.consent = 'yes' and s.source = 'odk_central'
        qualify row_number() over (partition by facility_id, survey_round order by started_at, submitted_at, instance_id) = 1
        """
    ).df()
    scores = pd.DataFrame([normalise.domain_scores(r) for r in df.to_dict("records")], index=df.index)
    df[[f"score_{c}" for c in scores]] = scores
    df["readiness_index"] = scores.mean(axis=1)
    responded = df.groupby(["survey_round", "stratum"])["facility_id"].transform("size")
    df["weight"] = df["stratum_frame_n"] / responded
    return df
