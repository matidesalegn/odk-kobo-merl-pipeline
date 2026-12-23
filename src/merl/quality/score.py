"""Precision and recall of the checks against the problems the generator seeded."""

from __future__ import annotations

import json

import pandas as pd

from merl import store
from merl.config import TRUTH
from merl.quality.hfc import rules

DDL = """create table if not exists quality.hfc_scores (
  survey_round varchar, check_name varchar, seeded integer, flagged integer, true_positive integer,
  false_positive integer, false_negative integer, "precision" double, recall double,
  primary key (survey_round, check_name));"""


def score(flags: pd.DataFrame, truth: dict, round_name: str) -> pd.DataFrame:
    known = {s["instance_id"]: set(s["problems"]) for s in truth["submissions"]}
    flags = flags[flags["instance_id"].isin(known)]
    rows, total = [], [0, 0, 0]
    for problem, check in rules()["truth_map"].items():
        seeded = {i for i, problems in known.items() if problem in problems}
        flagged = set(flags.loc[flags["check_name"] == check, "instance_id"])
        rows.append(_row(round_name, check, seeded, flagged))
        total = [a + b for a, b in zip(total, (len(seeded & flagged), len(flagged - seeded), len(seeded - flagged)), strict=True)]
    tp, fp, fn = total
    rows.append(
        {"survey_round": round_name, "check_name": "all_checks", "seeded": tp + fn, "flagged": tp + fp,
         "true_positive": tp, "false_positive": fp, "false_negative": fn,
         "precision": tp / (tp + fp) if tp + fp else None, "recall": tp / (tp + fn) if tp + fn else None}
    )
    return pd.DataFrame(rows)


def _row(round_name: str, check: str, seeded: set, flagged: set) -> dict:
    tp = len(seeded & flagged)
    return {
        "survey_round": round_name, "check_name": check, "seeded": len(seeded), "flagged": len(flagged),
        "true_positive": tp, "false_positive": len(flagged) - tp, "false_negative": len(seeded) - tp,
        "precision": tp / len(flagged) if flagged else None, "recall": tp / len(seeded) if seeded else None,
    }


def run() -> pd.DataFrame:
    frames = []
    with store.connect() as con:
        con.execute(DDL)
        flags = con.execute("select * from quality.hfc_flags where source = 'odk_central'").df()
        for path in sorted(TRUTH.glob("*.json")):
            frames.append(score(flags, json.loads(path.read_text()), path.stem))
        out = pd.concat(frames, ignore_index=True)
        records = out.astype(object).where(out.notna(), None).to_dict("records")
        store.upsert(con, "quality.hfc_scores", ["survey_round", "check_name"], records)
    return out
