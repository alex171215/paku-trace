"""Database repository supporting PostgreSQL+PostGIS (Docker/RDS) and in-memory unit-test store."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import settings
from app.services.coa_checker import run_postgis_spatial_check, run_shapely_spatial_check
from app.services.geo_validator import build_geoid, validate_geometry_payload
from app.services.modelarts_client import satellite_client
from app.services.state_machine import compute_initial_state, resolve_human_review

DATASET_DIR = Path(__file__).resolve().parents[2] / "ml_satellite" / "sample_dataset"


def _load_geojson(name: str) -> Dict[str, Any]:
    return json.loads((DATASET_DIR / name).read_text(encoding="utf-8"))


class PakuRepository:
    def __init__(self, database_url: Optional[str] = None) -> None:
        self.database_url = database_url if database_url is not None else settings.database_url
        self.use_postgres = bool(self.database_url and self.database_url.startswith("postgres"))
        self._mem_layers: List[Dict[str, Any]] = []
        self._mem_farms: Dict[str, Dict[str, Any]] = {}
        self._mem_audits: Dict[str, List[Dict[str, Any]]] = {}
        self._mem_reviews: Dict[str, List[Dict[str, Any]]] = {}

    def _connect(self):
        import psycopg

        return psycopg.connect(self.database_url)

    def seed_demo_data(self) -> int:
        coa_fc = _load_geojson("coa_layers_mock.geojson")
        farms_fc = _load_geojson("demo_farms.geojson")

        if self.use_postgres:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO collection_centers (center_id, name, province, crop, max_yield_kg_per_ha, data_origin)
                        VALUES ('SYN-CTR-001', 'Centro de Acopio Piloto Cacao (SIMULATED_DEMO)', 'Esmeraldas', 'cocoa', 850.0, 'SIMULATED_DEMO')
                        ON CONFLICT (center_id) DO NOTHING
                        """
                    )
                    cur.execute("SELECT COUNT(*) FROM official_reference_layers")
                    if cur.fetchone()[0] == 0:
                        for feat in coa_fc["features"]:
                            props = feat["properties"]
                            cur.execute(
                                """
                                INSERT INTO official_reference_layers (layer_source, tier, name, legal_rule, data_origin, geom)
                                VALUES (%s, %s, %s, %s, %s, ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))
                                """,
                                (
                                    props["layer_source"],
                                    props["tier"],
                                    props["name"],
                                    props["legal_rule"],
                                    props.get("data_origin", "SIMULATED_DEMO"),
                                    json.dumps(feat["geometry"]),
                                ),
                            )
                conn.commit()
        else:
            if not self._mem_layers:
                for idx, feat in enumerate(coa_fc["features"], start=1):
                    props = feat["properties"]
                    self._mem_layers.append(
                        {
                            "layer_id": idx,
                            "layer_source": props["layer_source"],
                            "tier": props["tier"],
                            "name": props["name"],
                            "legal_rule": props["legal_rule"],
                            "data_origin": props.get("data_origin", "SIMULATED_DEMO"),
                            "geometry": feat["geometry"],
                        }
                    )

        count = 0
        for feat in farms_fc["features"]:
            props = feat["properties"]
            payload = {
                "farm_id": props["farm_id"],
                "producer_code": props["producer_code"],
                "producer_label": props["producer_label"],
                "crop": props["crop"],
                "declared_area_ha": props["declared_area_ha"],
                "tenure_status": props["tenure_status"],
                "gnss_accuracy_meters": props["gnss_accuracy_meters"],
                "client_sync_id": props["client_sync_id"],
                "satellite_scenario": props["satellite_scenario"],
                "data_origin": props.get("data_origin", "SIMULATED_DEMO"),
                "geometry": feat["geometry"],
            }
            self.upsert_farm_sync(payload, run_audit_if_missing=True)
            count += 1
        return count

    def list_coa_layers(self) -> List[Dict[str, Any]]:
        if self.use_postgres:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT layer_id, layer_source, tier, name, legal_rule, data_origin, ST_AsGeoJSON(geom) FROM official_reference_layers ORDER BY layer_id"
                    )
                    return [
                        {
                            "layer_id": r[0],
                            "layer_source": r[1],
                            "tier": r[2],
                            "name": r[3],
                            "legal_rule": r[4],
                            "data_origin": r[5],
                            "geometry": json.loads(r[6]),
                        }
                        for r in cur.fetchall()
                    ]
        return list(self._mem_layers)

    def _row_to_farm(self, row: tuple) -> Dict[str, Any]:
        (
            farm_id, producer_code, crop, geom_type, geom_json, geoid, client_sync_id,
            declared_ha, computed_ha, requires_polygon, gnss_acc, tenure_status,
            scenario, state, tier1, tier2, overlaps, data_origin, created_at, updated_at,
        ) = row
        effective_ha = computed_ha if geom_type == "Polygon" and computed_ha > 0 else declared_ha
        return {
            "farm_id": farm_id,
            "producer_code": producer_code,
            "crop": crop,
            "geom_type": geom_type,
            "geometry": json.loads(geom_json),
            "geoid": geoid,
            "client_sync_id": client_sync_id,
            "declared_area_ha": round(float(declared_ha), 4),
            "computed_area_ha": round(float(computed_ha), 4),
            "effective_area_ha": round(float(effective_ha), 4),
            "requires_polygon": bool(requires_polygon),
            "gnss_accuracy_meters": gnss_acc,
            "tenure_status": tenure_status,
            "satellite_scenario": scenario,
            "state": state,
            "coa_tier1_hits": tier1 or [],
            "coa_tier2_hits": tier2 or [],
            "overlap_farm_ids": overlaps or [],
            "data_origin": data_origin,
            "created_at": created_at.isoformat() if hasattr(created_at, "isoformat") else str(created_at),
            "updated_at": updated_at.isoformat() if hasattr(updated_at, "isoformat") else str(updated_at),
        }

    def list_farms(self) -> List[Dict[str, Any]]:
        if self.use_postgres:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT farm_id, producer_code, crop, geom_type, ST_AsGeoJSON(geom), geoid,
                               client_sync_id, declared_area_ha, computed_area_ha, requires_polygon,
                               gnss_accuracy_meters, tenure_status, satellite_scenario, state,
                               coa_tier1_hits, coa_tier2_hits, overlap_farm_ids, data_origin,
                               created_at, updated_at
                        FROM farms ORDER BY farm_id
                        """
                    )
                    return [self._row_to_farm(r) for r in cur.fetchall()]
        return [self._mem_farms[k] for k in sorted(self._mem_farms.keys())]

    def get_farm(self, farm_id: str) -> Optional[Dict[str, Any]]:
        if self.use_postgres:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT farm_id, producer_code, crop, geom_type, ST_AsGeoJSON(geom), geoid,
                               client_sync_id, declared_area_ha, computed_area_ha, requires_polygon,
                               gnss_accuracy_meters, tenure_status, satellite_scenario, state,
                               coa_tier1_hits, coa_tier2_hits, overlap_farm_ids, data_origin,
                               created_at, updated_at
                        FROM farms WHERE farm_id = %s
                        """,
                        (farm_id,),
                    )
                    row = cur.fetchone()
                    if not row:
                        return None
                    farm = self._row_to_farm(row)
                    cur.execute(
                        "SELECT audit_id, run_id, inference_backend, optical_baseline_class, radar_optical_class, forest_loss_risk_score, optical_probs, radar_optical_probs, evidence_summary, data_origin, created_at FROM satellite_audits WHERE farm_id=%s ORDER BY audit_id DESC LIMIT 5",
                        (farm_id,),
                    )
                    farm["audits"] = [
                        {
                            "audit_id": r[0], "run_id": r[1], "inference_backend": r[2],
                            "optical_baseline_class": r[3], "radar_optical_class": r[4],
                            "forest_loss_risk_score": r[5], "optical_probs": r[6],
                            "radar_optical_probs": r[7], "evidence_summary": r[8],
                            "data_origin": r[9], "created_at": r[10].isoformat(),
                        }
                        for r in cur.fetchall()
                    ]
                    cur.execute(
                        "SELECT decision_id, reviewer_role, previous_state, new_state, rationale, field_photo_ref, data_origin, created_at FROM review_decisions WHERE farm_id=%s ORDER BY decision_id DESC",
                        (farm_id,),
                    )
                    farm["reviews"] = [
                        {
                            "decision_id": r[0], "reviewer_role": r[1], "previous_state": r[2],
                            "new_state": r[3], "rationale": r[4], "field_photo_ref": r[5],
                            "data_origin": r[6], "created_at": r[7].isoformat(),
                        }
                        for r in cur.fetchall()
                    ]
                    return farm

        farm = self._mem_farms.get(farm_id)
        if not farm:
            return None
        out = dict(farm)
        out["audits"] = list(reversed(self._mem_audits.get(farm_id, [])))
        out["reviews"] = list(reversed(self._mem_reviews.get(farm_id, [])))
        return out

    def upsert_farm_sync(self, payload: Dict[str, Any], run_audit_if_missing: bool = True) -> Dict[str, Any]:
        val = validate_geometry_payload(payload["geometry"], payload.get("declared_area_ha"))
        geoid = val.geoid
        client_sync_id = payload.get("client_sync_id") or f"sync-{geoid[:8]}"
        producer_code = payload.get("producer_code", "SYN-PROD-CUSTOM")
        producer_label = payload.get("producer_label", f"Producer {producer_code}")
        crop = payload.get("crop", "cocoa")
        tenure_status = payload.get("tenure_status", "VERIFIED_TITLE")
        gnss_acc = payload.get("gnss_accuracy_meters")
        scenario = payload.get("satellite_scenario", "STABLE_AGROFOREST")
        data_origin = payload.get("data_origin", settings.data_origin)

        # Idempotent deduplication by geoid OR (client_sync_id, geoid) OR ST_Equals
        existing_farm_id = None
        if self.use_postgres:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT farm_id FROM farms WHERE geoid = %s OR (client_sync_id = %s AND geoid = %s) OR ST_Equals(geom, ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)) LIMIT 1",
                        (geoid, client_sync_id, geoid, json.dumps(val.geojson)),
                    )
                    row = cur.fetchone()
                    if row:
                        existing_farm_id = row[0]
        else:
            for fid, f in self._mem_farms.items():
                if f["geoid"] == geoid or (f["client_sync_id"] == client_sync_id and f["geoid"] == geoid):
                    existing_farm_id = fid
                    break

        farm_id = existing_farm_id or payload.get("farm_id") or f"PLOT-{geoid[:8].upper()}"

        if self.use_postgres:
            with self._connect() as conn:
                spatial = run_postgis_spatial_check(conn, val.geojson, exclude_farm_id=farm_id)
                if not existing_farm_id and spatial.duplicate_farm_ids:
                    existing_farm_id = spatial.duplicate_farm_ids[0]
                    farm_id = existing_farm_id
        else:
            spatial = run_shapely_spatial_check(
                val.geojson, val.computed_area_ha, list(self._mem_farms.values()), self._mem_layers, exclude_farm_id=farm_id
            )
            if not existing_farm_id and spatial.duplicate_farm_ids:
                existing_farm_id = spatial.duplicate_farm_ids[0]
                farm_id = existing_farm_id

        area_ha = spatial.area_ha if val.geom_type == "Polygon" else 0.0
        requires_poly = (area_ha > 3.5) if val.geom_type == "Polygon" else val.requires_polygon
        audit_res = satellite_client.run_audit(farm_id, scenario=scenario)
        state = compute_initial_state(
            spatial.coa_tier1_hits,
            spatial.coa_tier2_hits,
            audit_res["radar_optical_class"],
            tenure_status,
        )

        now = datetime.now(timezone.utc)
        if self.use_postgres:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO producers (producer_code, producer_label, data_origin)
                        VALUES (%s, %s, %s) ON CONFLICT (producer_code) DO NOTHING
                        """,
                        (producer_code, producer_label, data_origin),
                    )
                    if existing_farm_id:
                        cur.execute(
                            """
                            UPDATE farms SET
                                updated_at = NOW(),
                                gnss_accuracy_meters = COALESCE(%s, gnss_accuracy_meters),
                                overlap_farm_ids = %s::jsonb
                            WHERE farm_id = %s
                            """,
                            (gnss_acc, json.dumps(spatial.overlap_farm_ids), farm_id),
                        )
                    else:
                        cur.execute(
                            """
                            INSERT INTO farms (
                                farm_id, producer_code, crop, geom_type, geom, geoid, client_sync_id,
                                declared_area_ha, computed_area_ha, requires_polygon, gnss_accuracy_meters,
                                tenure_status, satellite_scenario, state, coa_tier1_hits, coa_tier2_hits,
                                overlap_farm_ids, data_origin
                            ) VALUES (
                                %s, %s, %s, %s, ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), %s, %s,
                                %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s
                            )
                            """,
                            (
                                farm_id, producer_code, crop, val.geom_type, json.dumps(val.geojson), geoid,
                                client_sync_id, val.declared_area_ha, area_ha, requires_poly, gnss_acc,
                                tenure_status, scenario, state, json.dumps(spatial.coa_tier1_hits),
                                json.dumps(spatial.coa_tier2_hits), json.dumps(spatial.overlap_farm_ids), data_origin,
                            ),
                        )
                        if run_audit_if_missing:
                            cur.execute(
                                """
                                INSERT INTO satellite_audits (
                                    farm_id, run_id, inference_backend, optical_baseline_class,
                                    radar_optical_class, forest_loss_risk_score, optical_probs,
                                    radar_optical_probs, evidence_summary, data_origin
                                ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s)
                                """,
                                (
                                    farm_id, audit_res["run_id"], audit_res["inference_backend"],
                                    audit_res["optical_baseline_class"], audit_res["radar_optical_class"],
                                    audit_res["forest_loss_risk_score"], json.dumps(audit_res["optical_probs"]),
                                    json.dumps(audit_res["radar_optical_probs"]), audit_res["evidence_summary"],
                                    data_origin,
                                ),
                            )
                conn.commit()
        else:
            if not existing_farm_id:
                effective = area_ha if val.geom_type == "Polygon" and area_ha > 0 else val.declared_area_ha
                self._mem_farms[farm_id] = {
                    "farm_id": farm_id,
                    "producer_code": producer_code,
                    "crop": crop,
                    "geom_type": val.geom_type,
                    "geometry": val.geojson,
                    "geoid": geoid,
                    "client_sync_id": client_sync_id,
                    "declared_area_ha": val.declared_area_ha,
                    "computed_area_ha": area_ha,
                    "effective_area_ha": round(effective, 4),
                    "requires_polygon": requires_poly,
                    "gnss_accuracy_meters": gnss_acc,
                    "tenure_status": tenure_status,
                    "satellite_scenario": scenario,
                    "state": state,
                    "coa_tier1_hits": spatial.coa_tier1_hits,
                    "coa_tier2_hits": spatial.coa_tier2_hits,
                    "overlap_farm_ids": spatial.overlap_farm_ids,
                    "data_origin": data_origin,
                    "created_at": now.isoformat(),
                    "updated_at": now.isoformat(),
                }
                if run_audit_if_missing:
                    self._mem_audits.setdefault(farm_id, []).append(
                        {**audit_res, "audit_id": 1, "created_at": now.isoformat()}
                    )
            else:
                self._mem_farms[farm_id]["updated_at"] = now.isoformat()
                self._mem_farms[farm_id]["overlap_farm_ids"] = spatial.overlap_farm_ids

        farm = self.get_farm(farm_id)
        return {
            "farm_id": farm_id,
            "geoid": geoid,
            "deduplicated": bool(existing_farm_id),
            "overlap_detected": bool(spatial.overlap_farm_ids),
            "overlap_farm_ids": spatial.overlap_farm_ids,
            "farm": farm,
        }

    def run_satellite_audit(self, farm_id: str) -> Dict[str, Any]:
        farm = self.get_farm(farm_id)
        if not farm:
            raise KeyError(farm_id)
        audit_res = satellite_client.run_audit(farm_id, scenario=farm.get("satellite_scenario", "STABLE_AGROFOREST"))
        new_state = compute_initial_state(
            farm["coa_tier1_hits"],
            farm["coa_tier2_hits"],
            audit_res["radar_optical_class"],
            farm["tenure_status"],
        )
        now = datetime.now(timezone.utc)
        if self.use_postgres:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO satellite_audits (
                            farm_id, run_id, inference_backend, optical_baseline_class,
                            radar_optical_class, forest_loss_risk_score, optical_probs,
                            radar_optical_probs, evidence_summary, data_origin
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s)
                        """,
                        (
                            farm_id, audit_res["run_id"], audit_res["inference_backend"],
                            audit_res["optical_baseline_class"], audit_res["radar_optical_class"],
                            audit_res["forest_loss_risk_score"], json.dumps(audit_res["optical_probs"]),
                            json.dumps(audit_res["radar_optical_probs"]), audit_res["evidence_summary"],
                            farm["data_origin"],
                        ),
                    )
                    cur.execute("UPDATE farms SET state=%s, updated_at=NOW() WHERE farm_id=%s", (new_state, farm_id))
                conn.commit()
        else:
            audits = self._mem_audits.setdefault(farm_id, [])
            audits.append({**audit_res, "audit_id": len(audits) + 1, "created_at": now.isoformat()})
            self._mem_farms[farm_id]["state"] = new_state
            self._mem_farms[farm_id]["updated_at"] = now.isoformat()
        return {"audit": audit_res, "state": new_state}

    def record_review(
        self,
        farm_id: str,
        action: str,
        rationale: str,
        reviewer_role: str = "COOPERATIVE_TECHNICIAN",
        field_photo_ref: Optional[str] = None,
    ) -> Dict[str, Any]:
        farm = self.get_farm(farm_id)
        if not farm:
            raise KeyError(farm_id)
        prev_state = farm["state"]
        new_state = resolve_human_review(prev_state, action, farm["tenure_status"], rationale)
        now = datetime.now(timezone.utc)
        decision = {
            "farm_id": farm_id,
            "reviewer_role": reviewer_role,
            "previous_state": prev_state,
            "new_state": new_state,
            "rationale": rationale,
            "field_photo_ref": field_photo_ref,
            "data_origin": farm["data_origin"],
            "created_at": now.isoformat(),
        }
        if self.use_postgres:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO review_decisions (
                            farm_id, reviewer_role, previous_state, new_state, rationale, field_photo_ref, data_origin
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """,
                        (farm_id, reviewer_role, prev_state, new_state, rationale, field_photo_ref, farm["data_origin"]),
                    )
                    cur.execute("UPDATE farms SET state=%s, updated_at=NOW() WHERE farm_id=%s", (new_state, farm_id))
                conn.commit()
        else:
            revs = self._mem_reviews.setdefault(farm_id, [])
            decision["decision_id"] = len(revs) + 1
            revs.append(decision)
            self._mem_farms[farm_id]["state"] = new_state
            self._mem_farms[farm_id]["updated_at"] = now.isoformat()
        return {"decision": decision, "farm": self.get_farm(farm_id)}


repo = PakuRepository()
