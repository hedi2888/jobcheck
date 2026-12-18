"""Préparation des données JobCheck.

Étape 1 (une seule fois) : CSV Kaggle complet -> échantillon du projet
    data/raw/fake_job_postings.csv -> data/raw/jobcheck_sample.csv
    (toutes les offres frauduleuses + N offres légitimes tirées au hasard)

Étape 2 (à chaque fois) : échantillon -> base de référence / jeu de test
    data/raw/jobcheck_sample.csv -> data/processed/offers_index.csv
                                 -> data/processed/offers_test.csv
                                 -> data/eval/test_ids.csv

Usage :
    python scripts/prepare_data.py
    python scripts/prepare_data.py --n-legit 2600 --test-size 0.2 --seed 42
"""

from __future__ import annotations

import argparse
import html
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FULL_CSV = ROOT / "data" / "raw" / "fake_job_postings.csv"
SAMPLE_CSV = ROOT / "data" / "raw" / "jobcheck_sample.csv"
PROCESSED_DIR = ROOT / "data" / "processed"
EVAL_DIR = ROOT / "data" / "eval"

TEXT_COLUMNS = ["title", "company_profile", "description", "requirements", "benefits"]
SIGNAL_COLUMNS = [
    "location",
    "salary_range",
    "telecommuting",
    "has_company_logo",
    "has_questions",
    "employment_type",
    "required_experience",
    "required_education",
    "industry",
    "function",
]
LABEL_COLUMN = "fraudulent"
ID_COLUMN = "job_id"

_TAG_RE = re.compile(r"<[^>]+>")
_URL_PLACEHOLDER_RE = re.compile(r"#(URL|EMAIL|PHONE)_[0-9a-f]+#")
_SPACES_RE = re.compile(r"\s+")


def clean_text(value: object) -> str:
    """Nettoie un champ texte : balises HTML, entités, marqueurs anonymisés, espaces."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = html.unescape(str(value))
    text = _TAG_RE.sub(" ", text)
    # Le dataset remplace les URL / e-mails / téléphones par des marqueurs #URL_xxx# :
    # on garde l'information (présence d'un lien) sous une forme lisible.
    text = _URL_PLACEHOLDER_RE.sub(lambda m: f"[{m.group(1).lower()}]", text)
    return _SPACES_RE.sub(" ", text).strip()


def build_document(row: pd.Series) -> str:
    """Concatène les champs texte d'une offre en un seul document lisible."""
    parts = []
    for col in TEXT_COLUMNS:
        value = clean_text(row.get(col))
        if value:
            parts.append(f"{col.replace('_', ' ').capitalize()}: {value}")
    return "\n".join(parts)


def make_sample(full_csv: Path, n_legit: int, seed: int) -> pd.DataFrame:
    """Garde toutes les fraudes et tire n_legit offres légitimes au hasard."""
    df = pd.read_csv(full_csv)
    fraud = df[df[LABEL_COLUMN] == 1]
    legit = df[df[LABEL_COLUMN] == 0].sample(n=n_legit, random_state=seed)
    sample = pd.concat([fraud, legit]).sort_values(ID_COLUMN).reset_index(drop=True)
    return sample


def stratified_split(df: pd.DataFrame, test_size: float, seed: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Découpage base / test qui conserve la proportion de fraudes des deux côtés."""
    test_parts = [
        group.sample(frac=test_size, random_state=seed)
        for _, group in df.groupby(LABEL_COLUMN)
    ]
    test = pd.concat(test_parts)
    index = df.drop(test.index)
    return index.reset_index(drop=True), test.sort_values(ID_COLUMN).reset_index(drop=True)


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Ajoute le document texte nettoyé et garde les colonnes utiles."""
    out = df[[ID_COLUMN, *TEXT_COLUMNS, *SIGNAL_COLUMNS, LABEL_COLUMN]].copy()
    out["document"] = out.apply(build_document, axis=1)
    out = out[out["document"].str.len() > 0]
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--n-legit", type=int, default=2600, help="nombre d'offres légitimes dans l'échantillon")
    parser.add_argument("--test-size", type=float, default=0.2, help="part du jeu de test (0-1)")
    parser.add_argument("--seed", type=int, default=42, help="graine aléatoire (reproductibilité)")
    args = parser.parse_args()

    if not SAMPLE_CSV.exists():
        if not FULL_CSV.exists():
            raise SystemExit(
                f"Fichier introuvable : {FULL_CSV}\n"
                "Téléchargez le CSV Kaggle (voir data/raw/README.md)."
            )
        sample = make_sample(FULL_CSV, args.n_legit, args.seed)
        sample.to_csv(SAMPLE_CSV, index=False)
        print(f"Échantillon créé : {SAMPLE_CSV.relative_to(ROOT)} ({len(sample)} offres)")
    else:
        print(f"Échantillon existant utilisé : {SAMPLE_CSV.relative_to(ROOT)}")

    sample = prepare(pd.read_csv(SAMPLE_CSV))
    index, test = stratified_split(sample, args.test_size, args.seed)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    index.to_csv(PROCESSED_DIR / "offers_index.csv", index=False)
    test.to_csv(PROCESSED_DIR / "offers_test.csv", index=False)
    test[[ID_COLUMN, LABEL_COLUMN]].to_csv(EVAL_DIR / "test_ids.csv", index=False)

    for name, part in (("Base de référence", index), ("Jeu de test", test)):
        n_fraud = int(part[LABEL_COLUMN].sum())
        print(f"{name:<18} : {len(part):>5} offres, dont {n_fraud} frauduleuses ({n_fraud / len(part):.1%})")


if __name__ == "__main__":
    main()
