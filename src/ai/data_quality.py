"""Data quality assessment and cleaning of recorded fight data.

CRISP-DM phases *Data Understanding* and *Data Preparation* (cleaning part).

Quality dimensions checked
--------------------------
* **Completeness**   - missing values per column
* **Validity**       - plausible value ranges (HP 0..max, distance >= 0, ...)
* **Consistency**    - same columns, formats and data types in every file
* **Uniqueness**     - duplicate rows / duplicate samples
* **Timeliness**     - only data of the current game version is used
* **Relevance**      - feature importance of the model features
* **Class balance**  - distribution of the recorded actions

Usage (from the project folder)::

    python -m src.ai.data_quality

reads every CSV in ``data/raw``, writes the cleaned data to
``data/processed/cleaned.csv`` and the report (Markdown + PNG charts,
before/after) to ``reports/data_quality/``.
"""

from __future__ import annotations

import argparse
import csv
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # render to files, no window needed
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from src.ai.data_logger import CSV_COLUMNS, LABEL_COLUMN, RAW_DIR  # noqa: E402
from src.ai.features import MODEL_FEATURES  # noqa: E402
from src.controllers.actions import Action  # noqa: E402
from src.game import settings  # noqa: E402

PROCESSED_DIR: Path = settings.DATA_DIR / "processed"
CLEANED_FILE: Path = PROCESSED_DIR / "cleaned.csv"
REPORT_DIR: Path = settings.REPORTS_DIR / "data_quality"

BOOL_COLUMNS: list[str] = [
    "own_in_air", "opp_in_air", "opp_attacking", "opp_blocking",
    "opp_stunned", "projectile_incoming",
]
NUMERIC_COLUMNS: list[str] = [
    "round", "frame", "player_slot", "distance", "height_diff", "own_hp",
    "own_max_hp", "opp_hp", "opp_max_hp", "own_special_cooldown",
    "opp_special_cooldown", "projectile_distance", "wall_behind",
]
TEXT_COLUMNS: list[str] = [
    "match_id", "game_version", "mode", "character", "opponent_character",
    LABEL_COLUMN,
]
# Values that must be present for a row to be usable for training.
REQUIRED_COLUMNS: list[str] = [
    "match_id", "game_version", "player_slot", "distance", "height_diff",
    "own_hp", "own_max_hp", "opp_hp", "opp_max_hp", *BOOL_COLUMNS,
    "own_special_cooldown", "opp_special_cooldown", "projectile_distance",
    "wall_behind", LABEL_COLUMN,
]
# A sample is identified by match, round, frame and player.
SAMPLE_KEY: list[str] = ["match_id", "round", "frame", "player_slot"]

VALID_ACTIONS: set[str] = {a.value for a in Action}
TRUE_STRINGS = {"true", "1", "1.0", "yes", "ja", "wahr"}
FALSE_STRINGS = {"false", "0", "0.0", "no", "nein", "falsch"}
MAX_COOLDOWN = 10.0
MIN_ROWS_FOR_IMPORTANCE = 50

# Chart styling (validated reference palette, see dataviz guidelines).
COLOR_BEFORE = "#257de0"
COLOR_AFTER = "#f47230"
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#666666"
GRID_COLOR = "#e6e6e6"


# =============================================================================
# Loading
# =============================================================================
@dataclass
class LoadInfo:
    """What happened while reading the raw files."""

    files: list[str] = field(default_factory=list)
    bad_lines: int = 0                         # wrong number of fields
    unexpected_columns: dict[str, list[str]] = field(default_factory=dict)
    missing_columns: dict[str, list[str]] = field(default_factory=dict)


