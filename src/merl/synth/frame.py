"""The fictional sampling frame, and a stratified sample with design weights.

Strata are district by facility type. The same facilities are followed at endline.
"""

from __future__ import annotations

import csv

import numpy as np
from shapely.geometry import Point

from merl import boundaries
from merl.config import REFERENCE, programme

FRAME = REFERENCE / "sampling_frame.csv"
SAMPLE = REFERENCE / "facility_sample.csv"

# Invented names. "Blue Heron HC II" is not a real facility.
FIRST = "Amber Blue Bright Cedar Clear Copper Coral Dawn Ember Fern Golden Green Grey Hazel Indigo Ivory Jade Lilac Maple Misty Olive Opal Pearl Quiet Red River Sage Silver Stone Sunny Swift Violet White Willow".split()
SECOND = "Acacia Anthill Bend Bridge Brook Crane Crossing Drum Falcon Field Garden Gate Grove Harbour Heron Hill Hollow Ibis Kingfisher Lantern Meadow Mill Orchard Papyrus Path Ridge Rock Spring Stork Summit Valley Well Weaver".split()


def _point_in(geom, rng) -> tuple[float, float]:
    minx, miny, maxx, maxy = geom.bounds
    while True:
        lon, lat = rng.uniform(minx, maxx), rng.uniform(miny, maxy)
        if geom.contains(Point(lon, lat)):
            return lon, lat


def build_frame() -> list[dict]:
    p = programme()
    rng = np.random.default_rng([p["seed"], 1])
    pairs = [f"{a} {b}" for a in FIRST for b in SECOND]
    names = iter(rng.permutation(pairs))
    suffix = {"hc2": "HC II", "hc3": "HC III", "hc4": "HC IV"}
    rows = []
    for d in p["districts"]:
        geom = boundaries.district_shapes()[d["code"]]
        serial = 0
        for ftype, spec in p["facility_types"].items():
            for _ in range(int(rng.integers(spec["frame"][0], spec["frame"][1] + 1))):
                serial += 1
                lon, lat = _point_in(geom, rng)
                rows.append(
                    {
                        "facility_id": f"{d['code']}{serial:03d}",
                        "facility_name": f"{next(names)} {suffix[ftype]}",
                        "facility_type": ftype,
                        "district_code": d["code"],
                        "region": d["region"],
                        "arm": d["arm"],
                        "lon": round(lon, 5),
                        "lat": round(lat, 5),
                    }
                )
    return rows


def draw_sample(frame: list[dict]) -> list[dict]:
    p = programme()
    rng = np.random.default_rng([p["seed"], 2])
    out = []
    for d in p["districts"]:
        for ftype, spec in p["facility_types"].items():
            stratum = [r for r in frame if r["district_code"] == d["code"] and r["facility_type"] == ftype]
            n = min(spec["sample"], len(stratum))
            for i in sorted(rng.choice(len(stratum), n, replace=False)):
                out.append(
                    stratum[i]
                    | {
                        "stratum": f"{d['code']}_{ftype}",
                        "stratum_frame_n": len(stratum),
                        "stratum_sample_n": n,
                        "design_weight": round(len(stratum) / n, 6),
                    }
                )
    return out


def write_csv(path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_sample() -> list[dict]:
    with SAMPLE.open() as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r["lon"], r["lat"] = float(r["lon"]), float(r["lat"])
        r["design_weight"] = float(r["design_weight"])
        r["stratum_frame_n"], r["stratum_sample_n"] = int(r["stratum_frame_n"]), int(r["stratum_sample_n"])
    return rows


def main() -> tuple[int, int]:
    frame = build_frame()
    sample = draw_sample(frame)
    write_csv(FRAME, frame)
    write_csv(SAMPLE, sample)
    return len(frame), len(sample)
