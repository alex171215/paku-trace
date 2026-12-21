"""RFC 7946 GeoJSON validation, WGS84 6-decimal precision, geodesic area, and GeoID hashing."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from fastapi import HTTPException
from shapely.geometry import shape
from shapely.validation import explain_validity

LEGAL_DISCLAIMER = (
    "Technical decision-support and pre-validation aid. Alerts open human review; "
    "Paku Trace does NOT issue official export certificates, government permits, "
    "or EU TRACES NT Due Diligence Statements."
)

GNSS_POLYGON_MARGIN_HA = 3.5
EUDR_LEGAL_POLYGON_HA = 4.0
WGS84_EARTH_RADIUS_M = 6378137.0


@dataclass
class ValidatedGeometry:
    geom_type: str
    geojson: Dict[str, Any]
    geoid: str
    computed_area_ha: float
    declared_area_ha: float
    requires_polygon: bool


def build_geoid(geojson_geom: Dict[str, Any]) -> str:
    """Canonical SHA-256 prefix (24 hex chars) of rounded 6-decimal WGS84 geometry."""
    rounded = _round_geom(geojson_geom, decimals=6)
    canonical = json.dumps(rounded, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def _round_coords(coords: Any, decimals: int = 6) -> Any:
    if isinstance(coords[0], (int, float)):
        return [round(float(coords[0]), decimals), round(float(coords[1]), decimals)]
    return [_round_coords(c, decimals) for c in coords]


def _round_geom(geom: Dict[str, Any], decimals: int = 6) -> Dict[str, Any]:
    return {"type": geom["type"], "coordinates": _round_coords(geom["coordinates"], decimals)}


def _decimal_places(val: Any) -> int:
    if isinstance(val, str):
        if "." not in val:
            return 0
        return len(val.split(".")[1])
    s = f"{float(val):.10f}".rstrip("0")
    if "." not in s:
        return 0
    return len(s.split(".")[1])


def check_wgs84_precision(coords: Any, min_decimals: int = 6) -> bool:
    """Verifies [Lon, Lat] WGS84 range and >= 6 decimal places on every coordinate."""
    if not isinstance(coords, (list, tuple)) or len(coords) == 0:
        return False
    if isinstance(coords[0], (int, float, str)):
        if len(coords) < 2:
            return False
        lon, lat = float(coords[0]), float(coords[1])
        if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
            return False
        return _decimal_places(coords[0]) >= min_decimals and _decimal_places(coords[1]) >= min_decimals
    return all(check_wgs84_precision(c, min_decimals) for c in coords)


def geodesic_polygon_area_ha(ring: List[List[float]]) -> float:
    """Computes spherical/WGS84 geodesic ring area in hectares (Chamberlain & Duquette)."""
    if len(ring) < 4:
        return 0.0
    area_sq_m = 0.0
    n = len(ring)
    for i in range(n - 1):
        lon1, lat1 = math.radians(ring[i][0]), math.radians(ring[i][1])
        lon2, lat2 = math.radians(ring[i + 1][0]), math.radians(ring[i + 1][1])
        area_sq_m += (lon2 - lon1) * (2.0 + math.sin(lat1) + math.sin(lat2))
    area_sq_m = abs(area_sq_m) * (WGS84_EARTH_RADIUS_M ** 2) / 2.0
    return round(area_sq_m / 10000.0, 4)


def validate_geometry_payload(
    geom_dict: Dict[str, Any],
    declared_area_ha: float | None = None,
) -> ValidatedGeometry:
    """Validates RFC 7946 Point/Polygon rules, 6-decimal precision, topology, and >3.5 ha margin."""
    if not isinstance(geom_dict, dict) or "type" not in geom_dict or "coordinates" not in geom_dict:
        raise HTTPException(status_code=422, detail="Invalid GeoJSON geometry object.")

    gtype = geom_dict["type"]
    coords = geom_dict["coordinates"]
    if gtype not in ("Point", "Polygon"):
        raise HTTPException(status_code=422, detail=f"Unsupported geometry type '{gtype}'. Use Point or Polygon.")

    if not check_wgs84_precision(coords, min_decimals=6):
        raise HTTPException(
            status_code=422,
            detail="WGS84 [Lon, Lat] coordinates require at least 6 decimal places (RFC 7946 / EUDR).",
        )

    if gtype == "Polygon":
        if not isinstance(coords, list) or len(coords) == 0:
            raise HTTPException(status_code=422, detail="Polygon coordinates cannot be empty.")
        if len(coords) > 1:
            raise HTTPException(status_code=422, detail="Polygons with interior holes are not permitted.")
        ring = coords[0]
        if len(ring) < 4:
            raise HTTPException(status_code=422, detail="Closed polygon ring requires at least 4 coordinates.")
        if ring[0][:2] != ring[-1][:2]:
            raise HTTPException(status_code=422, detail="Polygon ring must be closed (first coordinate == last coordinate).")

        geom = shape(geom_dict)
        if not geom.is_valid or not geom.is_simple or geom.area <= 0:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid or self-intersecting polygon topology: {explain_validity(geom)}",
            )

        computed_ha = geodesic_polygon_area_ha(ring)
        if computed_ha <= 0:
            raise HTTPException(status_code=422, detail="Collinear polygon has zero area.")
        return ValidatedGeometry(
            geom_type="Polygon",
            geojson=geom_dict,
            geoid=build_geoid(geom_dict),
            computed_area_ha=computed_ha,
            declared_area_ha=computed_ha,
            requires_polygon=computed_ha > GNSS_POLYGON_MARGIN_HA,
        )

    # Point geometry: ST_Area is 0.0; enforce declared_area_ha <= 3.5 ha safety margin
    geom = shape(geom_dict)
    if not geom.is_valid:
        raise HTTPException(status_code=422, detail=f"Invalid Point topology: {explain_validity(geom)}")

    area_val = float(declared_area_ha if declared_area_ha is not None else 1.0)
    if area_val <= 0:
        raise HTTPException(status_code=422, detail="declared_area_ha for a Point plot must be > 0.")
    if area_val > GNSS_POLYGON_MARGIN_HA:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Point geometry rejected for declared area {area_val:.2f} ha (> {GNSS_POLYGON_MARGIN_HA} ha GNSS margin). "
                f"EUDR Art. 2(28) mandates closed Polygons above {EUDR_LEGAL_POLYGON_HA} ha; capture a closed Polygon."
            ),
        )

    return ValidatedGeometry(
        geom_type="Point",
        geojson=geom_dict,
        geoid=build_geoid(geom_dict),
        computed_area_ha=0.0,
        declared_area_ha=round(area_val, 4),
        requires_polygon=False,
    )
