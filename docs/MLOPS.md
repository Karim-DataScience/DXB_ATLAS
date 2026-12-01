# MLOps : phase segmentation satellite

## Principes
1. **Données versionnées avec DVC**, code avec Git : `dvc init`, `dvc add data/raw`, remote (S3, disque réseau, Google Drive).
2. **Chaque entraînement est tracé** : `from mlops_tracking import experiment` (MLflow si installé, sinon `logs/experiments.jsonl`).
3. **Évaluation reproductible** : jeu de validation fixe (quartiers jamais vus à l'entraînement), IoU et F1 par classe
   (bâti, route, végétation, eau), comparés aux emprises Overture comme vérité terrain approchée.
4. **Registre de modèles** : un modèle n'est promu que s'il bat le précédent sur le jeu de validation ; fiche modèle (données, métriques, limites).
5. **Boucle de revue** : la vue `review_queue` liste les bâtiments peu fiables avec le plus de photos ; les corrections manuelles alimentent le jeu d'entraînement suivant.
6. **Surveillance** : à chaque run, comparer la distribution des classes (table `data_quality`) ; une dérive forte déclenche une revue.

## Audit humain (mesure indépendante)
La validation croisée ne mesure la qualité que sur les bâtiments *tagués*. Les bâtiments sans tag étant différents, on audite
un échantillon équilibré de prédictions ML sur photo (`09_audit_sample.py`, `audit_score.py`) : exactitude réelle avec intervalle
de confiance à 95 %, précision par classe prédite. Un modèle n'est utilisé en production que si l'exactitude auditée est jugée suffisante.

## Exemple d'usage
    from mlops_tracking import experiment
    with experiment("segmentation-sat", {"model": "segformer-b2", "tile_px": 512}) as run:
        run.log_metrics({"iou_building": 0.81}, step=10)

## Avant de moissonner l'imagerie
Vérifier la licence de la source : les conditions d'Esri World Imagery n'autorisent en principe pas le moissonnage de masse
ni l'entraînement ; Sentinel-2 (Copernicus) est ouverte mais à 10 m.