def load_raw(sources: Path | Sequence[Path] = RAW_DIR) -> tuple[pd.DataFrame, LoadInfo]:
    """Read all raw CSV files as *strings* (types are checked later).

    Args:
        sources: A directory (all ``*.csv`` inside) or a list of files.
    """
    if isinstance(sources, Path):
        files = sorted(sources.glob("*.csv")) if sources.is_dir() else [sources]
    else:
        files = list(sources)

    info = LoadInfo()
    frames: list[pd.DataFrame] = []
    for path in files:
        bad: list[list[str]] = []

        def on_bad(line: list[str], _bad: list[list[str]] = bad) -> None:
            _bad.append(line)  # skip line but count it

        df = pd.read_csv(path, dtype=str, keep_default_na=False,
                         on_bad_lines=on_bad, engine="python")
        info.files.append(path.name)
        info.bad_lines += len(bad)
        extra = [c for c in df.columns if c not in CSV_COLUMNS]
        missing = [c for c in CSV_COLUMNS if c not in df.columns]
        if extra:
            info.unexpected_columns[path.name] = extra
        if missing:
            info.missing_columns[path.name] = missing
        df["source_file"] = path.name
        frames.append(df)

    if not frames:
        return pd.DataFrame(columns=[*CSV_COLUMNS, "source_file"]), info
    data = pd.concat(frames, ignore_index=True, sort=False)
    # Empty strings mean "missing".
    data = data.replace({"": pd.NA})
    return data, info


# =============================================================================
# Normalisation (consistency)
# =============================================================================
@dataclass
class NormalizationResult:
    data: pd.DataFrame
    corrected_cells: int           # values rewritten into the standard format
    type_errors: dict[str, int]    # values that could not be parsed per column


def _parse_bool(value: object) -> object:
    if value is None or value is pd.NA or (isinstance(value, float) and pd.isna(value)):
        return pd.NA
    text = str(value).strip().lower()
    if text in TRUE_STRINGS:
        return True
    if text in FALSE_STRINGS:
        return False
    return pd.NA


def normalize(raw: pd.DataFrame) -> NormalizationResult:
    """Bring all columns into one consistent format and data type.

    * unexpected columns are dropped, missing expected columns are added empty
    * text is stripped; actions are lower-case with ``_`` separators
    * booleans accept ``True/true/1/yes`` etc. and become real bools
    * numbers are parsed; unparsable values become missing (and are counted)
    """
    df = raw.copy()
    for column in CSV_COLUMNS:
        if column not in df.columns:
            df[column] = pd.NA
    keep = [*CSV_COLUMNS, *(["source_file"] if "source_file" in df.columns else [])]
    df = df[keep]

    corrected = 0
    type_errors: dict[str, int] = {}

    for column in TEXT_COLUMNS + ["timestamp"]:
        original = df[column]
        cleaned = original.astype("string").str.strip()
        if column == LABEL_COLUMN:
            cleaned = cleaned.str.lower().str.replace(r"[\s\-]+", "_", regex=True)
        changed = original.notna() & (original.astype("string") != cleaned)
        corrected += int(changed.sum())
        df[column] = cleaned.replace({"": pd.NA})  # whitespace-only = missing

    for column in BOOL_COLUMNS:
        original = df[column]
        parsed = original.map(_parse_bool)
        failed = original.notna() & parsed.isna()
        type_errors[column] = int(failed.sum())
        canonical = original.astype("string").str.strip().isin(["True", "False"])
        corrected += int((original.notna() & ~failed & ~canonical).sum())
        df[column] = parsed.astype("boolean")

    for column in NUMERIC_COLUMNS:
        original = df[column]
        parsed = pd.to_numeric(original, errors="coerce")
        failed = original.notna() & parsed.isna()
        type_errors[column] = int(failed.sum())
        df[column] = parsed.astype("Float64")

    ts_original = df["timestamp"]
    df["timestamp"] = pd.to_datetime(ts_original, errors="coerce", format="ISO8601")
    type_errors["timestamp"] = int((ts_original.notna() & df["timestamp"].isna()).sum())

    return NormalizationResult(df, corrected, type_errors)


# =============================================================================
# Validity rules
# =============================================================================
def _between(series: pd.Series, low: float, high: float) -> pd.Series:
    return (series >= low) & (series <= high)


