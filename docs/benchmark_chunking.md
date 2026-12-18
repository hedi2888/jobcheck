# Benchmark du découpage (séance 2)

Date : 2026-12-18 · Modèle : `BAAI/bge-small-en-v1.5` · 100 offres de test (50 frauduleuses), graine 42.

| Stratégie   | Taille / chevauchement (tokens)   | Chunks indexés   | Précision@10   | Fraude repérée@10   | Latence moyenne (ms)   |
|:------------|:----------------------------------|:-----------------|:---------------|:--------------------|:-----------------------|
| tokens_256  | 256 / 32                          | 7037             | 0.84           | 47/50               | 1.6                    |
| tokens_512  | 512 / 64                          | 4120             | 0.84           | 47/50               | 1.1                    |

- **Précision@10** : part des 10 offres voisines ayant la même étiquette que l'offre de test.
- **Fraude repérée@10** : offres frauduleuses ayant au moins une fraude parmi leurs 10 voisines.
- Les offres de test ne sont jamais indexées : aucune ne peut se retrouver elle-même.
