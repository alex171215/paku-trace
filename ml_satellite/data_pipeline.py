"""Sentinel-1 SAR + Sentinel-2 L2A feature extraction and farm-separated SIMULATED_DEMO dataset.

Optical features (6 dims):
  [ndvi_2020, evi_2020, ndwi_2020, delta_ndvi, delta_evi, delta_ndwi]
SAR features (8 dims):
  [vv_2020_db, vh_2020_db, vh_vv_ratio_2020, delta_vv_db, delta_vh_db,
   glcm_contrast_delta, glcm_homogeneity_delta, glcm_entropy_delta]

Classes:
  0: STABLE_AGROFOREST (no deforestation post-2020-12-31)
  1: REVIEW_PRUNING     (shade-tree pruning / canopy maintenance; triggers human review)
  2: FOREST_LOSS        (severe post-2020 structural canopy clearing -> positive risk class)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np

CLASS_NAMES = ["STABLE_AGROFOREST", "REVIEW_PRUNING", "FOREST_LOSS"]

OPTICAL_FEATURE_NAMES = [
    "ndvi_2020",
    "evi_2020",
    "ndwi_2020",
    "delta_ndvi",
    "delta_evi",
    "delta_ndwi",
]

SAR_FEATURE_NAMES = [
    "vv_2020_db",
    "vh_2020_db",
    "vh_vv_ratio_2020",
    "delta_vv_db",
    "delta_vh_db",
    "glcm_contrast_delta",
    "glcm_homogeneity_delta",
    "glcm_entropy_delta",
]


@dataclass
class FarmSplitDataset:
    x_opt_train: np.ndarray
    x_sar_train: np.ndarray
    y_train: np.ndarray
    farm_ids_train: List[str]
    x_opt_test: np.ndarray
    x_sar_test: np.ndarray
    y_test: np.ndarray
    farm_ids_test: List[str]
    data_origin: str = "SIMULATED_DEMO"


def compute_s2_indices_with_cloud_mask(
    red: np.ndarray,
    nir: np.ndarray,
    blue: np.ndarray,
    swir: np.ndarray,
    cloud_prob: Optional[np.ndarray] = None,
    cloud_threshold: float = 0.20,
) -> Dict[str, float]:
    """Computes cloud-masked median NDVI, EVI, and NDWI (s2cloudless threshold = 20%)."""
    valid = np.ones_like(red, dtype=bool)
    if cloud_prob is not None:
        valid &= cloud_prob <= cloud_threshold
    valid &= nir > 0.05  # basic shadow screen
    if not np.any(valid):
        valid = np.ones_like(red, dtype=bool)

    r = red[valid]
    n = nir[valid]
    b = blue[valid]
    s = swir[valid]

    ndvi = (n - r) / (n + r + 1e-6)
    evi = 2.5 * (n - r) / (n + 6.0 * r - 7.5 * b + 1.0 + 1e-6)
    ndwi = (n - s) / (n + s + 1e-6)
    return {
        "ndvi": float(np.median(ndvi)),
        "evi": float(np.median(evi)),
        "ndwi": float(np.median(ndwi)),
    }


def extract_feature_vectors_from_arrays(
    s2_2020: Dict[str, float],
    s2_2026: Dict[str, float],
    s1_2020: Dict[str, float],
    s1_2026: Dict[str, float],
) -> Tuple[np.ndarray, np.ndarray]:
    """Constructs aligned 6-dim optical and 8-dim SAR feature vectors for inference."""
    x_opt = np.array(
        [
            s2_2020["ndvi"],
            s2_2020["evi"],
            s2_2020["ndwi"],
            s2_2026["ndvi"] - s2_2020["ndvi"],
            s2_2026["evi"] - s2_2020["evi"],
            s2_2026["ndwi"] - s2_2020["ndwi"],
        ],
        dtype=np.float32,
    )
    ratio_2020 = s1_2020["vh_db"] - s1_2020["vv_db"]
    x_sar = np.array(
        [
            s1_2020["vv_db"],
            s1_2020["vh_db"],
            ratio_2020,
            s1_2026["vv_db"] - s1_2020["vv_db"],
            s1_2026["vh_db"] - s1_2020["vh_db"],
            s1_2026["glcm_contrast"] - s1_2020["glcm_contrast"],
            s1_2026["glcm_homogeneity"] - s1_2020["glcm_homogeneity"],
            s1_2026["glcm_entropy"] - s1_2020["glcm_entropy"],
        ],
        dtype=np.float32,
    )
    return x_opt, x_sar


def get_demo_farm_observation(scenario: str) -> Tuple[np.ndarray, np.ndarray]:
    """Returns representative SIMULATED_DEMO satellite feature vectors for demo farms."""
    if scenario == "REVIEW_PRUNING":
        # SYN-FARM-002: Heavy shade-tree pruning causes an optical drop indistinguishable
        # from forest clearing in Sentinel-2, while Sentinel-1 SAR & GLCM stay stable.
        return extract_feature_vectors_from_arrays(
            s2_2020={"ndvi": 0.78, "evi": 0.62, "ndwi": 0.34},
            s2_2026={"ndvi": 0.36, "evi": 0.27, "ndwi": 0.12},
            s1_2020={"vv_db": -8.8, "vh_db": -14.2, "glcm_contrast": 0.42, "glcm_homogeneity": 0.68, "glcm_entropy": 2.15},
            s1_2026={"vv_db": -9.0, "vh_db": -14.4, "glcm_contrast": 0.44, "glcm_homogeneity": 0.67, "glcm_entropy": 2.12},
        )
    if scenario == "FOREST_LOSS":
        # SYN-FARM-005: Both optical vegetation indices AND SAR volumetric backscatter collapse.
        return extract_feature_vectors_from_arrays(
            s2_2020={"ndvi": 0.81, "evi": 0.66, "ndwi": 0.37},
            s2_2026={"ndvi": 0.29, "evi": 0.21, "ndwi": 0.06},
            s1_2020={"vv_db": -8.4, "vh_db": -13.8, "glcm_contrast": 0.44, "glcm_homogeneity": 0.67, "glcm_entropy": 2.22},
            s1_2026={"vv_db": -11.9, "vh_db": -19.2, "glcm_contrast": 0.19, "glcm_homogeneity": 0.85, "glcm_entropy": 1.48},
        )
    # STABLE_AGROFOREST (SYN-FARM-001, 003, 004)
    return extract_feature_vectors_from_arrays(
        s2_2020={"ndvi": 0.77, "evi": 0.61, "ndwi": 0.33},
        s2_2026={"ndvi": 0.75, "evi": 0.60, "ndwi": 0.32},
        s1_2020={"vv_db": -8.9, "vh_db": -14.3, "glcm_contrast": 0.41, "glcm_homogeneity": 0.69, "glcm_entropy": 2.14},
        s1_2026={"vv_db": -8.8, "vh_db": -14.2, "glcm_contrast": 0.42, "glcm_homogeneity": 0.68, "glcm_entropy": 2.16},
    )


def _sample_farm_pixels(
    rng: np.random.Generator,
    label: int,
    n_pixels: int,
    farm_bias: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray]:
    """Generates noisy multi-pixel observations with realistic overlap between classes."""
    x_opt = np.zeros((n_pixels, 6), dtype=np.float32)
    x_sar = np.zeros((n_pixels, 8), dtype=np.float32)

    for i in range(n_pixels):
        ndvi_20 = rng.normal(0.76, 0.06) + farm_bias[0]
        evi_20 = rng.normal(0.60, 0.06) + farm_bias[1]
        ndwi_20 = rng.normal(0.33, 0.05) + farm_bias[2]
        vv_20 = rng.normal(-8.9, 0.7) + farm_bias[3]
        vh_20 = rng.normal(-14.3, 0.8) + farm_bias[4]

        if label == 0:  # STABLE_AGROFOREST (cloud residuals add mild optical noise)
            cloud_drop = rng.uniform(-0.18, 0.0) if rng.random() < 0.25 else 0.0
            d_ndvi = rng.normal(-0.03, 0.07) + cloud_drop
            d_evi = rng.normal(-0.02, 0.06) + cloud_drop * 0.8
            d_ndwi = rng.normal(-0.01, 0.05)
            d_vv = rng.normal(0.0, 0.90)
            d_vh = rng.normal(0.0, 1.05)
            d_con = rng.normal(0.0, 0.08)
            d_hom = rng.normal(0.0, 0.07)
            d_ent = rng.normal(0.0, 0.16)
        elif label == 1:  # REVIEW_PRUNING (optical drop heavily overlaps FOREST_LOSS; SAR moderately noisy)
            d_ndvi = rng.normal(-0.37, 0.10)
            d_evi = rng.normal(-0.30, 0.09)
            d_ndwi = rng.normal(-0.19, 0.07)
            d_vv = rng.normal(-0.75, 1.15)
            d_vh = rng.normal(-1.05, 1.35)
            d_con = rng.normal(0.01, 0.10)
            d_hom = rng.normal(-0.02, 0.09)
            d_ent = rng.normal(-0.08, 0.22)
        else:  # FOREST_LOSS (severe optical drop + structural SAR drop with natural variance)
            d_ndvi = rng.normal(-0.40, 0.10)
            d_evi = rng.normal(-0.33, 0.09)
            d_ndwi = rng.normal(-0.21, 0.07)
            d_vv = rng.normal(-2.55, 1.15)
            d_vh = rng.normal(-3.85, 1.45)
            d_con = rng.normal(-0.18, 0.10)
            d_hom = rng.normal(0.13, 0.09)
            d_ent = rng.normal(-0.48, 0.26)

        x_opt[i] = [ndvi_20, evi_20, ndwi_20, d_ndvi, d_evi, d_ndwi]
        x_sar[i] = [vv_20, vh_20, vh_20 - vv_20, d_vv, d_vh, d_con, d_hom, d_ent]

    return x_opt, x_sar


def generate_farm_separated_dataset(
    seed: int = 20261231,
    n_train_farms: int = 45,
    n_test_farms: int = 18,
    pixels_per_farm: int = 24,
) -> FarmSplitDataset:
    """Builds a farm-disjoint train/test split (zero pixel leakage across the same farm)."""
    rng = np.random.default_rng(seed)

    def build_split(n_farms: int, prefix: str):
        opt_list, sar_list, y_list, fid_list = [], [], [], []
        for idx in range(n_farms):
            label = idx % 3
            farm_id = f"{prefix}-FARM-{idx + 1:03d}"
            farm_bias = rng.normal(0.0, 0.03, size=5)
            xo, xs = _sample_farm_pixels(rng, label, pixels_per_farm, farm_bias)
            opt_list.append(xo)
            sar_list.append(xs)
            y_list.append(np.full(pixels_per_farm, label, dtype=np.int64))
            fid_list.extend([farm_id] * pixels_per_farm)
        return (
            np.vstack(opt_list),
            np.vstack(sar_list),
            np.concatenate(y_list),
            fid_list,
        )

    xo_tr, xs_tr, y_tr, f_tr = build_split(n_train_farms, "TR")
    xo_te, xs_te, y_te, f_te = build_split(n_test_farms, "TE")

    # Verify zero farm overlap
    assert set(f_tr).isdisjoint(set(f_te)), "Farm leakage detected between train and test!"

    return FarmSplitDataset(
        x_opt_train=xo_tr,
        x_sar_train=xs_tr,
        y_train=y_tr,
        farm_ids_train=f_tr,
        x_opt_test=xo_te,
        x_sar_test=xs_te,
        y_test=y_te,
        farm_ids_test=f_te,
        data_origin="SIMULATED_DEMO",
    )
