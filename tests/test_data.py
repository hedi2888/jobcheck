"""Tests sur la préparation des données (niveau « Données » de la fiche de cadrage)."""

from pathlib import Path

import pandas as pd
import pytest

from scripts.prepare_data import clean_text, prepare, stratified_split

ROOT = Path(__file__).resolve().parents[1]
INDEX_CSV = ROOT / "data" / "processed" / "offers_index.csv"
TEST_CSV = ROOT / "data" / "processed" / "offers_test.csv"


# ---------- Tests unitaires (sans fichier de données) ----------


def test_clean_text_removes_html_and_spaces():
    assert clean_text("<p>Hello&nbsp;<b>world</b></p>   !") == "Hello world !"


def test_clean_text_handles_missing_values():
    assert clean_text(None) == ""
    assert clean_text(float("nan")) == ""


def test_clean_text_replaces_anonymised_markers():
    marker = "#URL_86fd830a95a64e2b30ceed829e63fd384c289e4f01e3c93608b42a84f6e662dd#"
    assert clean_text(f"Apply at {marker}") == "Apply at [url]"


def _fake_offers(n_fraud: int = 20, n_legit: int = 80) -> pd.DataFrame:
    rows = []
    for i in range(n_fraud + n_legit):
        rows.append(
            {
                "job_id": i,
                "title": f"Job {i}",
                "company_profile": "",
                "description": f"<p>Desc {i}</p>",
                "requirements": "",
                "benefits": "",
                "location": "",
                "salary_range": "",
                "telecommuting": 0,
                "has_company_logo": 1,
                "has_questions": 0,
                "employment_type": "",
                "required_experience": "",
                "required_education": "",
                "industry": "",
                "function": "",
                "fraudulent": int(i < n_fraud),
            }
        )
    return pd.DataFrame(rows)


def test_split_has_no_overlap_and_keeps_fraud_ratio():
    df = prepare(_fake_offers())
    index, test = stratified_split(df, test_size=0.2, seed=42)
    assert set(index["job_id"]).isdisjoint(test["job_id"])
    assert len(index) + len(test) == len(df)
    assert test["fraudulent"].mean() == pytest.approx(df["fraudulent"].mean(), abs=0.02)


def test_split_is_reproducible():
    df = prepare(_fake_offers())
    _, test_a = stratified_split(df, 0.2, seed=42)
    _, test_b = stratified_split(df, 0.2, seed=42)
    assert test_a["job_id"].tolist() == test_b["job_id"].tolist()


# ---------- Tests sur les fichiers réellement générés ----------

needs_data = pytest.mark.skipif(
    not (INDEX_CSV.exists() and TEST_CSV.exists()),
    reason="Lancer d'abord : python scripts/prepare_data.py",
)


@needs_data
def test_generated_files_have_no_overlap():
    index, test = pd.read_csv(INDEX_CSV), pd.read_csv(TEST_CSV)
    assert set(index["job_id"]).isdisjoint(test["job_id"])


@needs_data
def test_generated_files_keep_fraud_ratio():
    index, test = pd.read_csv(INDEX_CSV), pd.read_csv(TEST_CSV)
    assert test["fraudulent"].mean() == pytest.approx(index["fraudulent"].mean(), abs=0.02)


@needs_data
def test_generated_documents_are_not_empty():
    index = pd.read_csv(INDEX_CSV)
    assert index["document"].fillna("").str.len().min() > 0
