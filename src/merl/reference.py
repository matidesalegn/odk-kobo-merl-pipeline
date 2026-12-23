"""Load the files that do not come from the survey server: sample, programme records, sync logs."""

from __future__ import annotations

import csv
import json

import numpy as np
import pandas as pd
import yaml
from scipy import stats

from merl import store
from merl.config import ROOT, items, programme
from merl.synth.frame import FRAME, SAMPLE
from merl.synth.generate import SYNTHETIC, programme_log
from merl.synth.model import build

HISTORY = ROOT / "data" / "reference" / "routine_assessments.csv"
LOG = ROOT / "data" / "reference" / "programme_log.csv"


def write_history(trend_gap_per_year: float = 0.0) -> pd.DataFrame:
    """Synthetic routine assessments for 2023 to 2025, before the programme and before the survey.

    Both groups follow the same trend, so the parallel-trends check should pass. The tests call this
    with a gap to make sure the check can also fail.
    """
    p = programme()
    rng = np.random.default_rng([p["seed"], 7])
    model = build()
    level = model.expected_index(model.probabilities(0))
    with SAMPLE.open() as fh:
        sampled = {r["facility_id"] for r in csv.DictReader(fh)}
    years = p["history"]["years"]
    codes = sorted({f["district_code"] for f in model.facilities})
    wobble = {(c, y): rng.normal(0, 0.8) for c in codes for y in years}
    rows = []
    for k, f in enumerate(model.facilities):
        noise = rng.normal(0, p["history"]["noise_sd"], len(years))
        if f["facility_id"] not in sampled:
            continue
        for j, year in enumerate(years):
            gap = trend_gap_per_year * (year - 2026) * (f["arm"] == "intervention")
            value = level[k] - 1.1 * (2026 - year) + wobble[(f["district_code"], year)] + noise[j] + gap
            rows.append({"facility_id": f["facility_id"], "assessment_year": year, "readiness_index": round(float(np.clip(value, 0, 100)), 2)})
    return pd.DataFrame(rows)


def write_files() -> None:
    write_history().to_csv(HISTORY, index=False, lineterminator="\n")
    pd.DataFrame(programme_log()).to_csv(LOG, index=False, lineterminator="\n")


def item_rows() -> pd.DataFrame:
    return pd.DataFrame(
        [{"domain": d, "domain_label": spec["label"], "item": i, "item_label": v["label"], "is_tracer": bool(v.get("tracer"))}
         for d, spec in items().items() for i, v in spec["items"].items()]
    )


def indicators() -> list[dict]:
    return yaml.safe_load((ROOT / "config" / "indicators.yaml").read_text())["indicators"]


def indicator_rows() -> pd.DataFrame:
    return pd.DataFrame(
        [{"indicator_code": i["code"], "indicator_name": i["name"], "level": i["level"], "unit": i["unit"], "kind": i["kind"],
          "scope": i["scope"], "baseline_round": i["baseline_round"], "definition": i["definition"], "sort_order": n,
          "target_baseline": i["targets"].get("baseline"), "target_endline": i["targets"].get("endline")}
         for n, i in enumerate(indicators(), 1)]
    )


def load() -> dict[str, int]:
    p = programme()
    rounds = pd.DataFrame(
        [{"survey_round": k, "round_label": v["label"], "round_order": n, "starts_on": v["start"], "planned_end": v["planned_end"]}
         for n, (k, v) in enumerate(p["rounds"].items())]
    )
    tables = {
        "sampling_frame": pd.read_csv(FRAME), "facility_sample": pd.read_csv(SAMPLE),
        "districts": pd.DataFrame(p["districts"]).rename(columns={"code": "district_code", "name": "district_name"}),
        "facility_types": pd.DataFrame([{"facility_type": k, "facility_type_label": v["label"], "sort_order": n}
                                        for n, (k, v) in enumerate(p["facility_types"].items(), 1)]),
        "rounds": rounds, "readiness_items": item_rows(),
        "programme_log": pd.read_csv(LOG, parse_dates=["activity_date"]), "routine_assessments": pd.read_csv(HISTORY),
        "indicators": indicator_rows(),
        "t_critical": pd.DataFrame({"degrees_of_freedom": range(1, 1001), "t_975": stats.t.ppf(0.975, np.arange(1, 1001))}),
    }
    logs = [json.loads(f.read_text()) for f in sorted(SYNTHETIC.glob("*/field_log.json"))]
    sync = pd.DataFrame([r for log in logs for r in log], columns=["instance_id", "synced_at"])
    sync["synced_at"] = pd.to_datetime(sync["synced_at"], utc=True, format="ISO8601")
    tables["field_log"] = sync
    with store.connect() as con:
        for name, df in tables.items():
            con.register("incoming_df", df)
            con.execute(f"create or replace table reference.{name} as select * from incoming_df")
            con.unregister("incoming_df")
    return {k: len(v) for k, v in tables.items()}
