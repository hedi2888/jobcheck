"""Construit le golden dataset de la séance 3 : 15 cas avec le verdict attendu.

- 12 offres tirées du jeu de test (6 frauduleuses + 6 légitimes), jamais indexées ;
- 3 offres écrites à la main pour les cas limites (arnaque en français, arnaque bien rédigée,
  offre légitime courte).

Le fichier produit, data/eval/golden_dataset.json, est commité : tout le monde évalue sur les mêmes cas.

Usage :
    python -m scripts.build_golden_dataset
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TEST_CSV = ROOT / "data" / "processed" / "offers_test.csv"
GOLDEN = ROOT / "data" / "eval" / "golden_dataset.json"

HANDCRAFTED = [
    {
        "id": "manuel-01",
        "expected_fraud": True,
        "note": "Arnaque en français : frais de dossier et WhatsApp",
        "text": (
            "Recrutement urgent : agent de saisie à domicile, 1500 dinars par mois sans expérience. "
            "Envoyez une copie de votre CIN et payez 50 dinars de frais de dossier pour réserver votre place. "
            "Contact uniquement par WhatsApp. Places limitées, répondez aujourd'hui."
        ),
    },
    {
        "id": "manuel-02",
        "expected_fraud": True,
        "note": "Arnaque bien rédigée : pas de mot-clé évident, demande de virement pour du matériel",
        "text": (
            "Remote Customer Support Representative. Our international company is expanding and we are "
            "looking for motivated people to answer customer emails from home. Full training is provided. "
            "Before your first day, you will receive a check to purchase your home office equipment from our "
            "approved vendor; please deposit it and send the remaining balance by wire transfer to the vendor. "
            "Weekly pay, flexible hours."
        ),
    },
    {
        "id": "manuel-03",
        "expected_fraud": False,
        "note": "Offre légitime courte : ne doit pas être classée suspecte pour sa seule longueur",
        "text": (
            "Junior Accountant, Tunis. Our audit firm is hiring a junior accountant to prepare monthly "
            "financial statements and support the annual audit. Degree in accounting required, "
            "1 to 2 years of experience. Permanent contract, office based."
        ),
    },
]


def sample_test_offers(test: pd.DataFrame, per_class: int, seed: int) -> list[dict]:
    cases = []
    for label in (1, 0):
        rows = test[test["fraudulent"] == label].sample(n=per_class, random_state=seed)
        for r in rows.itertuples():
            cases.append(
                {
                    "id": f"test-{int(r.job_id)}",
                    "job_id": int(r.job_id),
                    "expected_fraud": bool(label),
                    "note": "Offre du jeu de test (étiquette Kaggle)",
                    "text": str(r.document),
                }
            )
    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--per-class", type=int, default=6)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    if not TEST_CSV.exists():
        raise SystemExit("Lancez d'abord : python scripts/prepare_data.py")
    cases = sample_test_offers(pd.read_csv(TEST_CSV), args.per_class, args.seed) + HANDCRAFTED
    GOLDEN.parent.mkdir(parents=True, exist_ok=True)
    GOLDEN.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
    n_fraud = sum(c["expected_fraud"] for c in cases)
    print(f"{len(cases)} cas écrits dans {GOLDEN.relative_to(ROOT)} ({n_fraud} frauduleux)")


if __name__ == "__main__":
    main()
