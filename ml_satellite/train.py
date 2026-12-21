"""Trains OpticalOnlyBaseline and RadarOpticalFusionNet on identical farm-disjoint splits.

Saves:
  - ml_satellite/weights/optical_baseline.pt
  - ml_satellite/weights/radar_optical_fusion.pt
  - ml_satellite/training_logs/metrics.json
  - ml_satellite/training_logs/training_log.csv
  - ml_satellite/training_logs/confusion_matrices.png
  - ml_satellite/training_logs/shade_alert_comparison.png
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import classification_report, confusion_matrix, f1_score, precision_recall_fscore_support

from data_pipeline import CLASS_NAMES, generate_farm_separated_dataset
from model import OpticalOnlyBaseline, RadarOpticalFusionNet

BASE_DIR = Path(__file__).parent
WEIGHTS_DIR = BASE_DIR / "weights"
LOGS_DIR = BASE_DIR / "training_logs"


def _set_seed(seed: int = 42) -> None:
    np.random.seed(seed)
    torch.manual_seed(seed)


def _train_model(
    model: nn.Module,
    inputs: Tuple[torch.Tensor, ...],
    y: torch.Tensor,
    epochs: int = 55,
    lr: float = 3e-3,
    model_name: str = "model",
    log_rows: list = None,
) -> None:
    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-4)
    criterion = nn.CrossEntropyLoss()
    model.train()
    for epoch in range(1, epochs + 1):
        optimizer.zero_grad()
        logits = model(*inputs)
        loss = criterion(logits, y)
        loss.backward()
        optimizer.step()
        if log_rows is not None and (epoch == 1 or epoch % 5 == 0 or epoch == epochs):
            preds = logits.argmax(dim=-1)
            acc = float((preds == y).float().mean().item())
            log_rows.append({"model": model_name, "epoch": epoch, "train_loss": round(float(loss.item()), 4), "train_acc": round(acc, 4)})


def _evaluate(y_true: np.ndarray, y_pred: np.ndarray) -> Dict:
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1, 2])
    macro_f1 = float(f1_score(y_true, y_pred, average="macro"))
    weighted_f1 = float(f1_score(y_true, y_pred, average="weighted"))
    prec, rec, f1_cls, sup = precision_recall_fscore_support(y_true, y_pred, labels=[0, 1, 2], zero_division=0)

    # Shaded-cocoa pruning false-alert rate:
    # Fraction of true REVIEW_PRUNING (class 1) samples falsely flagged as FOREST_LOSS (class 2).
    pruning_mask = y_true == 1
    pruning_total = int(np.sum(pruning_mask))
    pruning_false_forest_loss = int(np.sum((y_true == 1) & (y_pred == 2)))
    shaded_false_alert_rate = round(pruning_false_forest_loss / max(pruning_total, 1), 4)

    return {
        "accuracy": round(float(np.mean(y_true == y_pred)), 4),
        "macro_f1": round(macro_f1, 4),
        "weighted_f1": round(weighted_f1, 4),
        "forest_loss_f1": round(float(f1_cls[2]), 4),
        "forest_loss_precision": round(float(prec[2]), 4),
        "forest_loss_recall": round(float(rec[2]), 4),
        "shaded_cocoa_pruning_total": pruning_total,
        "shaded_cocoa_false_forest_loss_alerts": pruning_false_forest_loss,
        "shaded_cocoa_false_alert_rate": shaded_false_alert_rate,
        "confusion_matrix": cm.tolist(),
        "per_class": {
            CLASS_NAMES[i]: {
                "precision": round(float(prec[i]), 4),
                "recall": round(float(rec[i]), 4),
                "f1": round(float(f1_cls[i]), 4),
                "support": int(sup[i]),
            }
            for i in range(3)
        },
        "classification_report": classification_report(y_true, y_pred, target_names=CLASS_NAMES, digits=4),
    }


def _plot_confusion_matrices(cm_opt: np.ndarray, cm_fus: np.ndarray, out_path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    short_labels = ["Stable\nAgroforest", "Shade\nPruning", "Forest\nLoss"]
    for ax, cm, title in [
        (axes[0], cm_opt, "Optical-Only Baseline (Sentinel-2)"),
        (axes[1], cm_fus, "Radar-Optical Fusion (S1 SAR + S2)"),
    ]:
        im = ax.imshow(cm, cmap="Greens")
        ax.set_title(title, fontsize=11, fontweight="bold")
        ax.set_xticks([0, 1, 2], short_labels, fontsize=9)
        ax.set_yticks([0, 1, 2], short_labels, fontsize=9)
        ax.set_xlabel("Predicted")
        ax.set_ylabel("True")
        for i in range(3):
            for j in range(3):
                color = "white" if cm[i, j] > cm.max() * 0.5 else "black"
                ax.text(j, i, str(cm[i, j]), ha="center", va="center", color=color, fontsize=10, fontweight="bold")
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.suptitle("SIMULATED_DEMO Farm-Separated Held-Out Test Confusion Matrices", fontsize=12, fontweight="bold")
    plt.tight_layout()
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def _plot_comparison_bar(m_opt: Dict, m_fus: Dict, out_path: Path) -> None:
    metrics = ["Macro F1", "Forest-Loss F1", "Shade Pruning\nFalse-Alert Rate"]
    opt_vals = [m_opt["macro_f1"], m_opt["forest_loss_f1"], m_opt["shaded_cocoa_false_alert_rate"]]
    fus_vals = [m_fus["macro_f1"], m_fus["forest_loss_f1"], m_fus["shaded_cocoa_false_alert_rate"]]

    x = np.arange(len(metrics))
    width = 0.34
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    b1 = ax.bar(x - width / 2, opt_vals, width, label="Optical-Only Baseline (S2)", color="#d97706")
    b2 = ax.bar(x + width / 2, fus_vals, width, label="Radar-Optical Fusion (S1+S2)", color="#1b6b3a")

    ax.set_ylabel("Score / Rate (0.0 – 1.0)")
    ax.set_title("SIMULATED_DEMO Benchmark: Optical Baseline vs. Sentinel-1/2 Fusion", fontweight="bold")
    ax.set_xticks(x, metrics)
    ax.set_ylim(0, 1.12)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend()

    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(f"{h:.2f}", xy=(bar.get_x() + bar.get_width() / 2, h), xytext=(0, 4),
                        textcoords="offset points", ha="center", va="bottom", fontsize=9, fontweight="bold")

    fig.text(0.5, 0.01, "Pipeline verification benchmark on SIMULATED_DEMO farm-separated synthetic data (not Ecuador field-farm accuracy).",
             ha="center", fontsize=8, style="italic", color="#555555")
    plt.tight_layout(rect=[0, 0.04, 1, 1])
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def main() -> Dict:
    _set_seed(42)
    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    ds = generate_farm_separated_dataset()
    xo_tr = torch.tensor(ds.x_opt_train, dtype=torch.float32)
    xs_tr = torch.tensor(ds.x_sar_train, dtype=torch.float32)
    y_tr = torch.tensor(ds.y_train, dtype=torch.long)

    xo_te = torch.tensor(ds.x_opt_test, dtype=torch.float32)
    xs_te = torch.tensor(ds.x_sar_test, dtype=torch.float32)

    # Standardize using train statistics only (zero test leakage)
    opt_mean, opt_std = xo_tr.mean(dim=0), xo_tr.std(dim=0) + 1e-6
    sar_mean, sar_std = xs_tr.mean(dim=0), xs_tr.std(dim=0) + 1e-6

    xo_tr_n = (xo_tr - opt_mean) / opt_std
    xo_te_n = (xo_te - opt_mean) / opt_std
    xs_tr_n = (xs_tr - sar_mean) / sar_std
    xs_te_n = (xs_te - sar_mean) / sar_std

    log_rows = []
    opt_model = OpticalOnlyBaseline()
    _train_model(opt_model, (xo_tr_n,), y_tr, epochs=60, model_name="OpticalOnlyBaseline", log_rows=log_rows)

    fus_model = RadarOpticalFusionNet()
    _train_model(fus_model, (xo_tr_n, xs_tr_n), y_tr, epochs=60, model_name="RadarOpticalFusionNet", log_rows=log_rows)

    opt_model.eval()
    fus_model.eval()
    with torch.no_grad():
        pred_opt = opt_model(xo_te_n).argmax(dim=-1).numpy()
        pred_fus = fus_model(xo_te_n, xs_te_n).argmax(dim=-1).numpy()

    m_opt = _evaluate(ds.y_test, pred_opt)
    m_fus = _evaluate(ds.y_test, pred_fus)

    torch.save(
        {
            "state_dict": opt_model.state_dict(),
            "opt_mean": opt_mean,
            "opt_std": opt_std,
            "class_names": CLASS_NAMES,
        },
        WEIGHTS_DIR / "optical_baseline.pt",
    )
    torch.save(
        {
            "state_dict": fus_model.state_dict(),
            "opt_mean": opt_mean,
            "opt_std": opt_std,
            "sar_mean": sar_mean,
            "sar_std": sar_std,
            "class_names": CLASS_NAMES,
        },
        WEIGHTS_DIR / "radar_optical_fusion.pt",
    )

    with open(LOGS_DIR / "training_log.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["model", "epoch", "train_loss", "train_acc"])
        writer.writeheader()
        writer.writerows(log_rows)

    _plot_confusion_matrices(
        np.array(m_opt["confusion_matrix"]),
        np.array(m_fus["confusion_matrix"]),
        LOGS_DIR / "confusion_matrices.png",
    )
    _plot_comparison_bar(m_opt, m_fus, LOGS_DIR / "shade_alert_comparison.png")

    report = {
        "data_origin": "SIMULATED_DEMO",
        "benchmark_note": "Pipeline verification benchmark on farm-separated synthetic Sentinel-1/2 data. Never claim synthetic accuracy as real Ecuador field-farm accuracy.",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "split_summary": {
            "train_farms": len(set(ds.farm_ids_train)),
            "test_farms": len(set(ds.farm_ids_test)),
            "train_samples": int(len(ds.y_train)),
            "test_samples": int(len(ds.y_test)),
            "farm_overlap_count": len(set(ds.farm_ids_train) & set(ds.farm_ids_test)),
            "test_class_counts": {CLASS_NAMES[i]: int(np.sum(ds.y_test == i)) for i in range(3)},
        },
        "optical_only_baseline": m_opt,
        "radar_optical_fusion": m_fus,
    }
    (LOGS_DIR / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({
        "data_origin": report["data_origin"],
        "split_summary": report["split_summary"],
        "optical_only_macro_f1": m_opt["macro_f1"],
        "optical_only_shaded_false_alert_rate": m_opt["shaded_cocoa_false_alert_rate"],
        "radar_optical_macro_f1": m_fus["macro_f1"],
        "radar_optical_forest_loss_f1": m_fus["forest_loss_f1"],
        "radar_optical_shaded_false_alert_rate": m_fus["shaded_cocoa_false_alert_rate"],
    }, indent=2))
    return report


if __name__ == "__main__":
    main()
