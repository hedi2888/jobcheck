"""Contrôle qualité du RAG pour la CI (séance 6) : échoue si la dernière évaluation est sous les seuils.

La CI GitHub n'a ni PostgreSQL rempli ni Ollama : elle ne peut pas relancer l'évaluation.
On évalue donc en local (python -m scripts.evaluate_rag), on commite data/eval/results.json,
et la CI vérifie ici que les résultats commités respectent les objectifs du projet.
Une modification qui fait baisser la qualité ne peut plus être fusionnée sans qu'on le voie.

Usage :
    python -m scripts.check_quality
    python -m scripts.check_quality --results chemin/vers/results.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from scripts.evaluate_rag import FAITHFULNESS_TARGET, RESULTS

# (clé du résumé, libellé, seuil, sens) : ">=" le résultat doit atteindre le seuil, "<=" ne pas le dépasser
THRESHOLDS: tuple[tuple[str, str, float, str], ...] = (
    ("faithfulness", "Fidélité Ragas", FAITHFULNESS_TARGET, ">="),
    ("recall", "Rappel sur les fraudes", 0.85, ">="),
    ("precision", "Précision des alertes", 0.70, ">="),
    ("invalid_citations", "Explications avec citation inventée", 0, "<="),
    ("llm_errors", "Échecs du LLM", 0, "<="),
)
MIN_CASES = 10


def check(summary: dict) -> list[str]:
    """Liste des objectifs non atteints (vide si tout est bon)."""
    failures = []
    if summary.get("cases", 0) < MIN_CASES:
        failures.append(f"Trop peu de cas évalués : {summary.get('cases', 0)} (minimum {MIN_CASES})")
    for key, label, threshold, direction in THRESHOLDS:
        value = summary.get(key)
        if value is None:
            failures.append(f"{label} : non mesurée")
        elif (direction == ">=" and value < threshold) or (direction == "<=" and value > threshold):
            failures.append(f"{label} : {value:.3f} (objectif {direction} {threshold})")
    return failures


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args()

    if not args.results.exists():
        raise SystemExit(f"{args.results} introuvable : lancez python -m scripts.evaluate_rag puis commitez-le.")
    summary = json.loads(args.results.read_text(encoding="utf-8"))["summary"]

    for key, label, _, _ in THRESHOLDS:
        print(f"  {label:<40} {summary.get(key)}")
    failures = check(summary)
    if failures:
        print("\nQualité insuffisante :")
        for failure in failures:
            print(f"  ✗ {failure}")
        raise SystemExit(1)
    print(f"\n✓ Qualité du RAG conforme ({summary['cases']} cas évalués).")


if __name__ == "__main__":
    main()
