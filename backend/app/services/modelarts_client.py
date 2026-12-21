"""Inference adapter switching cleanly between local PyTorch weights and Huawei Cloud ModelArts."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path
from typing import Any, Dict

import requests

from app.config import settings

ML_DIR = Path(__file__).resolve().parents[3] / "ml_satellite"
if str(ML_DIR) not in sys.path:
    sys.path.insert(0, str(ML_DIR))

from data_pipeline import get_demo_farm_observation  # type: ignore[import-not-found]  # noqa: E402


class SatelliteInferenceClient:
    def __init__(self) -> None:
        self._service = None

    def _get_local_service(self):
        if self._service is None:
            from customize_service import PakuSatelliteService  # type: ignore[import-not-found]  # noqa: E402

            weights_dir = ML_DIR / "weights"
            if not (weights_dir / "radar_optical_fusion.pt").exists():
                import train  # type: ignore[import-not-found]  # noqa: E402

                train.main()
            self._service = PakuSatelliteService(model_path=str(weights_dir / "radar_optical_fusion.pt"))
        return self._service

    def run_audit(self, farm_id: str, scenario: str = "STABLE_AGROFOREST") -> Dict[str, Any]:
        x_opt, x_sar = get_demo_farm_observation(scenario)
        payload = {"x_opt": x_opt.tolist(), "x_sar": x_sar.tolist()}
        backend = settings.inference_backend.strip().lower()
        run_id = f"paku-{backend}-{uuid.uuid4().hex[:10]}"

        if backend == "modelarts" and settings.modelarts_endpoint:
            resp = requests.post(
                settings.modelarts_endpoint,
                headers={
                    "X-Auth-Token": settings.modelarts_token,
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=30,
            )
            resp.raise_for_status()
            out = resp.json()
        else:
            svc = self._get_local_service()
            out = svc.predict(payload)

        if out["radar_optical_class"] == "REVIEW_PRUNING" and out["optical_baseline_class"] == "FOREST_LOSS":
            summary = (
                f"Optical-only baseline flagged {farm_id} as FOREST_LOSS due to NDVI drop ({x_opt[3]:+.2f}), "
                f"whereas Sentinel-1 SAR VH/VV ({x_sar[4]:+.2f} dB) & GLCM remained stable -> routed to REVIEW_PRUNING."
            )
        elif out["radar_optical_class"] == "FOREST_LOSS":
            summary = (
                f"Both Sentinel-2 optical indices ({x_opt[3]:+.2f}) and Sentinel-1 SAR backscatter ({x_sar[4]:+.2f} dB) "
                "show post-2020 canopy loss."
            )
        else:
            summary = (
                f"Stable agroforestry canopy across 2020–2026 baseline (delta_NDVI={x_opt[3]:+.2f}, delta_VH={x_sar[4]:+.2f} dB)."
            )

        return {
            "farm_id": farm_id,
            "run_id": run_id,
            "inference_backend": backend,
            "optical_baseline_class": out["optical_baseline_class"],
            "radar_optical_class": out["radar_optical_class"],
            "forest_loss_risk_score": out["forest_loss_risk_score"],
            "optical_probs": out["optical_baseline_probs"],
            "radar_optical_probs": out["radar_optical_probs"],
            "evidence_summary": summary,
            "data_origin": settings.data_origin,
        }


satellite_client = SatelliteInferenceClient()
