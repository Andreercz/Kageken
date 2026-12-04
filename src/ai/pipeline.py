"""Run the complete AI pipeline in one go.

    quality check -> preparation -> training -> evaluation

Usage::

    python -m src.ai.pipeline [--include-sim] [--model forest|tree]
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from src.ai.data_preparation import NotEnoughDataError, prepare
from src.ai.data_quality import run_quality_check
from src.ai.evaluate import evaluate
from src.ai.train import MODEL_FILE, train


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Kageken AI pipeline")
    parser.add_argument("--include-sim", action="store_true",
                        help="also use simulated demo data (mode == sim)")
    parser.add_argument("--model", choices=["forest", "tree"], default="forest")
    args = parser.parse_args(argv)

    print("1/4 Datenqualität prüfen und bereinigen ...")
    quality = run_quality_check()
    print(f"    {quality.before.rows} -> {quality.after.rows} Zeilen, "
          f"Bericht: {quality.report_path}")

    print("2/4 Daten aufbereiten (Split nach Match, Balancing) ...")
    try:
        summary = prepare(include_sim=args.include_sim)
    except NotEnoughDataError as error:
        print(f"    Abbruch: {error}")
        return
    print(f"    Train {summary.train_rows} / Test {summary.test_rows} Zeilen "
          f"({summary.split})")

    print("3/4 Modell trainieren ...")
    bundle = train(kind=args.model)
    print(f"    {bundle.model_type} gespeichert: {MODEL_FILE}")

    print("4/4 Modell evaluieren ...")
    result = evaluate()
    print(f"    Accuracy {result.accuracy:.1%}, Balanced Accuracy "
          f"{result.balanced_accuracy:.1%}, Baseline {result.baseline_accuracy:.1%}")
    print(f"    Bericht: {result.report_path}")
    print("Fertig - das Spiel nutzt das Modell beim nächsten Kampf gegen die KI.")


if __name__ == "__main__":
    main()
