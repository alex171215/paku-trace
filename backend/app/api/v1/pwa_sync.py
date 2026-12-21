"""Offline-First PWA idempotent geometry sync endpoint."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.db import repo

router = APIRouter(prefix="/api/v1/pwa", tags=["PWA Sync"])


class SyncGeometryRequest(BaseModel):
    farm_id: Optional[str] = None
    client_sync_id: str = Field(..., min_length=3)
    producer_code: str = "SYN-PROD-CUSTOM"
    producer_label: str = "Productor Demostración"
    crop: str = "cocoa"
    declared_area_ha: Optional[float] = None
    tenure_status: str = "VERIFIED_TITLE"
    gnss_accuracy_meters: Optional[float] = None
    satellite_scenario: str = "STABLE_AGROFOREST"
    data_origin: str = "SIMULATED_DEMO"
    geometry: Dict[str, Any]


@router.post("/sync-geometry")
def sync_geometry(payload: SyncGeometryRequest) -> Dict[str, Any]:
    return repo.upsert_farm_sync(payload.model_dump(), run_audit_if_missing=True)
