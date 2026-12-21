"""Satellite radar-optical audit endpoints."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from app.db import repo

router = APIRouter(prefix="/api/v1/audits", tags=["Satellite Audits"])


@router.post("/{farm_id}/run")
def run_audit(farm_id: str) -> Dict[str, Any]:
    try:
        return repo.run_satellite_audit(farm_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Plot '{farm_id}' not found.")


@router.get("/{farm_id}/status")
def get_audit_status(farm_id: str) -> Dict[str, Any]:
    farm = repo.get_farm(farm_id)
    if not farm:
        raise HTTPException(status_code=404, detail=f"Plot '{farm_id}' not found.")
    return {
        "farm_id": farm_id,
        "state": farm["state"],
        "audits": farm.get("audits", []),
        "data_origin": farm["data_origin"],
    }
