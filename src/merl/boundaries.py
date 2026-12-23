"""District polygons and the GPS test. Natural Earth 1:10m, public domain."""

from __future__ import annotations

import json
import math
from functools import cache

from pyproj import Transformer
from shapely import transform
from shapely.geometry import Point, shape
from shapely.geometry.base import BaseGeometry

from merl.config import REFERENCE, programme

# The 1:10m outline is generalised, so a point this close to the edge is not called outside.
BOUNDARY_TOLERANCE_M = 1500


@cache
def _to_utm() -> Transformer:
    return Transformer.from_crs(4326, programme()["programme"]["utm_epsg"], always_xy=True)


@cache
def _to_lonlat() -> Transformer:
    return Transformer.from_crs(programme()["programme"]["utm_epsg"], 4326, always_xy=True)


@cache
def all_shapes() -> list[tuple[str, BaseGeometry]]:
    data = json.loads((REFERENCE / "uganda_districts.geojson").read_text())
    return [(f["properties"]["name"], shape(f["geometry"])) for f in data["features"]]


@cache
def district_shapes() -> dict[str, BaseGeometry]:
    """Programme district code to polygon, in longitude and latitude."""
    by_name = dict(all_shapes())
    return {d["code"]: by_name[d["name"]] for d in programme()["districts"]}


@cache
def district_shapes_utm() -> dict[str, BaseGeometry]:
    return {code: transform(geom, _to_utm().transform, interleaved=False) for code, geom in district_shapes().items()}


def to_utm(lon: float, lat: float) -> tuple[float, float]:
    return _to_utm().transform(lon, lat)


def to_lonlat(x: float, y: float) -> tuple[float, float]:
    return _to_lonlat().transform(x, y)


def metres_outside(district: str, lon: float | None, lat: float | None) -> float | None:
    """Distance from the point to the district polygon. 0 when the point is inside."""
    if lon is None or lat is None or math.isnan(lon) or math.isnan(lat) or district not in district_shapes_utm():
        return None
    return district_shapes_utm()[district].distance(Point(*to_utm(lon, lat)))


def is_outside(district: str, lon: float | None, lat: float | None) -> bool:
    distance = metres_outside(district, lon, lat)
    return distance is not None and distance > BOUNDARY_TOLERANCE_M
