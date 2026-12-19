"""Construction du prompt : le LLM EXPLIQUE un verdict déjà calculé, il ne le décide pas."""

from __future__ import annotations

import re
from collections.abc import Sequence

from ai_service.app.services.retrieval import Neighbour
from ai_service.app.services.scoring import Signal

CITED_NEIGHBOURS = 3  # offres similaires montrées au LLM (prompt court = réponse plus rapide)
EXCERPT_CHARS = 400
OFFER_CHARS = 1500

LEVEL_LABELS = {"faible": "FAIBLE", "moyen": "MOYEN", "eleve": "ÉLEVÉ"}

# Le conseil final fait partie des faits fournis au LLM : l'évaluation Ragas le donne aussi au juge.
STANDARD_ADVICE = "Ne payez jamais pour obtenir un emploi et vérifiez que l'entreprise existe avant de répondre."

SYSTEM_PROMPT = f"""Tu es JobCheck, un assistant qui aide les candidats à repérer les offres d'emploi frauduleuses.
Un système a DÉJÀ calculé le niveau de risque de l'offre. Ton rôle est seulement de l'expliquer.

Règles strictes :
- Réponds TOUJOURS en français, même si l'offre est en anglais. 3 à 4 phrases simples.
- Commence par rappeler le niveau de risque donné.
- Appuie-toi UNIQUEMENT sur les signaux d'alerte et les offres similaires fournis.
- N'invente aucun fait et n'ajoute aucune interprétation personnelle sur l'offre.
- Cite les offres similaires par leur numéro entre crochets, par exemple [1] ou [2].
- Ne dis jamais qu'une offre est « sûre » ou « sans risque » : dis au plus qu'aucun signal n'a été trouvé.
- Termine par cette phrase exacte, une seule fois : « {STANDARD_ADVICE} »"""


def build_messages(offer_text: str, risk_score: float, risk_level: str,
                   signals: Sequence[Signal], neighbours: Sequence[Neighbour]) -> list[dict]:
    if signals:
        signal_lines = "\n".join(f"- {s.label} (extrait : « {s.evidence} »)" for s in signals)
    else:
        signal_lines = "- Aucun signal d'alerte détecté."

    neighbour_lines = []
    for rank, n in enumerate(neighbours[:CITED_NEIGHBOURS], start=1):
        status = "FRAUDULEUSE (confirmée)" if n.fraudulent else "légitime"
        excerpt = " ".join(n.content.split())[:EXCERPT_CHARS]
        neighbour_lines.append(f"[{rank}] Offre {status} : {excerpt}")
    neighbours_block = "\n".join(neighbour_lines) or "Aucune offre similaire trouvée."

    user = (
        f"NIVEAU DE RISQUE CALCULÉ : {LEVEL_LABELS.get(risk_level, risk_level)} (score {risk_score:.2f} sur 1)\n\n"
        f"SIGNAUX D'ALERTE DÉTECTÉS :\n{signal_lines}\n\n"
        f"OFFRES SIMILAIRES DÉJÀ CONNUES :\n{neighbours_block}\n\n"
        f"OFFRE ANALYSÉE (extrait) :\n{' '.join(offer_text.split())[:OFFER_CHARS]}\n\n"
        "Explique ce niveau de risque au candidat, en français."
    )
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]


_CITATION_RE = re.compile(r"\[(\d+)\]")


def invalid_citations(explanation: str, n_sources: int) -> list[int]:
    """Numéros cités par le LLM qui ne correspondent à aucune offre fournie (citation inventée)."""
    cited = {int(m) for m in _CITATION_RE.findall(explanation)}
    return sorted(c for c in cited if not 1 <= c <= min(n_sources, CITED_NEIGHBOURS))
