"""Download the Natural Earth admin 1 file once and keep only Uganda's districts.

Source: Natural Earth 1:10m admin 1 states and provinces, v5.1.2, public domain.
The small result is committed, so nobody needs this step to run the project.
"""

import json
import sys
from pathlib import Path

import requests

URL = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/"
    "ne_10m_admin_1_states_provinces.geojson"
)
OUT = Path(__file__).parents[1] / "data/reference/uganda_districts.geojson"


def main(source: str | None = None) -> None:
    data = json.loads(Path(source).read_text()) if source else requests.get(URL, timeout=120).json()
    features = []
    for f in data["features"]:
        p = f["properties"]
        if p["adm0_a3"] != "UGA":
            continue
        features.append(
            {
                "type": "Feature",
                "properties": {"name": p["name"], "region": p["region"], "ne_id": p["ne_id"]},
                "geometry": f["geometry"],
            }
        )
    features.sort(key=lambda f: (f["properties"]["name"], f["properties"]["ne_id"]))
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")) + "\n")
    print(f"{len(features)} districts written to {OUT}")


if __name__ == "__main__":
    main(*sys.argv[1:])
