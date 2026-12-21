"""GeoJSON bundle (<25 MB) & Pre-Validation Passport + QR export endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse, Response

from app.db import repo
from app.services.exporter import build_geojson_bundle, build_passport

router = APIRouter(prefix="/api/v1/exports", tags=["Exports & Passports"])


@router.get("/geojson-bundle")
def export_geojson_bundle() -> Response:
    farms = repo.list_farms()
    bundle_bytes = build_geojson_bundle(farms)
    return Response(
        content=bundle_bytes,
        media_type="application/geo+json",
        headers={"Content-Disposition": 'attachment; filename="paku_trace_eudr_bundle.geojson"'},
    )


@router.get("/passport/{farm_id}")
def export_passport(
    farm_id: str,
    lot_weight_kg: float = Query(default=1200.0, gt=0),
    format: str = Query(default="json"),
) -> Any:
    farm = repo.get_farm(farm_id)
    if not farm:
        raise HTTPException(status_code=404, detail=f"Plot '{farm_id}' not found.")
    passport = build_passport(farm, lot_weight_kg=lot_weight_kg)
    if format.lower() == "html":
        referral_html = (
            f"<p><strong>MAG/SIGTIERRAS Referral:</strong> {passport['mag_sigtierras_referral']['channel']} — "
            f"{passport['mag_sigtierras_referral']['reason']}</p>"
            if passport["mag_sigtierras_referral"]
            else ""
        )
        html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Paku Trace Passport · {farm_id}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:680px;margin:24px auto;padding:20px;border:1px solid #d4dfd7;border-radius:12px}}
.badge{{display:inline-block;padding:4px 10px;border-radius:999px;background:#e6efe8;font-weight:700}}
.warn{{font-size:.82rem;color:#555;border-top:1px solid #ddd;padding-top:10px;margin-top:16px}}</style></head>
<body>
<h2>Paku Trace · Pre-Validation Passport ({passport['data_origin']})</h2>
<p><span class="badge">{passport['eudr_state']}</span></p>
<ul>
  <li><strong>Farm ID:</strong> {passport['farm_id']}</li>
  <li><strong>GeoID:</strong> <code>{passport['geoid']}</code></li>
  <li><strong>Effective Area:</strong> {passport['effective_area_ha']} ha</li>
  <li><strong>Harvest Lot:</strong> {passport['lot_weight_kg']} kg / Max MAG Quota: {passport['max_allowed_kg']} kg
      ({'PASS' if passport['yield_quota_passed'] else 'EXCEEDED'})</li>
  <li><strong>EU Export Eligible:</strong> {passport['export_allowed']}</li>
</ul>
{referral_html}
<img src="{passport['qr_data_uri']}" alt="Lot QR" width="180" height="180"/>
<div class="warn">{passport['legal_disclaimer']}</div>
</body></html>"""
        return HTMLResponse(content=html)
    return passport
