"""Evaluate the trained model (CRISP-DM: *Evaluation*).

Computes accuracy, balanced accuracy, a per-class report and the confusion
matrix on the untouched test set, compares against a simple baseline
(always predicting the most frequent action) and saves charts plus a
Markdown report to ``reports/evaluation/``.

Usage::

    python -m src.ai.evaluate
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
)

from src.ai.data_logger import LABEL_COLUMN  # noqa: E402
from src.ai.data_preparation import TEST_FILE, build_features  # noqa: E402
from src.ai.train import MODEL_FILE, ModelBundle  # noqa: E402
from src.game import settings  # noqa: E402

EVAL_DIR: Path = settings.REPORTS_DIR / "evaluation"

# Chart styling (validated reference palette, see dataviz guidelines).
SERIES_1 = "#257de0"
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#666666"
GRID_COLOR = "#e6e6e6"
SEQUENTIAL = "Blues"  # one hue, light -> dark


@dataclass
class EvaluationResult:
    accuracy: float
    balanced_accuracy: float
    baseline_accuracy: float
    baseline_label: str
    labels: list[str]
    confusion: np.ndarray
    per_class: dict[str, dict[str, float]]
    test_rows: int
    report_path: Path


def _style(ax: plt.Axes, title: str, xlabel: str = "", ylabel: str = "") -> None:
    ax.set_title(title, loc="left", fontsize=12, color=TEXT_PRIMARY, pad=12)
    ax.set_xlabel(xlabel, color=TEXT_SECONDARY)
    ax.set_ylabel(ylabel, color=TEXT_SECONDARY)
    ax.tick_params(colors=TEXT_SECONDARY, labelsize=9, length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID_COLOR)


def plot_confusion(cm: np.ndarray, labels: list[str], path: Path) -> None:
    """Row-normalised confusion matrix (share of each true action)."""
    with np.errstate(invalid="ignore", divide="ignore"):
        norm = np.nan_to_num(cm / cm.sum(axis=1, keepdims=True))
    fig, ax = plt.subplots(figsize=(8, 7), dpi=120)
    image = ax.imshow(norm, cmap=SEQUENTIAL, vmin=0, vmax=1)
    ax.set_xticks(range(len(labels)), labels, rotation=45, ha="right")
    ax.set_yticks(range(len(labels)), labels)
    for i in range(len(labels)):
        for j in range(len(labels)):
            value = norm[i, j]
            if value >= 0.05:  # label only meaningful cells
                ax.text(j, i, f"{value:.0%}", ha="center", va="center", fontsize=8,
                        color="white" if value > 0.55 else TEXT_PRIMARY)
    _style(ax, "Confusion Matrix (Anteil je echter Aktion)",
           "vorhergesagte Aktion", "echte Aktion")
    ax.spines["bottom"].set_visible(False)
    cbar = fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    cbar.ax.tick_params(colors=TEXT_SECONDARY, labelsize=8)
    cbar.outline.set_visible(False)  # type: ignore[operator]  # matplotlib stub
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_f1(per_class: dict[str, dict[str, float]], labels: list[str],
            path: Path) -> None:
    values = [per_class[label]["f1-score"] for label in labels]
    order = np.argsort(values)[::-1]
    fig, ax = plt.subplots(figsize=(8, 0.4 * len(labels) + 1.4), dpi=120)
    ax.barh([labels[i] for i in order], [values[i] for i in order],
            color=SERIES_1, height=0.6)
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.grid(axis="x", color=GRID_COLOR, linewidth=0.8)
    ax.set_axisbelow(True)
    _style(ax, "F1-Score je Aktion (Testdaten)", "F1-Score")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_importance(bundle: ModelBundle, path: Path) -> bool:
    importance = getattr(bundle.model, "feature_importances_", None)
    if importance is None:
        return False
    order = np.argsort(importance)[::-1]
    fig, ax = plt.subplots(figsize=(8, 0.36 * len(order) + 1.2), dpi=120)
    ax.barh([bundle.features[i] for i in order], importance[order],
            color=SERIES_1, height=0.6)
    ax.invert_yaxis()
    ax.grid(axis="x", color=GRID_COLOR, linewidth=0.8)
    ax.set_axisbelow(True)
    _style(ax, "Feature Importance des Modells", "Wichtigkeit")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return True


def evaluate(model_file: Path = MODEL_FILE, test_file: Path = TEST_FILE,
             out_dir: Path = EVAL_DIR) -> EvaluationResult:
    """Evaluate the saved model on the test set and write the report."""
    import joblib

    bundle: ModelBundle = joblib.load(model_file)
    test = pd.read_csv(test_file)
    x = build_features(test).to_numpy()
    y_true = test[LABEL_COLUMN].astype(str).to_numpy()
    y_pred = bundle.model.predict(x)

    labels = sorted(set(y_true) | set(bundle.classes))
    accuracy = float(accuracy_score(y_true, y_pred))
    balanced = float(balanced_accuracy_score(y_true, y_pred))
    majority = pd.Series(y_true).value_counts().idxmax()
    baseline = float(np.mean(y_true == majority))
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    report = classification_report(y_true, y_pred, labels=labels,
                                   output_dict=True, zero_division=0)
    per_class = {label: report[label] for label in labels}

    out_dir.mkdir(parents=True, exist_ok=True)
    plot_confusion(cm, labels, out_dir / "confusion_matrix.png")
    plot_f1(per_class, labels, out_dir / "f1_per_class.png")
    has_importance = plot_importance(bundle, out_dir / "model_feature_importance.png")

    metrics = {
        "accuracy": accuracy,
        "balanced_accuracy": balanced,
        "baseline_accuracy": baseline,
        "baseline_label": majority,
        "test_rows": len(test),
        "model": bundle.info(),
        "per_class": per_class,
    }
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2),
                                          encoding="utf-8")

    rows = "\n".join(
        f"| {label} | {per_class[label]['precision']:.2f} | "
        f"{per_class[label]['recall']:.2f} | {per_class[label]['f1-score']:.2f} | "
        f"{int(per_class[label]['support'])} |"
        for label in labels
    )
    importance_md = ("![Feature Importance](model_feature_importance.png)"
                     if has_importance else "Für dieses Modell nicht verfügbar.")
    text = f"""# Kageken - Modell-Evaluation

