"""Turn the reviewable CSV sheets into XLSForms, one file per form version.

Version 2 renames one question. The rename lives in forms/src/versions.yaml, next to the map that
keeps old and new submissions in one history.
"""

from __future__ import annotations

import csv
from datetime import datetime

import yaml
from openpyxl import Workbook

from merl.config import ROOT, items, programme
from merl.exports import save_stable
from merl.synth.frame import read_sample

SRC = ROOT / "forms" / "src"
OUT = ROOT / "forms"


def versions() -> list[dict]:
    return yaml.safe_load((SRC / "versions.yaml").read_text())["versions"]


def enumerators() -> list[dict]:
    p = programme()
    out = []
    for region in p["regions"]:
        for i in range(1, p["field"]["enumerators_per_region"] + 1):
            out.append({"id": f"EN-{region[0]}{i}", "region": region})
    return out


def _read(name: str) -> list[dict]:
    with (SRC / name).open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def choices() -> list[dict]:
    rows = _read("choices_static.csv")
    for e in enumerators():
        rows.append({"list_name": "enumerator", "name": e["id"], "label": e["id"]})
    for r in programme()["regions"]:
        rows.append({"list_name": "region", "name": r.lower(), "label": r})
    for d in programme()["districts"]:
        rows.append({"list_name": "district", "name": d["code"], "label": d["name"], "region": d["region"].lower()})
    for f in read_sample():
        rows.append(
            {
                "list_name": "facility",
                "name": f["facility_id"],
                "label": f"{f['facility_name']} ({f['facility_id']})",
                "district": f["district_code"],
                "facility_type": f["facility_type"],
            }
        )
    for domain, spec in items().items():
        for name, item in spec["items"].items():
            rows.append({"list_name": domain, "name": name, "label": item["label"]})
        rows.append({"list_name": domain, "name": "none", "label": "None of these"})
    return rows


def workbook_for(version: dict):
    survey, settings = _read("survey.csv"), _read("settings.csv")
    renames = version.get("renames", {})
    for row in survey:
        row["name"] = renames.get(row["name"], row["name"])
        for key, value in row.items():
            for old, new in renames.items():
                if key != "name" and value:
                    row[key] = value.replace("${" + old + "}", "${" + new + "}")
    settings[0]["version"] = version["version"]
    wb = Workbook()
    # A fixed date keeps the file the same from run to run.
    wb.properties.created = wb.properties.modified = datetime(2026, 1, 15)
    for title, rows, cols in (
        ("survey", survey, list(survey[0])),
        ("choices", choices(), ["list_name", "name", "label", "region", "district", "facility_type"]),
        ("settings", settings, list(settings[0])),
    ):
        ws = wb.active if title == "survey" else wb.create_sheet()
        ws.title = title
        ws.append(cols)
        for row in rows:
            ws.append([row.get(c) or None for c in cols])
    return wb


def main() -> list[str]:
    paths = []
    for version in versions():
        path = OUT / version["file"]
        save_stable(workbook_for(version), path)
        paths.append(str(path.relative_to(ROOT)))
    return paths
