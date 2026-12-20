"""Analyse complète d'une offre en ligne de commande, avec l'explication affichée en direct.

Usage :
    python -m scripts.analyze "Work from home, earn 5000 dollars a week, pay a registration fee..."
    python -m scripts.analyze --file mon_offre.txt
    python -m scripts.analyze --job-id 12345          # une offre du jeu de test (étiquette connue)
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from typing import Any

import pandas as pd

from ai_service.app.services.rag_engine import query_rag

ROOT = Path(__file__).resolve().parents[1]
TEST_CSV = ROOT / "data" / "processed" / "offers_test.csv"
LEVEL_DISPLAY = {"faible": "FAIBLE", "moyen": "MOYEN", "eleve": "ÉLEVÉ"}


def load_text(args: argparse.Namespace) -> tuple[str, str | None]:
    if args.file:
        return Path(args.file).read_text(encoding="utf-8"), None
    if args.job_id is not None:
        test = pd.read_csv(TEST_CSV)
        row = test[test["job_id"] == args.job_id]
        if row.empty:
            raise SystemExit(f"Offre {args.job_id} absente du jeu de test.")
        truth = "FRAUDULEUSE" if int(row.iloc[0]["fraudulent"]) else "légitime"
        return str(row.iloc[0]["document"]), truth
    if args.text:
        return args.text, None
    raise SystemExit("Donnez un texte, --file ou --job-id.")


async def run(text: str) -> None:
    async for event in query_rag(text):
        kind = event["type"]
        data: Any = event.get("data")
        if kind == "sources":
            print("\nOffres similaires :")
            for s in data:
                label = "FRAUDE  " if s["fraudulent"] else "légitime"
                print(f"  [{s['rank']}] {label} offre {s['job_id']} — {s['excerpt'][:90]}...")
        elif kind == "verdict":
            print(f"\nNiveau de risque : {LEVEL_DISPLAY[data['risk_level']]} (score {data['risk_score']:.2f})")
            for s in data["signals"]:
                print(f"  ! {s['label']} — « {s['evidence']} »")
            print("\nExplication :")
        elif kind == "token":
            print(data, end="", flush=True)
        elif kind == "error":
            print(f"\n[!] {data}")
        elif kind == "metadata":
            print("\n\nMesures :")
            print(f"  recherche {data['retrieval_ms']} ms · score {data['scoring_ms']} ms · LLM {data['llm_ms']} ms")
            print(f"  premier mot (TTFT) {data['ttft_ms']} ms · total {data['total_ms']} ms · modèle {data['model']}")
            if data["invalid_citations"]:
                print(f"  [!] citations inventées : {data['invalid_citations']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("text", nargs="?", help="texte de l'offre")
    parser.add_argument("--file", help="fichier texte contenant l'offre")
    parser.add_argument("--job-id", type=int, help="identifiant d'une offre du jeu de test")
    args = parser.parse_args()

    text, truth = load_text(args)
    if truth:
        print(f"Étiquette réelle (non utilisée par l'analyse) : {truth}")
    asyncio.run(run(text))


if __name__ == "__main__":
    main()
