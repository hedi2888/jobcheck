"""Signaux d'alerte et score de risque, calculés SANS LLM (reproductibles et testables).

score = 0,75 x part pondérée de fraudes parmi les voisines + 0,25 x score des signaux
règle métier : une demande de paiement au candidat impose un score d'au moins 0,60 (niveau élevé)
niveau : faible (< 0,35) | moyen (< 0,60) | eleve (>= 0,60)
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

NEIGHBOUR_WEIGHT = 0.75
SIGNAL_WEIGHT = 0.25
LEVEL_THRESHOLDS = (("faible", 0.35), ("moyen", 0.60))
FRAUD_THRESHOLD = 0.50  # au-delà, l'offre est classée "suspecte" pour les métriques
# Signaux assez graves pour imposer un score minimum, quelles que soient les voisines :
# demander de l'argent à un candidat est l'indice le plus fiable d'une arnaque à l'emploi.
SCORE_FLOORS = {"payment_request": 0.60}


@dataclass(frozen=True)
class SignalRule:
    code: str
    label: str
    weight: float
    pattern: re.Pattern[str]


@dataclass(frozen=True)
class Signal:
    code: str
    label: str
    weight: float
    evidence: str  # extrait du texte qui a déclenché le signal


RULES: tuple[SignalRule, ...] = (
    SignalRule(
        "payment_request",
        "Demande de paiement au candidat",
        0.40,
        re.compile(
            r"(registration|application|training|processing|starter|kit)\s+fee"
            r"|pay\s+(a|an|the)\s+\w*\s*fee|wire\s+transfer|western\s+union|moneygram|bitcoin|gift\s?cards?"
            r"|frais\s+(de\s+dossier|d'inscription|de\s+formation)",
            re.IGNORECASE,
        ),
    ),
    SignalRule(
        "personal_contact",
        "Contact par messagerie ou e-mail personnel",
        0.30,
        re.compile(r"@(gmail|yahoo|hotmail|outlook)\.|whats\s?app|telegram|viber", re.IGNORECASE),
    ),
    SignalRule(
        "easy_money",
        "Argent facile ou travail à domicile très bien payé",
        0.25,
        re.compile(
            r"earn\s+(up\s+to\s+)?\$?\d|no\s+experience\s+(is\s+)?(needed|required|necessary)"
            r"|work(ing)?\s+from\s+home|unlimited\s+(income|earning)|daily\s+pay|weekly\s+pay"
            r"|be\s+your\s+own\s+boss|make\s+money|extra\s+income|argent\s+facile|travail\s+à\s+domicile",
            re.IGNORECASE,
        ),
    ),
    SignalRule(
        "urgency",
        "Pression pour répondre vite",
        0.15,
        re.compile(
            r"\burgent(ly)?\b|immediate\s+start|hiring\s+immediately|limited\s+(spots|positions|places)|apply\s+now",
            re.IGNORECASE,
        ),
    ),
)
SHORT_OFFER_WORDS = 80
SHORT_OFFER = SignalRule("short_offer", "Offre très courte, peu de détails sur le poste", 0.15, re.compile(""))


def detect_signals(text: str) -> list[Signal]:
    """Détecte les signaux d'alerte présents dans le texte de l'offre."""
    signals = []
    for rule in RULES:
        match = rule.pattern.search(text)
        if match:
            signals.append(Signal(rule.code, rule.label, rule.weight, match.group(0)))
    words = len(text.split())
    if words < SHORT_OFFER_WORDS:
        signals.append(Signal(SHORT_OFFER.code, SHORT_OFFER.label, SHORT_OFFER.weight, f"{words} mots"))
    return signals


def neighbour_fraud_share(fraud_labels: Sequence[bool]) -> float:
    """Part de fraudes parmi les voisines, pondérée par le rang (la 1re compte plus que la 10e)."""
    if not fraud_labels:
        return 0.0
    weights = [1.0 / rank for rank in range(1, len(fraud_labels) + 1)]
    return sum(w for w, f in zip(weights, fraud_labels, strict=True) if f) / sum(weights)


def signal_score(signals: Sequence[Signal]) -> float:
    return min(1.0, sum(s.weight for s in signals))


def risk_level(score: float) -> str:
    for level, upper in LEVEL_THRESHOLDS:
        if score < upper:
            return level
    return "eleve"


def risk_score(fraud_labels: Sequence[bool], signals: Sequence[Signal]) -> tuple[float, str]:
    """Combine les voisines et les signaux en un score entre 0 et 1, et son niveau."""
    score = NEIGHBOUR_WEIGHT * neighbour_fraud_share(fraud_labels) + SIGNAL_WEIGHT * signal_score(signals)
    floor = max((SCORE_FLOORS.get(s.code, 0.0) for s in signals), default=0.0)
    score = round(min(1.0, max(0.0, score, floor)), 3)
    return score, risk_level(score)
