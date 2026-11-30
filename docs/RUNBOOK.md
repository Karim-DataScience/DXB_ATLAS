# Runbook : symptômes, causes, actions

Premier réflexe : `python src\run_pipeline.py --status`, puis chercher le `run_id` dans `logs/atlas.jsonl`.

| Symptôme | Cause probable | Action |
|---|---|---|
| `02` : HTTP 406 Overpass | User-Agent par défaut de `requests` refusé | Corrigé en v0.2 (UA identifiable). Renseigner `ATLAS_CONTACT` dans `.env`. |
| `02` : tous les miroirs en échec | Surcharge Overpass, requête trop lourde | Relancer plus tard ; pour tout Dubaï, utiliser l'extrait Geofabrik. |
| `04` Mapillary HTTP 500 | Tuile trop riche ou panne ponctuelle | v0.2 : retries, puis subdivision automatique de la tuile. Si `failed_tiles` > 0 : couverture partielle (avertissement). |
| `04` Mapillary 401/403 | Token invalide ou révoqué | Régénérer le token sur mapillary.com/dashboard, mettre à jour `.env`. |
| `04` Panoramax = 0 | Pas de couverture dans la zone | Normal ; vérifier sur panoramax.xyz. |
| `05` photos liées = 0 | Aucune photo avec angle de boussole | Vérifier `photos_count` dans `data_quality`. |
| `06` `unknown_class_ratio` élevé | Peu d'attributs Overture | Attendu en V1 ; la segmentation satellite et la file `review_queue` servent à le réduire. |
| `database is locked` | Deux processus ouvrent le .duckdb | Fermer QGIS/Python/DBeaver connectés en écriture. |
| Erreur d'installation d'extension `spatial` | Pas d'accès réseau au premier lancement | Relancer avec réseau ; l'extension est ensuite en cache. |

Un token a fuité (chat, commit, capture) : le révoquer immédiatement, en créer un autre, vérifier `git log -p` si un commit est suspect.