# rule name -> function returning True for VALID rows (missing values are
# handled by completeness, so they count as valid here).
VALIDITY_RULES: dict[str, Callable[[pd.DataFrame], pd.Series]] = {
    "own_hp in 0..own_max_hp": lambda d: _between(d.own_hp, 0, d.own_max_hp),
    "opp_hp in 0..opp_max_hp": lambda d: _between(d.opp_hp, 0, d.opp_max_hp),
    "max_hp > 0": lambda d: (d.own_max_hp > 0) & (d.opp_max_hp > 0),
    "distance in 0..screen width": lambda d: _between(d.distance, 0, settings.SCREEN_WIDTH),
    "abs(height_diff) <= screen height": lambda d: d.height_diff.abs() <= settings.SCREEN_HEIGHT,
    "cooldowns in 0..10 s": lambda d: _between(d.own_special_cooldown, 0, MAX_COOLDOWN)
    & _between(d.opp_special_cooldown, 0, MAX_COOLDOWN),
    "projectile_distance in 0..screen width": lambda d: _between(
        d.projectile_distance, 0, settings.SCREEN_WIDTH),
    "wall_behind in 0..screen width": lambda d: _between(d.wall_behind, 0, settings.SCREEN_WIDTH),
    "player_slot in {1, 2}": lambda d: d.player_slot.isna() | d.player_slot.isin([1, 2]),
    "round >= 1": lambda d: d["round"] >= 1,
    "action is known": lambda d: d[LABEL_COLUMN].isna()
    | d[LABEL_COLUMN].isin(VALID_ACTIONS),
}


def validity_violations(df: pd.DataFrame) -> dict[str, pd.Series]:
    """Boolean masks (True = violation) per validity rule."""
    result: dict[str, pd.Series] = {}
    for name, rule in VALIDITY_RULES.items():
        valid = rule(df).fillna(True).astype(bool)
        result[name] = ~valid
    return result


# =============================================================================
# Assessment
# =============================================================================
@dataclass
class QualityAssessment:
    """All quality metrics of one data set."""

    rows: int
    missing_per_column: dict[str, int]
    rows_with_missing_required: int
    type_errors: dict[str, int]
    violations_per_rule: dict[str, int]
    rows_with_violations: int
    exact_duplicates: int
    key_duplicates: int
    version_counts: dict[str, int]
    outdated_rows: int
    class_counts: dict[str, int]
    feature_importance: dict[str, float] | None
    importance_note: str = ""

    @property
    def missing_cells(self) -> int:
        return sum(self.missing_per_column.values())

    @property
    def imbalance_ratio(self) -> float:
        counts = [c for c in self.class_counts.values() if c > 0]
        return max(counts) / min(counts) if counts else 0.0

    @property
    def majority_share(self) -> float:
        total = sum(self.class_counts.values())
        return max(self.class_counts.values()) / total if total else 0.0


def compute_feature_importance(df: pd.DataFrame) -> tuple[dict[str, float] | None, str]:
    """Random-forest feature importance of :data:`MODEL_FEATURES` for the action."""
    from sklearn.ensemble import RandomForestClassifier

    from src.ai.data_preparation import build_features  # avoid import cycle

    usable = df.dropna(subset=REQUIRED_COLUMNS)
    usable = usable[usable[LABEL_COLUMN].isin(VALID_ACTIONS)]
    if len(usable) < MIN_ROWS_FOR_IMPORTANCE:
        return None, f"zu wenige Zeilen ({len(usable)} < {MIN_ROWS_FOR_IMPORTANCE})"
    if usable[LABEL_COLUMN].nunique() < 2:
        return None, "nur eine Aktionsklasse vorhanden"
    features = build_features(usable)
    model = RandomForestClassifier(n_estimators=80, max_depth=10, random_state=0,
                                   n_jobs=-1)
    model.fit(features, usable[LABEL_COLUMN].astype(str))
    importance = dict(zip(MODEL_FEATURES, model.feature_importances_.round(4), strict=True))
    return dict(sorted(importance.items(), key=lambda kv: -kv[1])), ""


