# dxb-atlas

Base spatiale ouverte de Dubaï : bâtiments, routes, arbres, photos de rue et monuments, fusionnés depuis
Overture Maps, OpenStreetMap, Mapillary, Panoramax et Wikidata, puis classifiés et reliés entre eux.

## Démarrage (Windows PowerShell)
    Unblock-File .\run.ps1   # une fois, si PowerShell refuse le script (« non signé »)
    .\run.ps1 setup          # venv + dépendances + .env
    # éditer .env : MAPILLARY_TOKEN, ATLAS_CONTACT
    .\run.ps1 run            # pipeline complet sur la zone de config.yaml
    .\run.ps1 status         # derniers runs, erreurs et avertissements
    .\run.ps1 test           # ruff + pytest

Étape par étape : `python src\run_pipeline.py --steps 03_build_db,05_link_media`. Autre zone : `--area pilot_downtown`.

## Pipeline
| Étape | Rôle | Si elle échoue |
|---|---|---|
| 01_ingest_overture | bâtiments + routes Overture | critique : arrêt |
| 02_ingest_osm | bâtiments, routes, arbres OSM | optionnelle : run « dégradé » |
| 03_build_db | fusion, dédoublonnage, aire, classification par règles | critique |
| 04_harvest_media | Mapillary, Panoramax, Wikidata (sources isolées) | optionnelle |
| 05_link_media | photo -> façade, monument -> bâtiment, file de revue | critique |
| 08_ml_classify | classifieur géométrique pour les « inconnu » (scikit-learn requis) | optionnelle |
| 06_quality_checks | contrôles qualité à seuils (config.yaml) | échec si seuil « fail » |
| 07_manifest | traçabilité : hashes des données brutes, versions, commit Git | critique |

## Observabilité (DevOps)
- **Logs** : `logs/atlas.jsonl` (JSON, rotation), un `run_id` commun à toute l'exécution. Tokens et webhooks masqués automatiquement.
- **Suivi des runs** : `logs/pipeline_runs.jsonl` (statut ok / degraded / failed, durée, métriques, erreur) ; `--status` les résume.
- **Qualité** : table `data_quality` (historique par run) et `reports/quality_latest.md`.
- **Alertes** : `ALERT_WEBHOOK_URL` (Discord ou Slack) reçoit chaque échec d'étape.
- **Traçabilité** : `data/manifest.json` (quelles données, quelles versions, quel commit).
- **CI GitHub** : ruff, pytest, pip-audit, gitleaks, exécution hebdomadaire. Dependabot actif.
- **Conteneur** : `docker compose run --rm atlas --area pilot_marina`.
- **Dépannage** : voir [docs/RUNBOOK.md](docs/RUNBOOK.md).

## MLOps
Suivi d'expériences (MLflow avec repli fichier), versionnage des données (DVC), évaluation contre les emprises Overture,
file de revue par `review_queue` : voir [docs/MLOPS.md](docs/MLOPS.md).

## Licences
Code : MIT. Données : voir [DATA_LICENSES.md](DATA_LICENSES.md) (attributions obligatoires).
