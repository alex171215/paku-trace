"""Huawei Cloud ModelArts Standard custom inference service entry script (`customize_service.py`).

Follows the ModelArts custom inference package contract alongside `config.json` and `.pt` weights.
Includes a guarded fallback base class for local smoke tests outside ModelArts.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import torch

try:
    from model_service.pytorch_model_service import PTServingBaseService  # type: ignore
except ImportError:
    class PTServingBaseService:
        """Local fallback base class when running outside Huawei Cloud ModelArts."""

        def __init__(self, model_name: str, model_path: str):
            self.model_name = model_name
            self.model_path = model_path

from model import OpticalOnlyBaseline, RadarOpticalFusionNet

CLASS_NAMES = ["STABLE_AGROFOREST", "REVIEW_PRUNING", "FOREST_LOSS"]


class PakuSatelliteService(PTServingBaseService):
    """ModelArts Standard inference service comparing Optical-Only vs. Radar-Optical Fusion."""

    def __init__(self, model_name: str = "paku_radar_optical", model_path: str = ""):
        super().__init__(model_name, model_path)
        base = Path(model_path).parent if model_path else Path(__file__).parent
        weights_dir = base / "weights" if (base / "weights").exists() else base

        fus_ckpt = torch.load(weights_dir / "radar_optical_fusion.pt", map_location="cpu", weights_only=True)
        opt_ckpt = torch.load(weights_dir / "optical_baseline.pt", map_location="cpu", weights_only=True)

        self.fus_model = RadarOpticalFusionNet()
        self.fus_model.load_state_dict(fus_ckpt["state_dict"])
        self.fus_model.eval()

        self.opt_model = OpticalOnlyBaseline()
        self.opt_model.load_state_dict(opt_ckpt["state_dict"])
        self.opt_model.eval()

        self.opt_mean = fus_ckpt["opt_mean"]
        self.opt_std = fus_ckpt["opt_std"]
        self.sar_mean = fus_ckpt["sar_mean"]
        self.sar_std = fus_ckpt["sar_std"]

    def _preprocess(self, data: Any) -> Dict[str, torch.Tensor]:
        if isinstance(data, (str, bytes)):
            data = json.loads(data)
        x_opt = torch.tensor(data["x_opt"], dtype=torch.float32)
        x_sar = torch.tensor(data["x_sar"], dtype=torch.float32)
        if x_opt.ndim == 1:
            x_opt = x_opt.unsqueeze(0)
        if x_sar.ndim == 1:
            x_sar = x_sar.unsqueeze(0)
        return {
            "x_opt": (x_opt - self.opt_mean) / self.opt_std,
            "x_sar": (x_sar - self.sar_mean) / self.sar_std,
        }

    def _inference(self, data: Dict[str, torch.Tensor]) -> Dict[str, Any]:
        with torch.no_grad():
            fus_probs = torch.softmax(self.fus_model(data["x_opt"], data["x_sar"]), dim=-1)[0]
            opt_probs = torch.softmax(self.opt_model(data["x_opt"]), dim=-1)[0]
        fus_idx = int(fus_probs.argmax().item())
        opt_idx = int(opt_probs.argmax().item())
        return {
            "radar_optical_class": CLASS_NAMES[fus_idx],
            "radar_optical_probs": {CLASS_NAMES[i]: round(float(fus_probs[i].item()), 4) for i in range(3)},
            "optical_baseline_class": CLASS_NAMES[opt_idx],
            "optical_baseline_probs": {CLASS_NAMES[i]: round(float(opt_probs[i].item()), 4) for i in range(3)},
            "forest_loss_risk_score": round(float(fus_probs[2].item()), 4),
        }

    def _postprocess(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return data

    def predict(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._postprocess(self._inference(self._preprocess(payload)))


if __name__ == "__main__":
    from data_pipeline import get_demo_farm_observation

    svc = PakuSatelliteService()
    xo, xs = get_demo_farm_observation("REVIEW_PRUNING")
    print("Local smoke test (SYN-FARM-002 REVIEW_PRUNING):", svc.predict({"x_opt": xo.tolist(), "x_sar": xs.tolist()}))