def assess(df: pd.DataFrame, type_errors: dict[str, int] | None = None,
           with_importance: bool = True) -> QualityAssessment:
    """Compute every quality metric for a *normalised* data frame."""
    columns = [c for c in CSV_COLUMNS if c in df.columns]
    missing = {c: int(df[c].isna().sum()) for c in columns}
    missing_required = int(df[REQUIRED_COLUMNS].isna().any(axis=1).sum())

    violations = validity_violations(df)
    any_violation = pd.concat(violations.values(), axis=1).any(axis=1) \
        if violations else pd.Series(False, index=df.index)

    compare = df.drop(columns=["timestamp", "source_file"], errors="ignore")
    exact_dupes = int(compare.duplicated().sum())
    key_dupes = int(df.dropna(subset=SAMPLE_KEY).duplicated(subset=SAMPLE_KEY).sum())

    versions = df["game_version"].fillna("<fehlt>").value_counts()
    outdated = int((df["game_version"].fillna("") != settings.GAME_VERSION).sum())

    labels = df[LABEL_COLUMN].dropna()
    classes = labels.value_counts().to_dict()

    importance, note = (None, "nicht berechnet")
    if with_importance:
        importance, note = compute_feature_importance(df)

    return QualityAssessment(
        rows=len(df),
        missing_per_column=missing,
        rows_with_missing_required=missing_required,
        type_errors=dict(type_errors or {}),
        violations_per_rule={k: int(v.sum()) for k, v in violations.items()},
        rows_with_violations=int(any_violation.sum()),
        exact_duplicates=exact_dupes,
        key_duplicates=key_dupes,
        version_counts={str(k): int(v) for k, v in versions.items()},
        outdated_rows=outdated,
        class_counts={str(k): int(v) for k, v in classes.items()},
        feature_importance=importance,
        importance_note=note,
    )


# =============================================================================
# Cleaning
# =============================================================================
@dataclass
class CleaningStep:
    """One logged cleaning step."""

    dimension: str
    description: str
    rows_before: int
    rows_after: int
    corrected: int = 0

    @property
    def removed(self) -> int:
        return self.rows_before - self.rows_after


@dataclass
class CleaningLog:
    steps: list[CleaningStep] = field(default_factory=list)

    def add(self, dimension: str, description: str, before: int, after: int,
            corrected: int = 0) -> None:
        self.steps.append(CleaningStep(dimension, description, before, after, corrected))

    @property
    def total_removed(self) -> int:
        return sum(s.removed for s in self.steps)

    @property
    def total_corrected(self) -> int:
        return sum(s.corrected for s in self.steps)


@dataclass
class CleaningResult:
    data: pd.DataFrame
    log: CleaningLog
    normalized_raw: pd.DataFrame
    type_errors: dict[str, int]


def clean(raw: pd.DataFrame, current_version: str = settings.GAME_VERSION) -> CleaningResult:
    """Clean raw (string) data and log every step."""
    log = CleaningLog()
    n0 = len(raw)

    # 1. Consistency: same columns, formats and types.
    norm = normalize(raw)
    df = norm.data
    log.add("Consistency", "Spalten vereinheitlicht, Text/Bool/Zahlen in "
            "einheitliches Format gebracht", n0, len(df), norm.corrected_cells)
    normalized_raw = df.copy()

    # 2. Timeliness: only the current game version.
    before = len(df)
    df = df[df["game_version"] == current_version]
    log.add("Timeliness", f"Zeilen anderer Spielversionen entfernt "
            f"(aktuell: {current_version})", before, len(df))

    # 3. Completeness: required values must be present.
    before = len(df)
    df = df.dropna(subset=REQUIRED_COLUMNS)
    log.add("Completeness", "Zeilen mit fehlenden Pflichtwerten entfernt",
            before, len(df))

    # 4. Validity (correctable): clip small range errors.
    df = df.copy()
    corrected = 0
    for hp, max_hp in (("own_hp", "own_max_hp"), ("opp_hp", "opp_max_hp")):
        too_high = df[hp] > df[max_hp]
        too_low = df[hp] < 0
        corrected += int(too_high.sum() + too_low.sum())
        df.loc[too_high, hp] = df.loc[too_high, max_hp]
        df.loc[too_low, hp] = 0
    for column in ("own_special_cooldown", "opp_special_cooldown"):
        negative = df[column] < 0
        corrected += int(negative.sum())
        df.loc[negative, column] = 0
    log.add("Validity", "HP auf 0..max und negative Cooldowns auf 0 begrenzt",
            len(df), len(df), corrected)

    # 5. Validity (not correctable): remove implausible rows.
    before = len(df)
    violations = validity_violations(df)
    if violations:
        bad = pd.concat(violations.values(), axis=1).any(axis=1)
        df = df[~bad]
    log.add("Validity", "Zeilen mit unplausiblen Werten entfernt "
            "(z. B. Abstand < 0, unbekannte Aktion)", before, len(df))

    # 6. Uniqueness: one row per sample.
    before = len(df)
    df = df.drop_duplicates(subset=SAMPLE_KEY, keep="first")
    log.add("Uniqueness", "Doppelte Samples entfernt (gleiche Match-ID, Runde, "
            "Frame, Spieler)", before, len(df))

    df = df.reset_index(drop=True)
    return CleaningResult(df, log, normalized_raw, norm.type_errors)


