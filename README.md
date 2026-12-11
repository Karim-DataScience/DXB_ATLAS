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
| 12_ingest_heights | hauteurs GlobalBuildingAtlas pour les bâtiments sans hauteur (puis reclassement) | optionnelle |
| 13_ingest_dewa | hauteurs de toit de la couche 3D DEWA (SLPK), étalonnées (régression robuste) sur les hauteurs connues | optionnelle |
| 04_harvest_media | Mapillary, Panoramax, Wikidata (sources isolées) | optionnelle |
| 05_link_media | photo -> façade, monument -> bâtiment, file de revue | critique |
| 08_ml_classify | classifieur géométrique pour les « inconnu » (scikit-learn requis) | optionnelle |
| 14_export_3d | export 3D LoD1 (GLB / OBJ) pour Blender, voir [docs/EXPORT.md](docs/EXPORT.md) | optionnelle |
| 06_quality_checks | contrôles qualité à seuils (config.yaml) | échec si seuil « fail » |
| 09_audit_sample (manuel) | page HTML d'audit : tu vérifies ~60 bâtiments classés par ML sur photo | optionnelle |
| 07_manifest | traçabilité : hashes des données brutes, versions, commit Git | critique |

## Plan de drone (Blender)
    .\run.ps1 export     # GLB + landmarks.json
    blender ... --python blender\drone_scene.py -- --tower "Marina 101"   # voir docs/EXPORT.md

## Sources futures et niveaux de réalisme
Voir [docs/SOURCES.md](docs/SOURCES.md).

## Plan
Voir [docs/PLAN.md](docs/PLAN.md) (objectifs, points de contrôle, risques).

## Export 3D
    .\run.ps1 export     # exports\\<zone>_lod1.glb : emprises extrudées, couleurs par classe (docs/EXPORT.md)

## Couche 3D DEWA (SLPK)
    python src\inspect_slpk.py                 # structure et champs de Dubai_3D.slpk -> reports\slpk_inspect.json
    python src\slpk_fetch_attributes.py --list # champs disponibles (le téléchargement initial n'a pris que f_0)
Voir [docs/SLPK.md](docs/SLPK.md).

## Classification sur photo (GPU)
    .\run.ps1 vision     # installe transformers + PyTorch (CUDA 12.8, requis pour les RTX 50xx)
    .\run.ps1 gpu        # vérifie que le GPU est vu
    python src\11_vision_classify.py --limit 50     # essai rapide
Zero-shot CLIP sur les façades : qualité mesurée sur `labels/human_labels.csv`, appliquée à `class` seulement si la borne basse
de l'exactitude atteint `vision.min_audited_accuracy`. Le modèle (~1,7 Go) est téléchargé au premier lancement.

Le banc d'essai (`vision.variants` x `vision.methods`) compare les façons de choisir et recadrer les photos sur les mêmes bâtiments
étiquetés : lis `reports/vision_metrics.json` (une cellule `variante/méthode`, intervalle de confiance à 95 %).

## Passer à tout Dubaï
Moissonnage Mapillary par boîtes : ~97 min pour le pilote (3,5 km de côté), donc inenvisageable à l'échelle de la ville.
`python src\04_harvest_media.py --mode vector` utilise les tuiles vectorielles z14 (une requête ~ 2 km). À valider sur le pilote
(le contrôle `10_verify_mapillary` mesure le rappel) avant de passer `media.mapillary_mode: vector` et la zone `dubai`.

## Boucle d'audit (qualité réelle du ML)
Cible : ~300 labels. Chaque nouvel audit améliore la sonde et l'empilement ; garde un échantillon `--strategy random` neuf pour le test final.
    python src\09_audit_sample.py          # génère reports\audit_sample.html (à ouvrir dans le navigateur)
    # choisir la vraie classe de chaque bâtiment, cliquer « Exporter » -> audit_labels.csv
    python src\audit_score.py <chemin>\audit_labels.csv   # exactitude réelle + labels enregistrés dans labels\human_labels.csv
Les labels humains (`labels/human_labels.csv`, versionné dans Git) sont appliqués en priorité par 03 et servent d'exemples à 08.
Mapillary : les tuiles déjà récupérées sont mises en cache ; `python src\04_harvest_media.py --refresh` pour tout refaire.

## Archiver / passer la main
`.\run.ps1 pack` crée `..\DXB_ATLAS_COMPLET_jj_mm.zip` (code, config, `labels/`, docs ; sans `.venv`, `data`, `logs`, `reports`, `.env`).
Passation vers une nouvelle conversation : voir [docs/HANDOFF.md](docs/HANDOFF.md).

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
