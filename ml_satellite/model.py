"""PyTorch architectures comparing Optical-Only Baseline vs. Sentinel-1 SAR + Sentinel-2 Fusion."""

from __future__ import annotations

import torch
import torch.nn as nn


class OpticalOnlyBaseline(nn.Module):
    """Baseline classifier restricted strictly to Sentinel-2 optical indices (6 dims)."""

    def __init__(self, opt_dim: int = 6, hidden: int = 64, num_classes: int = 3):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(opt_dim, hidden),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(hidden, 32),
            nn.ReLU(),
            nn.Linear(32, num_classes),
        )

    def forward(self, x_opt: torch.Tensor) -> torch.Tensor:
        return self.net(x_opt)


class RadarOpticalFusionNet(nn.Module):
    """Fuses Sentinel-2 optical indices (6 dims) with Sentinel-1 SAR & GLCM features (8 dims)
    to separate temporary shade-tree pruning from post-2020 forest loss."""

    def __init__(self, opt_dim: int = 6, sar_dim: int = 8, hidden: int = 64, num_classes: int = 3):
        super().__init__()
        self.opt_branch = nn.Sequential(nn.Linear(opt_dim, hidden), nn.ReLU(), nn.Dropout(0.2))
        self.sar_branch = nn.Sequential(nn.Linear(sar_dim, hidden), nn.ReLU(), nn.Dropout(0.2))
        self.head = nn.Sequential(
            nn.Linear(hidden * 2, 32),
            nn.ReLU(),
            nn.Linear(32, num_classes),
        )

    def forward(self, x_opt: torch.Tensor, x_sar: torch.Tensor) -> torch.Tensor:
        h = torch.cat([self.opt_branch(x_opt), self.sar_branch(x_sar)], dim=-1)
        return self.head(h)