# =============================================================================
# Charts
# =============================================================================
def _style_axes(ax: plt.Axes, title: str, xlabel: str = "", ylabel: str = "") -> None:
    ax.set_title(title, loc="left", fontsize=12, color=TEXT_PRIMARY, pad=12)
    ax.set_xlabel(xlabel, color=TEXT_SECONDARY)
    ax.set_ylabel(ylabel, color=TEXT_SECONDARY)
    ax.tick_params(colors=TEXT_SECONDARY, labelsize=9, length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID_COLOR)
    ax.grid(axis="x", color=GRID_COLOR, linewidth=0.8)
    ax.set_axisbelow(True)


def _paired_barh(path: Path, title: str, labels: list[str], before: list[float],
                 after: list[float], xlabel: str) -> None:
    """Horizontal grouped bars: before vs after cleaning."""
    height = max(2.6, 0.42 * len(labels) + 1.4)
    fig, ax = plt.subplots(figsize=(8.5, height), dpi=120)
    y = range(len(labels))
    bar = 0.38
    ax.barh([i - bar / 2 - 0.01 for i in y], before, height=bar,
            color=COLOR_BEFORE, label="Vorher")
    ax.barh([i + bar / 2 + 0.01 for i in y], after, height=bar,
            color=COLOR_AFTER, label="Nachher")
    ax.set_yticks(list(y), labels)
    ax.invert_yaxis()
    _style_axes(ax, title, xlabel)
    ax.legend(frameon=False, loc="lower right", bbox_to_anchor=(1.0, 1.0),
              ncol=2, fontsize=9)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_missing(before: QualityAssessment, after: QualityAssessment, path: Path) -> None:
    columns = [c for c, v in before.missing_per_column.items() if v > 0] or ["(keine)"]
    _paired_barh(path, "Completeness: fehlende Werte je Spalte", columns,
                 [before.missing_per_column.get(c, 0) for c in columns],
                 [after.missing_per_column.get(c, 0) for c in columns],
                 "Anzahl fehlender Werte")


def plot_validity(before: QualityAssessment, after: QualityAssessment, path: Path) -> None:
    rules = list(before.violations_per_rule)
    _paired_barh(path, "Validity: Regelverletzungen", rules,
                 [before.violations_per_rule[r] for r in rules],
                 [after.violations_per_rule.get(r, 0) for r in rules],
                 "Anzahl Zeilen")


def plot_class_balance(before: QualityAssessment, after: QualityAssessment,
                       path: Path) -> None:
    classes = sorted(set(before.class_counts) | set(after.class_counts),
                     key=lambda c: -before.class_counts.get(c, 0))
    total_b = sum(before.class_counts.values()) or 1
    total_a = sum(after.class_counts.values()) or 1
    _paired_barh(path, "Class balance: Anteil je Aktion", classes,
                 [100 * before.class_counts.get(c, 0) / total_b for c in classes],
                 [100 * after.class_counts.get(c, 0) / total_a for c in classes],
                 "Anteil in %")


def plot_feature_importance(assessment: QualityAssessment, path: Path) -> None:
    importance = assessment.feature_importance or {}
    names = list(importance)
    values = [importance[n] for n in names]
    fig, ax = plt.subplots(figsize=(8.5, max(2.6, 0.36 * len(names) + 1.2)), dpi=120)
    ax.barh(names, values, color=COLOR_BEFORE, height=0.6)
    ax.invert_yaxis()
    _style_axes(ax, "Relevance: Feature Importance (Random Forest, bereinigte Daten)",
                "Wichtigkeit")
    for i, value in enumerate(values[:3]):  # label only the top 3
        ax.text(value, i, f" {value:.2f}", va="center", fontsize=9, color=TEXT_PRIMARY)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


