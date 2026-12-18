# Données brutes

Source : Kaggle — [Real or Fake Job Posting Prediction](https://www.kaggle.com/datasets/shivamb/real-or-fake-fake-jobposting-prediction)
(17 880 offres, 866 frauduleuses, 18 colonnes, ~50 Mo).

## Fichiers

| Fichier | Commité ? | Rôle |
| --- | --- | --- |
| `fake_job_postings.csv` | Non (trop lourd, ignoré par Git) | CSV complet téléchargé depuis Kaggle |
| `jobcheck_sample.csv` | **Oui** | Échantillon du projet : 866 fraudes + 2 600 offres légitimes |

## Télécharger le CSV complet

**Option A — site web :** ouvrir le lien Kaggle, cliquer sur *Download*, dézipper et placer
`fake_job_postings.csv` dans ce dossier.

**Option B — ligne de commande :**

```bash
pip install kaggle
# Placer son jeton API dans ~/.kaggle/kaggle.json (Kaggle > Settings > API > Create New Token)
kaggle datasets download -d shivamb/real-or-fake-fake-jobposting-prediction -p data/raw --unzip
```

Puis lancer `python scripts/prepare_data.py` depuis la racine du dépôt : il crée
`jobcheck_sample.csv` (une seule fois) puis le découpage base / test.
