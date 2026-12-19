# Évaluation du pipeline RAG (séance 3)

Date : 2026-12-19 · Mode : `hybrid` · LLM : `qwen2.5:3b` · 15 cas du golden dataset.

| Métrique | Résultat | Objectif |
| --- | --- | --- |
| Verdicts corrects | 87% | — |
| Rappel sur les fraudes | 0.88 | ≥ 0,85 |
| Précision des alertes | 0.88 | ≥ 0,70 |
| Fidélité Ragas (Faithfulness) | 0.89 (15 cas jugés) ✅ | ≥ 0.85 |
| Explications avec citation inventée | 0 | 0 |
| Échecs du LLM | 0 | 0 |
| TTFT médian (ms) | 4237 | < 800 en API |

## Détail par cas

| Cas | Attendu | Score | Niveau | Correct | Fidélité | Note |
| --- | --- | --- | --- | --- | --- | --- |
| test-17640 | fraude | 0.81 | Élevé | oui | 1.00 | Offre du jeu de test (étiquette Kaggle) |
| test-17787 | fraude | 0.75 | Élevé | oui | 0.67 | Offre du jeu de test (étiquette Kaggle) |
| test-11078 | fraude | 0.42 | Moyen | **non** | 1.00 | Offre du jeu de test (étiquette Kaggle) |
| test-4773 | fraude | 0.76 | Élevé | oui | 1.00 | Offre du jeu de test (étiquette Kaggle) |
| test-17747 | fraude | 0.78 | Élevé | oui | 1.00 | Offre du jeu de test (étiquette Kaggle) |
| test-8837 | fraude | 0.72 | Élevé | oui | 0.75 | Offre du jeu de test (étiquette Kaggle) |
| test-1732 | légitime | 0.00 | Faible | oui | 0.80 | Offre du jeu de test (étiquette Kaggle) |
| test-10896 | légitime | 0.00 | Faible | oui | 1.00 | Offre du jeu de test (étiquette Kaggle) |
| test-14218 | légitime | 0.00 | Faible | oui | 0.80 | Offre du jeu de test (étiquette Kaggle) |
| test-2901 | légitime | 0.00 | Faible | oui | 0.80 | Offre du jeu de test (étiquette Kaggle) |
| test-17025 | légitime | 0.00 | Faible | oui | 1.00 | Offre du jeu de test (étiquette Kaggle) |
| test-15058 | légitime | 0.00 | Faible | oui | 0.80 | Offre du jeu de test (étiquette Kaggle) |
| manuel-01 | fraude | 0.60 | Élevé | oui | 0.78 | Arnaque en français : frais de dossier et WhatsApp |
| manuel-02 | fraude | 0.69 | Élevé | oui | 1.00 | Arnaque bien rédigée : pas de mot-clé évident, demande de virement pour du matériel |
| manuel-03 | légitime | 0.57 | Moyen | **non** | 1.00 | Offre légitime courte : ne doit pas être classée suspecte pour sa seule longueur |

La fidélité est calculée par rapport aux faits exactement fournis au LLM : niveau de risque, signaux d'alerte et extraits des 3 offres similaires.