# =============================================================================
# Report
# =============================================================================
def _md_table(header: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    lines = ["| " + " | ".join(header) + " |",
             "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def build_report(info: LoadInfo, before: QualityAssessment, after: QualityAssessment,
                 log: CleaningLog, images: dict[str, str]) -> str:
    """Create the Markdown report text."""
    def pct(part: int, whole: int) -> str:
        return f"{100 * part / whole:.1f} %" if whole else "-"

    summary = _md_table(
        ["Kennzahl", "Vorher", "Nachher"],
        [
            ["Zeilen", before.rows, after.rows],
            ["Fehlende Werte (Zellen)", before.missing_cells, after.missing_cells],
            ["Zeilen mit fehlenden Pflichtwerten", before.rows_with_missing_required,
             after.rows_with_missing_required],
            ["Zeilen mit Regelverletzungen", before.rows_with_violations,
             after.rows_with_violations],
            ["Exakte Duplikate", before.exact_duplicates, after.exact_duplicates],
            ["Doppelte Samples (Schlüssel)", before.key_duplicates, after.key_duplicates],
            ["Zeilen alter Spielversionen", before.outdated_rows, after.outdated_rows],
            ["Aktionsklassen", len(before.class_counts), len(after.class_counts)],
            ["Imbalance-Ratio (größte/kleinste Klasse)",
             f"{before.imbalance_ratio:.1f}", f"{after.imbalance_ratio:.1f}"],
        ],
    )

    type_rows = [[c, n] for c, n in before.type_errors.items() if n > 0]
    consistency = [
        f"- Gelesene Dateien: {len(info.files)} ({', '.join(info.files) or '-'})",
        f"- Zeilen mit falscher Feldanzahl (übersprungen): {info.bad_lines}",
    ]
    for name, cols in info.unexpected_columns.items():
        consistency.append(f"- `{name}`: unerwartete Spalten {cols} (entfernt)")
    for name, cols in info.missing_columns.items():
        consistency.append(f"- `{name}`: fehlende Spalten {cols}")
    consistency.append(
        "- Nicht lesbare Werte (falscher Datentyp, wurden zu fehlenden Werten):"
    )
    consistency.append(_md_table(["Spalte", "Anzahl"], type_rows) if type_rows
                       else "  keine")

    log_table = _md_table(
        ["Dimension", "Schritt", "Zeilen vorher", "entfernt", "korrigiert",
         "Zeilen nachher"],
        [[s.dimension, s.description, s.rows_before, s.removed, s.corrected,
          s.rows_after] for s in log.steps],
    )

    versions = _md_table(["Spielversion", "Zeilen"],
                         sorted(before.version_counts.items()))

    total_after = sum(after.class_counts.values())
    classes = _md_table(
        ["Aktion", "Vorher", "Nachher", "Anteil nachher"],
        [[c, before.class_counts.get(c, 0), after.class_counts.get(c, 0),
          pct(after.class_counts.get(c, 0), total_after)]
         for c in sorted(set(before.class_counts) | set(after.class_counts),
                         key=lambda c: -after.class_counts.get(c, 0))],
    )

    if after.feature_importance:
        relevance = _md_table(["Feature", "Wichtigkeit"],
                              [[k, f"{v:.3f}"] for k, v in after.feature_importance.items()])
        weak = [k for k, v in after.feature_importance.items() if v < 0.01]
        relevance += "\n\nFeatures mit Wichtigkeit < 0.01: " + (", ".join(weak) or "keine")
        relevance += f"\n\n![Feature Importance]({images['importance']})"
    else:
        relevance = f"Nicht berechnet: {after.importance_note}."

    recommendations: list[str] = []
    if after.rows < 2000:
        recommendations.append("Mehr Kämpfe aufzeichnen (Ziel: mehrere tausend Zeilen).")
    if after.imbalance_ratio > 5:
        recommendations.append(
            "Starke Klassen-Unbalance: beim Training ausbalancieren "
            "(Undersampling / class_weight) - siehe `data_preparation`.")
    if len(after.class_counts) < len(VALID_ACTIONS):
        missing_cls = sorted(VALID_ACTIONS - set(after.class_counts))
        recommendations.append(f"Aktionen ohne Beispiele: {', '.join(missing_cls)}.")
    if not recommendations:
        recommendations.append("Keine - Datenbasis ist für das Training geeignet.")

    return "\n".join([
        "# Kageken - Datenqualitätsbericht",
        "",
        f"Spielversion (aktuell): **{settings.GAME_VERSION}**  ",
        f"Entfernte Zeilen gesamt: **{log.total_removed}** von {before.rows} "
        f"({pct(log.total_removed, before.rows)}), korrigierte Werte: "
        f"**{log.total_corrected}**",
        "",
        "## Übersicht vorher / nachher",
        summary,
        "",
        "## Bereinigungsprotokoll",
        log_table,
        "",
        "## Completeness (Vollständigkeit)",
        "Fehlende Werte je Spalte. Zeilen ohne Pflichtwerte werden entfernt.",
        "",
        f"![Fehlende Werte]({images['missing']})",
        "",
        "## Accuracy / Validity (Plausibilität)",
        _md_table(["Regel", "Verletzungen vorher", "nachher"],
                  [[r, before.violations_per_rule[r], after.violations_per_rule.get(r, 0)]
                   for r in before.violations_per_rule]),
        "",
        f"![Regelverletzungen]({images['validity']})",
        "",
        "## Consistency (Einheitlichkeit)",
        *consistency,
        "",
        "## Uniqueness (Eindeutigkeit)",
        f"- Exakte Duplikate (ohne Zeitstempel): {before.exact_duplicates} → "
        f"{after.exact_duplicates}",
        f"- Doppelte Samples (gleiche {', '.join(SAMPLE_KEY)}): "
        f"{before.key_duplicates} → {after.key_duplicates}",
        "",
        "## Timeliness (Aktualität)",
        "Nur Daten der aktuellen Spielversion werden verwendet, da sich Werte "
        "(Schaden, Tempo, Spezialattacken) zwischen Versionen ändern können.",
        "",
        versions,
        "",
        "## Relevance (Relevanz)",
        relevance,
        "",
        "## Class balance (Verteilung der Aktionen)",
        classes,
        "",
        f"![Klassenverteilung]({images['balance']})",
        "",
        "## Empfehlungen",
        *[f"- {r}" for r in recommendations],
        "",
    ])


@dataclass
class QualityRun:
    """Everything produced by :func:`run_quality_check`."""

    cleaned: pd.DataFrame
    before: QualityAssessment
    after: QualityAssessment
    log: CleaningLog
    report_path: Path


def run_quality_check(raw_sources: Path | Sequence[Path] = RAW_DIR,
                      report_dir: Path = REPORT_DIR,
                      cleaned_file: Path | None = CLEANED_FILE) -> QualityRun:
    """Load, assess, clean, re-assess and write report + cleaned CSV."""
    raw, info = load_raw(raw_sources)
    result = clean(raw)
    before = assess(result.normalized_raw, result.type_errors, with_importance=False)
    after = assess(result.data)

    report_dir.mkdir(parents=True, exist_ok=True)
    images = {
        "missing": "missing_values.png",
        "validity": "validity_violations.png",
        "balance": "class_balance.png",
        "importance": "feature_importance.png",
    }
    plot_missing(before, after, report_dir / images["missing"])
    plot_validity(before, after, report_dir / images["validity"])
    plot_class_balance(before, after, report_dir / images["balance"])
    if after.feature_importance:
        plot_feature_importance(after, report_dir / images["importance"])

    report_path = report_dir / "data_quality_report.md"
    report_path.write_text(build_report(info, before, after, result.log, images),
                           encoding="utf-8")

    if cleaned_file is not None:
        cleaned_file.parent.mkdir(parents=True, exist_ok=True)
        result.data.to_csv(cleaned_file, index=False, quoting=csv.QUOTE_MINIMAL)

    return QualityRun(result.data, before, after, result.log, report_path)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Kageken data quality check")
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--report-dir", type=Path, default=REPORT_DIR)
    parser.add_argument("--output", type=Path, default=CLEANED_FILE)
    args = parser.parse_args(argv)

    run = run_quality_check(args.raw_dir, args.report_dir, args.output)
    print(f"Zeilen: {run.before.rows} -> {run.after.rows} "
          f"(entfernt {run.log.total_removed}, korrigiert {run.log.total_corrected})")
    for step in run.log.steps:
        print(f"  [{step.dimension:12}] -{step.removed:5d} / ~{step.corrected:5d}  "
              f"{step.description}")
    print(f"Bericht: {run.report_path}")
    if args.output:
        print(f"Bereinigte Daten: {args.output}")


if __name__ == "__main__":
    main()
