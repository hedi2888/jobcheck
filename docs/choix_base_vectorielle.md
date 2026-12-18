# Choix de la base vectorielle : pgvector

**Décision :** PostgreSQL 16 avec l'extension **pgvector**, dans un seul conteneur Docker.

Le cours recommande Qdrant par défaut. Nous retenons pgvector parce que le volume de JobCheck est
modéré et que nos données sont déjà relationnelles (offres + étiquettes + historique). Les trois
critères demandés sont comparés ci-dessous.

## Comparaison sur les critères du cours

| Critère | Qdrant | Milvus | pgvector (retenu) |
| --- | --- | --- | --- |
| Filtrage de métadonnées | Filtrage à chaud intégré au parcours HNSW | Très scalable | Clause SQL `WHERE` combinée à l'index HNSW |
| Latence à notre volume (~3 500 offres) | Très faible | Très faible | Très faible : quelques milliers de vecteurs |
| Simplicité d'orchestration locale | Un conteneur léger | Lourd (etcd, MinIO) | Un seul conteneur, déjà nécessaire pour l'historique |
| Recherche lexicale (BM25 / plein texte) | Vecteurs sparse | Vecteurs sparse | Plein texte natif PostgreSQL (`tsvector` + index GIN) |
| Nombre de services à maintenir | 2 (Qdrant + PostgreSQL) | 3+ | **1** |

## Justification

1. **Une seule base pour tout.** Les offres, leur étiquette `fraudulent`, leurs vecteurs, l'index plein
   texte et l'historique des requêtes (tables `SessionQuery`, `CitedChunk`, `AuditLog` de la séance 4)
   vivent dans la même base. Une seule requête SQL renvoie les voisines avec leur étiquette.
2. **Volume modéré.** La base de référence contient environ 2 770 offres (cible : 17 880). pgvector est
   adapté aux projets de volume modéré, comme le rappelle le tableau comparatif du cours.
3. **Recherche hybride possible sans deuxième moteur.** Voie dense : pgvector (distance cosinus, index
   HNSW). Voie lexicale : plein texte PostgreSQL. Fusion des deux classements par RRF (séance 3).
4. **Moins de services, moins de risques** pour un binôme : un seul conteneur à surveiller, sauvegarder et tester.

## Paramètres retenus

- **Distance :** cosinus (`vector_cosine_ops`, opérateur `<=>`), standard en RAG et insensible à la longueur du texte.
- **Index :** HNSW (`CREATE INDEX ... USING hnsw (embedding vector_cosine_ops)`), recherche en O(log N).
- **Filtrage :** clause `WHERE` sur les métadonnées (ex. `split = 'index'`, `has_company_logo`).

## Limite assumée

Au-delà de plusieurs dizaines de millions de vecteurs, Qdrant ou Milvus deviendraient préférables.
Ce n'est pas le cas de JobCheck, même à la volumétrie cible.
