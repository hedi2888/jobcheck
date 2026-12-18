# Fiche de Cadrage Express — Projet Fédérateur

Fiche validée par l'enseignant · Rédigée le 4 décembre 2026 · Mohamed Hedi Annabi et Nermine Zouaoui

> Classe BDI IA 3ème TA (temps aménagé) · Projet Fédérateur d'Ingénierie IA & Big Data · Séance 1 (Idéation, Cadrage Data & Architecture RAG)

## 1. Identité du Projet

- **Nom du projet :** JobCheck
- **Pitch en une phrase :** JobCheck est une application web où un candidat colle une offre d'emploi et obtient en quelques secondes un niveau de risque de fraude, les signaux d'alerte détectés et les offres frauduleuses déjà connues qui lui ressemblent le plus, pour éviter de tomber dans une arnaque à l'emploi.
- **Membres de l'équipe (2) & Répartition des rôles :**
  1. *Mohamed Hedi Annabi* — **Rôle :** Lead IA & Data (préparation du dataset, embeddings, recherche de cas similaires, génération de l'explication, jeu de test)
  2. *Nermine Zouaoui* — **Rôle :** Lead Backend & Frontend (API FastAPI, interface React, Docker Compose)

> Binôme : les tests Pytest et la CI GitHub Actions sont partagés, et chaque Pull Request est relue par l'autre membre.

## 2. Problématique Métier & Utilisateurs Cibles

- **Quel est le problème concret à résoudre ?** De fausses offres d'emploi circulent sur les sites d'annonces et les réseaux sociaux : « travail à domicile très bien payé », « aucune expérience requise », « frais de dossier à payer ». Elles servent à voler de l'argent, une copie de pièce d'identité ou des coordonnées bancaires. Les victimes sont surtout des jeunes diplômés et des chômeurs, pressés de trouver un poste, qui ne connaissent pas les signaux d'alerte. Les plateformes d'annonces, elles, modèrent à la main et laissent passer des fraudes.
- **Pourquoi une solution classique ne suffit pas ?** Une liste de mots interdits (« argent facile ») est vite contournée : les fraudeurs changent de formulation. Un classifieur seul donne un score sans explication, et le candidat ne sait pas s'il doit lui faire confiance. Il faut détecter la fraude malgré les reformulations et expliquer le verdict avec des preuves.
- **Qui sont les utilisateurs finaux (Personas) ?**
  - *Persona primaire :* un jeune diplômé ou un demandeur d'emploi qui hésite avant de répondre à une offre et veut savoir si elle est fiable, et pourquoi.
  - *Persona secondaire :* un modérateur d'une plateforme d'annonces qui doit vérifier rapidement les offres signalées et prioriser les plus suspectes.

## 3. Rôle Précis de la Brique IA (Anti-Gadget)

- **Pourquoi l'IA est-elle indispensable ici ?** Une arnaque se reformule à l'infini. Il faut reconnaître qu'une nouvelle offre *ressemble* à des fraudes connues, même sans les mêmes mots : c'est le rôle des embeddings. Il faut ensuite expliquer le verdict en langage simple au candidat : c'est le rôle du LLM.
- **Comment ça marche (RAG en 3 étapes) :**
  1. *Recherche :* l'offre collée est vectorisée, et pgvector retrouve les 10 offres les plus proches dans la base étiquetée (vraies et fausses).
  2. *Score :* le niveau de risque est calculé sans LLM, à partir de la part d'offres frauduleuses parmi ces 10 voisines (pondérée par la similarité) et de quelques signaux simples (pas de logo d'entreprise, salaire irréaliste, e-mail personnel, demande de paiement). Ce score est donc reproductible et testable.
  3. *Explication :* le LLM rédige 3 à 5 lignes qui citent les signaux trouvés et les offres frauduleuses similaires. Il n'invente pas le verdict : il explique celui qui a été calculé.
- **Pourquoi c'est mieux qu'un classifieur seul :** le candidat voit les preuves (« cette offre ressemble à 3 arnaques connues ») au lieu d'un simple pourcentage.
- **Apport du microservice IA :** la recherche, le score et l'explication sont dans un service FastAPI séparé de l'API principale.
  1. *Testabilité :* l'API principale se teste avec un faux service IA qui renvoie un verdict fixe.
  2. *Remplacement :* on change de modèle d'embedding ou de LLM sans toucher à l'API ni au front.
  3. *Mesure :* le service IA s'évalue seul sur le jeu de test, sans passer par l'interface.

## 4. Données : Nature, Sources & Volumétrie

