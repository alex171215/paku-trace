"""Plots and official COA reference layer endpoints."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from app.db import repo
from app.services.geo_validator import LEGAL_DISCLAIMER

router = APIRouter(prefix="/api/v1/plots", tags=["Plots & COA Layers"])


@router.get("")
def list_plots() -> Dict[str, Any]:
    farms = repo.list_farms()
    return {
        "count": len(farms),
        "data_origin": "SIMULATED_DEMO",
        "legal_disclaimer": LEGAL_DISCLAIMER,
        "plots": farms,
    }


@router.get("/layers/coa")
def list_coa_layers() -> Dict[str, Any]:
    layers = repo.list_coa_layers()
    return {
        "type": "FeatureCollection",
        "data_origin": "SIMULATED_DEMO",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "layer_id": l["layer_id"],
                    "layer_source": l["layer_source"],
                    "tier": l["tier"],
                    "name": l["name"],
                    "legal_rule": l["legal_rule"],
                    "data_origin": l["data_origin"],
                },
                "geometry": l["geometry"],
            }
            for l in layers
        ],
    }


@router.get("/{farm_id}")
def get_plot(farm_id: str) -> Dict[str, Any]:
    farm = repo.get_farm(farm_id)
    if not farm:
        raise HTTPException(status_code=404, detail=f"Plot '{farm_id}' not found.")
    return farm
