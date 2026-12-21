"""Two-tier Ecuadorian COA/MAATE spatial screening & topology checks (PostGIS + Shapely parity)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, List

from shapely.geometry import shape

TIER1_LAYERS = {"SNAP_MAATE"}
TIER2_LAYERS = {"BVP_MAATE", "PFE_MAATE", "SOCIO_BOSQUE", "TERRITORIOS_INDIGENAS"}


@dataclass
class SpatialCheckResult:
    valid_topology: bool
    area_ha: float
    duplicate_farm_ids: List[str]
    overlap_farm_ids: List[str]
    coa_tier1_hits: List[str]
    coa_tier2_hits: List[str]


def run_postgis_spatial_check(
    conn: Any,
    geojson_geom: Dict[str, Any],
    exclude_farm_id: str | None = None,
) -> SpatialCheckResult:
    """Executes real PostGIS ST_IsValid/ST_IsSimple/ST_Area/ST_Equals/ST_Overlaps/ST_Intersects."""
    geom_json = json.dumps(geojson_geom)
    with conn.cursor() as cur:
        cur.execute(
            """
            WITH input_plot AS (
                SELECT ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326) AS g
            )
            SELECT
                ST_IsValid(i.g) AND ST_IsSimple(i.g) AS valid_topology,
                CASE
                    WHEN ST_GeometryType(i.g) IN ('ST_Polygon', 'ST_MultiPolygon')
                    THEN ROUND((ST_Area(i.g::geography) / 10000.0)::numeric, 4)::float
                    ELSE 0.0
                END AS area_ha
            FROM input_plot i
            """,
            (geom_json,),
        )
        valid_topology, area_ha = cur.fetchone()

        cur.execute(
            """
            WITH input_plot AS (SELECT ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326) AS g)
            SELECT f.farm_id,
                   ST_Equals(f.geom, i.g) AS is_eq,
                   ST_Overlaps(f.geom, i.g) AS is_ov
            FROM farms f, input_plot i
            WHERE (%s::text IS NULL OR f.farm_id <> %s)
              AND (ST_Equals(f.geom, i.g) OR ST_Overlaps(f.geom, i.g))
            """,
            (geom_json, exclude_farm_id, exclude_farm_id),
        )
        dup_ids, ov_ids = [], []
        for fid, is_eq, is_ov in cur.fetchall():
            if is_eq:
                dup_ids.append(fid)
            if is_ov:
                ov_ids.append(fid)

        cur.execute(
            """
            WITH input_plot AS (SELECT ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326) AS g)
            SELECT DISTINCT r.layer_source, r.tier
            FROM official_reference_layers r, input_plot i
            WHERE ST_Intersects(r.geom, i.g)
            """,
            (geom_json,),
        )
        tier1, tier2 = [], []
        for layer_source, _tier in cur.fetchall():
            if layer_source in TIER1_LAYERS:
                tier1.append(layer_source)
            elif layer_source in TIER2_LAYERS:
                tier2.append(layer_source)

    return SpatialCheckResult(
        valid_topology=bool(valid_topology),
        area_ha=float(area_ha),
        duplicate_farm_ids=sorted(set(dup_ids)),
        overlap_farm_ids=sorted(set(ov_ids)),
        coa_tier1_hits=sorted(set(tier1)),
        coa_tier2_hits=sorted(set(tier2)),
    )


def run_shapely_spatial_check(
    geojson_geom: Dict[str, Any],
    computed_area_ha: float,
    existing_farms: List[Dict[str, Any]],
    coa_layers: List[Dict[str, Any]],
    exclude_farm_id: str | None = None,
) -> SpatialCheckResult:
    """In-memory Shapely parity check matching PostGIS rules when running without Postgres."""
    g = shape(geojson_geom)
    dup_ids, ov_ids = [], []
    for f in existing_farms:
        if exclude_farm_id and f["farm_id"] == exclude_farm_id:
            continue
        other = shape(f["geometry"])
        if g.equals(other):
            dup_ids.append(f["farm_id"])
        elif g.overlaps(other):
            ov_ids.append(f["farm_id"])

    tier1, tier2 = [], []
    for layer in coa_layers:
        lg = shape(layer["geometry"])
        if lg.intersects(g):
            src = layer["layer_source"]
            if src in TIER1_LAYERS:
                tier1.append(src)
            elif src in TIER2_LAYERS:
                tier2.append(src)

    return SpatialCheckResult(
        valid_topology=bool(g.is_valid and g.is_simple),
        area_ha=float(computed_area_ha if geojson_geom["type"] == "Polygon" else 0.0),
        duplicate_farm_ids=sorted(set(dup_ids)),
        overlap_farm_ids=sorted(set(ov_ids)),
        coa_tier1_hits=sorted(set(tier1)),
        coa_tier2_hits=sorted(set(tier2)),
    )
