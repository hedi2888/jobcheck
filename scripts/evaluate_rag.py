"""Évaluation du pipeline RAG sur le golden dataset (séance 3).

Pour chacun des 15 cas de data/eval/golden_dataset.json, lance query_rag puis mesure :
  - le VERDICT : offre classée suspecte (score >= 0,5) ou non, comparé au verdict attendu ;
  - les citations inventées ([n] qui ne correspond à aucune offre fournie au LLM) ;
  - le TTFT et le temps total ;
  - la FIDÉLITÉ Ragas (Faithfulness) : part des affirmations de l'explication qui se déduisent
    des faits fournis au LLM (niveau de risque, signaux, extraits des offres similaires).

Résultats : docs/evaluation_rag.md (rapport) et data/eval/results.json (détail par cas).

Usage :
    python -m scripts.evaluate_rag                 # pipeline + Ragas (juge = LLM du .env)
    python -m scripts.evaluate_rag --skip-ragas    # pipeline seul, rapide
    python -m scripts.evaluate_rag --limit 3       # 3 cas pour tester
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import warnings
from datetime import date
from pathlib import Path
from typing import Any

from ai_service.app.config import get_settings
from ai_service.app.services.prompt import STANDARD_ADVICE
from ai_service.app.services.rag_engine import query_rag
from ai_service.app.services.scoring import FRAUD_THRESHOLD

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "data" / "eval" / "golden_dataset.json"
RESULTS = ROOT / "data" / "eval" / "results.json"
REPORT = ROOT / "docs" / "evaluation_rag.md"
FAITHFULNESS_TARGET = 0.85
LEVEL_LABELS = {"faible": "Faible", "moyen": "Moyen", "eleve": "Élevé"}


async def run_case(case: dict) -> dict:
    """Lance le pipeline complet sur un cas et rassemble ce que Ragas doit juger."""
    sources: list[dict] = []
    verdict: dict = {}
    meta: dict = {}
    tokens: list[str] = []
    error: str | None = None
    async for event in query_rag(case["text"]):
        kind = event["type"]
        data: Any = event.get("data")
        if kind == "sources":
            sources = data
        elif kind == "verdict":
            verdict = data
        elif kind == "token":
            tokens.append(data)
        elif kind == "error":
            error = data
        elif kind == "metadata":
            meta = data

    # Les faits exactement fournis au LLM : c'est par rapport à eux qu'on juge la fidélité.
    contexts = [f"Niveau de risque calculé : {verdict['risk_level']} (score {verdict['risk_score']:.2f} sur 1)"]
    contexts += [f"Signal d'alerte : {s['label']} (extrait : « {s['evidence']} »)" for s in verdict["signals"]]
    if not verdict["signals"]:
        contexts.append("Aucun signal d'alerte détecté.")
    contexts += [
        f"[{s['rank']}] Offre {'FRAUDULEUSE (confirmée)' if s['fraudulent'] else 'légitime'} : {s['excerpt']}"
        for s in sources
    ]
    contexts.append(f"Offre analysée : {' '.join(case['text'].split())[:1500]}")
    contexts.append(f"Conseil standard que JobCheck donne toujours au candidat : {STANDARD_ADVICE}")

    predicted = verdict["risk_score"] >= FRAUD_THRESHOLD
    return {
        "id": case["id"],
        "expected_fraud": case["expected_fraud"],
        "predicted_fraud": predicted,
        "correct": predicted == case["expected_fraud"],
        "risk_score": verdict["risk_score"],
        "risk_level": verdict["risk_level"],
        "signals": [s["code"] for s in verdict["signals"]],
        "explanation": "".join(tokens),
        "llm_error": error,
        "invalid_citations": meta.get("invalid_citations", []),
        "ttft_ms": meta.get("ttft_ms"),
        "total_ms": meta.get("total_ms"),
        "contexts": contexts,
        "note": case.get("note", ""),
    }


def ragas_faithfulness(results: list[dict], settings) -> list[float | None]:
    """Fidélité Ragas de chaque explication, jugée par le LLM du .env (ou RAGAS_LLM_*)."""
    os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")  # pas d'envoi de statistiques d'usage
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    from langchain_openai import ChatOpenAI
    from pydantic import SecretStr
    from ragas import EvaluationDataset, RunConfig, evaluate
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import Faithfulness

    judge = ChatOpenAI(
        base_url=os.environ.get("RAGAS_LLM_BASE_URL") or settings.llm_base_url,
        model=os.environ.get("RAGAS_LLM_MODEL") or settings.llm_model,
        api_key=SecretStr(os.environ.get("RAGAS_LLM_API_KEY") or settings.llm_api_key),
        temperature=0,
        # Mode JSON d'Ollama : force le juge à répondre au format attendu par Ragas
        model_kwargs={"response_format": {"type": "json_object"}},
    )
    rows = [r for r in results if r["explanation"]]
    dataset = EvaluationDataset.from_list(
        [
            {
                "user_input": "Explique au candidat le niveau de risque de cette offre d'emploi.",
                "response": r["explanation"],
                "retrieved_contexts": r["contexts"],
            }
            for r in rows
        ]
    )
    result: Any = evaluate(
        dataset,
        metrics=[Faithfulness()],
        llm=LangchainLLMWrapper(judge),
        run_config=RunConfig(timeout=600, max_workers=1, max_retries=2),
        show_progress=True,
    )
    scores = result.to_pandas()["faithfulness"].tolist()
    by_id = {r["id"]: (None if s != s else float(s)) for r, s in zip(rows, scores, strict=True)}  # NaN -> None
    return [by_id.get(r["id"]) for r in results]


def summarise(results: list[dict]) -> dict:
    tp = sum(r["predicted_fraud"] and r["expected_fraud"] for r in results)
    fp = sum(r["predicted_fraud"] and not r["expected_fraud"] for r in results)
    fn = sum(not r["predicted_fraud"] and r["expected_fraud"] for r in results)
    faith = [r["faithfulness"] for r in results if r.get("faithfulness") is not None]
    ttfts = [r["ttft_ms"] for r in results if r["ttft_ms"] is not None]
    return {
        "cases": len(results),
        "accuracy": sum(r["correct"] for r in results) / len(results),
        "recall": tp / max(tp + fn, 1),
        "precision": tp / max(tp + fp, 1),
        "invalid_citations": sum(bool(r["invalid_citations"]) for r in results),
        "llm_errors": sum(bool(r["llm_error"]) for r in results),
        "faithfulness": sum(faith) / len(faith) if faith else None,
        "faithfulness_scored": len(faith),
        "ttft_median_ms": sorted(ttfts)[len(ttfts) // 2] if ttfts else None,
    }


def write_report(results: list[dict], summary: dict, settings) -> None:
    faith = summary["faithfulness"]
    faith_txt = "non mesurée" if faith is None else f"{faith:.2f} ({summary['faithfulness_scored']} cas jugés)"
    status = "" if faith is None else (" ✅" if faith >= FAITHFULNESS_TARGET else " ❌ sous l'objectif")
    lines = [
        "# Évaluation du pipeline RAG (séance 3)",
        "",
        f"Date : {date.today().isoformat()} · Mode : `{settings.rag_mode}` · LLM : `{settings.llm_model}` · "
        f"{summary['cases']} cas du golden dataset.",
        "",
        "| Métrique | Résultat | Objectif |",
        "| --- | --- | --- |",
        f"| Verdicts corrects | {summary['accuracy']:.0%} | — |",
        f"| Rappel sur les fraudes | {summary['recall']:.2f} | ≥ 0,85 |",
        f"| Précision des alertes | {summary['precision']:.2f} | ≥ 0,70 |",
        f"| Fidélité Ragas (Faithfulness) | {faith_txt}{status} | ≥ {FAITHFULNESS_TARGET} |",
        f"| Explications avec citation inventée | {summary['invalid_citations']} | 0 |",
        f"| Échecs du LLM | {summary['llm_errors']} | 0 |",
        f"| TTFT médian (ms) | {summary['ttft_median_ms']} | < 800 en API |",
        "",
        "## Détail par cas",
        "",
        "| Cas | Attendu | Score | Niveau | Correct | Fidélité | Note |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in results:
        f = "—" if r.get("faithfulness") is None else f"{r['faithfulness']:.2f}"
        lines.append(
            f"| {r['id']} | {'fraude' if r['expected_fraud'] else 'légitime'} | {r['risk_score']:.2f} | "
            f"{LEVEL_LABELS[r['risk_level']]} | {'oui' if r['correct'] else '**non**'} | {f} | {r['note']} |"
        )
    lines += [
        "",
        "La fidélité est calculée par rapport aux faits exactement fournis au LLM : niveau de risque, "
        "signaux d'alerte et extraits des 3 offres similaires.",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-ragas", action="store_true", help="ne calcule pas la fidélité Ragas")
    parser.add_argument("--limit", type=int, help="n'évalue que les N premiers cas")
    args = parser.parse_args()

    if not GOLDEN.exists():
        raise SystemExit("Lancez d'abord : python -m scripts.build_golden_dataset")
    cases = json.loads(GOLDEN.read_text(encoding="utf-8"))[: args.limit]
    settings = get_settings()

    results = []
    for i, case in enumerate(cases, start=1):
        print(f"[{i}/{len(cases)}] {case['id']}...")
        results.append(asyncio.run(run_case(case)))

    if not args.skip_ragas:
        print("\nCalcul de la fidélité Ragas (le LLM juge relit chaque explication)...")
        for r, score in zip(results, ragas_faithfulness(results, settings), strict=True):
            r["faithfulness"] = score

    summary = summarise(results)
    RESULTS.write_text(
        json.dumps({"summary": summary, "cases": results}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_report(results, summary, settings)
    print("\n" + json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nRapport écrit dans {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