Un seul fichier CSV de Kaggle, [Real or Fake Job Posting Prediction](https://www.kaggle.com/datasets/shivamb/real-or-fake-fake-jobposting-prediction) : 17 880 offres publiées entre 2012 et 2014, dont 866 frauduleuses, étiquetées par des spécialistes. 18 colonnes, environ 50 Mo, en anglais.

| Colonnes utilisées | Usage |
| --- | --- |
| `title`, `company_profile`, `description`, `requirements`, `benefits` | Texte vectorisé pour la recherche d'offres similaires |
| `has_company_logo`, `telecommuting`, `salary_range`, `employment_type`, `required_experience` | Signaux simples pour le score de risque |
| `fraudulent` (0 = vraie, 1 = fausse) | Vérité terrain pour le score et les tests |

- **Échantillon retenu (pour rester léger) :** les 866 offres frauduleuses et 2 600 offres légitimes tirées au hasard, soit environ 3 500 offres.
- **Découpage :** 80 % servent de base de référence indexée dans pgvector (environ 2 770 offres) ; 20 % sont gardées de côté comme jeu de test, jamais indexées (environ 690 offres, dont environ 170 frauduleuses). Le découpage garde la même proportion de fraudes des deux côtés.
- **Préparation :** un script Python nettoie le texte (balises HTML, champs vides), concatène les champs texte et insère les offres avec leurs vecteurs dans PostgreSQL.
- **Volumétrie cible :** les 17 880 offres complètes, puis des offres récentes ajoutées par les modérateurs. pgvector reste largement suffisant.
- **Livrable S2 :** le CSV dans `data/raw/`, le script de préparation, et la liste des offres de test dans `data/eval/test_ids.csv`.

## 5. Architecture Technique Cible

Cinq technologies, pas une de plus.

| Couche | Technologie |
| --- | --- |
| **Frontend** | React (Vite) : zone pour coller l'offre, jauge de risque, signaux d'alerte, offres similaires |
| **Backend** | FastAPI + Pydantic v2 : une API principale et un microservice IA |
| **Base de données** | PostgreSQL 16 + pgvector : offres étiquetées, vecteurs et historique dans une seule base |
| **Tests / CI** | Pytest + GitHub Actions |
| **Conteneurisation** | Docker Compose (`docker compose up --build`) |

```mermaid
flowchart LR
    UI[Interface<br/>React] <--> API[API principale<br/>FastAPI]
    API <--> AI[Microservice IA<br/>recherche + score]
    AI <--> LLM[LLM<br/>explique le verdict]
    AI <-->|10 offres les plus proches| DB[(PostgreSQL + pgvector<br/>offres, étiquettes, vecteurs, historique)]
    CSV[CSV Kaggle<br/>17 880 offres étiquetées] --> PREP[Préparation<br/>nettoyage, base / test] --> DB
```

*Le verdict vient des offres similaires, le LLM ne fait que l'expliquer.*

Le microservice IA retrouve les offres proches dans pgvector, calcule le score, puis demande au LLM d'expliquer ce verdict ; la préparation du CSV se fait une seule fois, à part.

- **Modèles IA :** un modèle d'embedding (sentence-transformers) et un LLM appelé par API pour l'explication. Le choix précis se fait en S3, sur les scores du jeu de test.
- **Pourquoi pgvector ?** Les offres, leurs étiquettes et leurs vecteurs tiennent dans la même table. Une seule requête SQL ramène les voisines avec leur étiquette, sans deuxième base à déployer.

## 6. Stratégie de Tests & Métriques de Succès

Tout se teste avec Pytest et tourne dans GitHub Actions à chaque Pull Request. Chaque offre du jeu de test a son étiquette vraie/fausse : on compare automatiquement le verdict de l'outil à cette étiquette, sur environ 690 offres que l'outil n'a jamais vues.

### Niveaux de tests

| Niveau | Ce qu'on vérifie | Exemple | Nombre visé |
| --- | --- | --- | --- |
| Données | Nettoyage, échantillon et découpage | Aucune offre de test n'est dans la base indexée ; la proportion de fraudes est la même des deux côtés | 10 |
| Signaux simples | Chaque règle de signal d'alerte | Offre sans logo → signal « pas de logo » ; « pay a fee » → signal « demande de paiement » | 15 à 20 |
| Score de risque | Calcul déterministe à partir des voisines | 10 voisines toutes frauduleuses → risque « élevé » ; même entrée → même score | 10 |
| Schémas & API | Validation Pydantic et routes FastAPI, service IA mocké | Offre vide ou trop courte → erreur 422 | 15 |
| Recherche | pgvector remonte des offres pertinentes | Une fraude du jeu de test a au moins une fraude parmi ses 10 voisines | \~170 |
| Explication | L'explication du LLM ne contredit pas les faits | Chaque offre citée fait partie des voisines ; chaque signal cité a bien été détecté | 50 |
| Verdict (bout en bout) | Verdict de l'outil = étiquette | Calcul du rappel, de la précision et des faux positifs | \~690 |
| Non-régression | Les scores ne baissent pas d'un commit à l'autre | La CI échoue si le rappel baisse de plus de 5 points | 1 seuil |

### Métriques cibles

| Métrique | Cible |
| --- | --- |
| Rappel sur les fraudes (fraudes détectées) | ≥ 0,85 |
| Précision (alertes justifiées) | ≥ 0,70 |
| Faux positifs sur les vraies offres | ≤ 10 % |
| Explications fidèles (aucune offre ni signal inventé) | 100 % |
| Temps de réponse complet | < 3 s |
| Couverture de code (pytest-cov) | ≥ 80 % |

- **Comparaison à montrer en soutenance :** trois versions sur les mêmes 690 offres : liste de mots-clés, signaux simples seuls, puis signaux + offres similaires (RAG). C'est la preuve chiffrée de l'apport de la brique IA.
- **Pourquoi le rappel passe en premier :** rater une arnaque coûte plus cher au candidat qu'une alerte en trop, qu'il peut vérifier en lisant l'explication.

## 7. Périmètre Fonctionnel (Matrice MoSCoW — Version Initiale)

### Must Have (MVP — Fonctionnel à la Séance 5)

1. Préparation du dataset : nettoyage, échantillon, découpage base / test, indexation dans pgvector.
   - *Critère d'acceptation :* les tests de données passent ; aucune offre de test dans la base.
2. Recherche des 10 offres les plus proches et calcul du score de risque (voisines + signaux simples).
   - *Critère d'acceptation :* rappel ≥ 0,85 et faux positifs ≤ 10 % sur le jeu de test, mesurés dans la CI.
3. Explication générée par le LLM, limitée aux signaux détectés et aux offres retrouvées.
   - *Critère d'acceptation :* 100 % des explications testées ne citent que des offres et signaux réels.
4. Interface web : coller une offre, voir le niveau de risque, les signaux et les offres similaires.
5. Suite de tests Pytest et CI GitHub Actions.

### Should Have (Fonctionnalités secondaires — Séance 6)

1. Page modérateur : liste des offres analysées, triées par risque.
2. Bouton « verdict correct / incorrect » pour signaler une erreur.
3. Rapport d'évaluation automatique généré par la CI (rappel, précision, faux positifs).

### Could Have (Bonus si l'équipe est en avance)

1. Offres collées en français (embedding multilingue).
2. Ajout d'une offre confirmée frauduleuse par le modérateur dans la base de référence.
3. Analyse d'une capture d'écran d'offre (extraction du texte).

### Won't Have (Explicitement exclu des 7 semaines)

1. Collecte automatique d'offres sur les sites ou réseaux sociaux (scraping).
2. Vérification de l'existence réelle de l'entreprise (registre du commerce).
3. Application mobile, fine-tuning ou entraînement d'un LLM.

## 8. Analyse des Risques Préliminaires

| Risque identifié | Niveau (Faible/Moyen/Élevé) | Solution de mitigation prévue |
| --- | --- | --- |
| Arnaque non détectée (faux négatif) : le candidat se croit en sécurité | Élevé | Seuil réglé pour privilégier le rappel ; message toujours prudent (« aucun signal trouvé », jamais « offre sûre ») ; conseils généraux affichés (ne jamais payer pour un emploi) |
| Explication inventée par le LLM (offre ou signal qui n'existe pas) | Élevé | Le LLM ne reçoit que les voisines et les signaux calculés ; test automatique qui vérifie chaque élément cité |
| Fuite du jeu de test dans la base indexée (scores trop beaux) | Moyen | Découpage fait une seule fois et sauvegardé ; test dédié qui vérifie qu'aucune offre de test n'est indexée |
| Données anciennes (2012–2014) et en anglais | Moyen | Limite assumée et annoncée ; test sur 20 offres récentes écrites ou traduites par l'équipe ; Could Have pour le français |
| Déséquilibre des classes (peu de fraudes) | Moyen | Échantillon rééquilibré (866 fraudes pour 2 600 vraies) ; métriques par classe plutôt qu'une exactitude globale |
| Charge de travail pour un binôme | Moyen | MVP limité à 5 Must Have ; page modérateur repoussée en S6 |
