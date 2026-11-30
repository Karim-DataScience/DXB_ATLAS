# Changelog

## 0.2.1
- Correctif OSM `KeyError: 'lon'` : requête arbres en `out body` ; chaque couche OSM est isolée (statut « dégradé » au lieu d'un échec).
- Constat sur le pilote Marina : Overture reprend déjà les emprises OSM (0 bâtiment OSM ajouté) ; les tags OSM
  (classe, nom, hauteur, étages) enrichissent maintenant les bâtiments Overture (`enrich_from_osm`).
- Classes supplémentaires (annexes OSM, équipements publics), détection du token d'exemple, Dependabot groupé.

## 0.2.0
- Correctif Overpass 406 : User-Agent identifiable, miroirs de secours.
- Correctif Mapillary 500 : retries, tuiles adaptatives, erreurs par tuile, token masqué dans les logs.
- Classification : règles sur l'aire et la hauteur, colonne `class_method`, classes `annexe` et `immeuble_indetermine`.
- Ajout : logs JSON + suivi des runs, contrôles qualité, manifeste, orchestrateur, tests, CI, Docker, pre-commit, runbook, suivi MLOps.

## 0.1.0
- Premier pipeline : Overture, OSM, Mapillary, Panoramax, Wikidata, liaison photo -> bâtiment.