Modell: **{bundle.model_type}**, trainiert {bundle.trained_at} auf {bundle.train_rows}
(ausbalancierten) Zeilen, Spielversion {bundle.game_version}.
Testdaten: {len(test)} Zeilen aus Matches, die im Training **nicht** vorkamen.

## Kennzahlen
| Kennzahl | Wert |
|---|---|
| Accuracy | {accuracy:.1%} |
| Balanced Accuracy (Mittel der Recalls) | {balanced:.1%} |
| Baseline: immer `{majority}` | {baseline:.1%} |
| Zufall bei {len(labels)} Aktionen | {1 / len(labels):.1%} |

Die *Balanced Accuracy* ist hier aussagekräftiger als die Accuracy, weil
manche Aktionen (z. B. Laufen) viel häufiger vorkommen als andere.

## Je Aktion
| Aktion | Precision | Recall | F1 | Anzahl |
|---|---|---|---|---|
{rows}

![F1 je Aktion](f1_per_class.png)

## Confusion Matrix
Zeilen: echte Aktion, Spalten: vorhergesagte Aktion (Anteile je Zeile).

![Confusion Matrix](confusion_matrix.png)

## Feature Importance
{importance_md}

## Einordnung
Spieler handeln nicht deterministisch: In derselben Situation wird mal
geblockt, mal angegriffen. Eine perfekte Vorhersage ist daher nicht möglich.
Im Spiel wählt die KI ihre Aktion deshalb zufällig gemäß den vorhergesagten
Wahrscheinlichkeiten - so übernimmt sie die *Mischung* der Aktionen des
Spielers und nicht nur seine häufigste Gewohnheit.
"""
    report_path = out_dir / "evaluation_report.md"
    report_path.write_text(text, encoding="utf-8")
    return EvaluationResult(accuracy, balanced, baseline, majority, labels, cm,
                            per_class, len(test), report_path)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Evaluate the Kageken AI model")
    parser.parse_args(argv)
    r = evaluate()
    print(f"Accuracy: {r.accuracy:.1%}  Balanced Accuracy: {r.balanced_accuracy:.1%}  "
          f"Baseline ({r.baseline_label}): {r.baseline_accuracy:.1%}")
    print(f"Bericht: {r.report_path}")


if __name__ == "__main__":
    main()
