"""EUDR <25 MB RFC 7946 GeoJSON exporter, HTTP 413 guard, QR generator & Pre-Validation Passport."""

from __future__ import annotations

import base64
import io
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import qrcode
from fastapi import HTTPException

from app.config import settings
from app.services.geo_validator import LEGAL_DISCLAIMER

MAG_DEFAULT_MAX_YIELD_KG_PER_HA = 850.0  # Cooperative reference ceiling for cacao dry beans


def build_geojson_bundle(
    farms: List[Dict[str, Any]],
    max_bytes: Optional[int] = None,
) -> bytes:
    """Compiles RFC 7946 FeatureCollection for EU TRACES NT / GUIA and enforces <25 MB cap."""
    limit = max_bytes if max_bytes is not None else settings.export_max_bytes
    eligible_features = []
    excluded_summary = []

    for f in farms:
        state = f["state"]
        if state == "ELEGIBLE_EXPORTACION":
            eligible_features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "farm_id": f["farm_id"],
                        "geoid": f["geoid"],
                        "producer_code": f["producer_code"],
                        "crop": f["crop"],
                        "effective_area_ha": f["effective_area_ha"],
                        "computed_area_ha": f["computed_area_ha"],
                        "declared_area_ha": f["declared_area_ha"],
                        "gnss_accuracy_meters": f.get("gnss_accuracy_meters"),
                        "tenure_status": f["tenure_status"],
                        "eudr_state": state,
                        "data_origin": f.get("data_origin", "SIMULATED_DEMO"),
                    },
                    "geometry": f["geometry"],
                }
            )
        else:
            referral = None
            if state == "APTA_AMBIENTAL_PENDIENTE_LEGALIDAD":
                referral = "MAG/SIGTIERRAS land-tenure regularization referral (blocked from EU export per Art. 9(1)(h))"
            excluded_summary.append(
                {
                    "farm_id": f["farm_id"],
                    "eudr_state": state,
                    "excluded_from_traces_nt": True,
                    "referral": referral,
                }
            )

    bundle = {
        "type": "FeatureCollection",
        "name": "paku_trace_eudr_prevalidation_bundle",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "data_origin": settings.data_origin,
        "legal_disclaimer": LEGAL_DISCLAIMER,
        "export_policy": "Only ELEGIBLE_EXPORTACION plots are included in features[]; APTA_AMBIENTAL_PENDIENTE_LEGALIDAD and blocked plots are excluded per EUDR Art. 9(1)(h).",
        "excluded_plots": excluded_summary,
        "features": eligible_features,
    }
    raw_bytes = json.dumps(bundle, ensure_ascii=False, indent=2).encode("utf-8")
    if len(raw_bytes) >= limit:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Consolidated GeoJSON bundle ({len(raw_bytes)} bytes) exceeds limit ({limit} bytes). "
                "Split exports into cooperative sub-batches (<25 MB per TRACES NT / GUIA upload)."
            ),
        )
    return raw_bytes


def make_qr_data_uri(payload_text: str) -> str:
    img = qrcode.make(payload_text)
    buf = io.BytesIO()
    img.get_image().save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def build_passport(
    farm: Dict[str, Any],
    lot_weight_kg: float = 1200.0,
    max_yield_kg_per_ha: float = MAG_DEFAULT_MAX_YIELD_KG_PER_HA,
) -> Dict[str, Any]:
    """Builds JSON + QR Pre-Validation Passport with MAG biological yield quota check."""
    area_ha = farm["effective_area_ha"] or farm["declared_area_ha"] or 1.0
    max_allowed_kg = round(area_ha * max_yield_kg_per_ha, 2)
    quota_passed = lot_weight_kg <= max_allowed_kg
    state = farm["state"]
    export_allowed = state == "ELEGIBLE_EXPORTACION" and quota_passed

    qr_obj = {
        "farm_id": farm["farm_id"],
        "geoid": farm["geoid"],
        "state": state,
        "area_ha": area_ha,
        "lot_weight_kg": lot_weight_kg,
        "max_allowed_kg": max_allowed_kg,
        "quota_passed": quota_passed,
        "data_origin": farm.get("data_origin", "SIMULATED_DEMO"),
    }
    qr_uri = make_qr_data_uri(json.dumps(qr_obj, separators=(",", ":")))

    mag_referral = None
    if state == "APTA_AMBIENTAL_PENDIENTE_LEGALIDAD":
        mag_referral = {
            "channel": "MAG / SIGTIERRAS Land Titling Regularization",
            "reason": "Satellite & COA compliant, but tenure is pending/in-process (blocked for EU TRACES NT per Art. 9(1)(h)).",
        }

    return {
        "farm_id": farm["farm_id"],
        "geoid": farm["geoid"],
        "producer_code": farm["producer_code"],
        "crop": farm["crop"],
        "eudr_state": state,
        "export_allowed": export_allowed,
        "effective_area_ha": area_ha,
        "lot_weight_kg": lot_weight_kg,
        "max_allowed_kg": max_allowed_kg,
        "yield_quota_passed": quota_passed,
        "mag_sigtierras_referral": mag_referral,
        "qr_data_uri": qr_uri,
        "qr_payload": qr_obj,
        "data_origin": farm.get("data_origin", "SIMULATED_DEMO"),
        "legal_disclaimer": LEGAL_DISCLAIMER,
    }
