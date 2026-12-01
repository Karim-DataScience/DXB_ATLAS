# Changelog

## 0.2.3
- Correctif des 2 tests ML en échec (scikit-learn 1.9 plante sur les colonnes entièrement vides) : `DropConstant` dans le pipeline.
- Moissonnage Mapillary parallèle (6 requêtes) et reprenable : cache des tuiles (`mapillary_tiles`), `--refresh` pour tout refaire.
  Le pilote Marina prenait 15 min ; un relancement sans changement ne refait aucune requête.
- ML : seuil d'acceptation 0.80, rapport par classe, avertissements si le modèle accepte presque tout.
- Contrôles qualité : part classée par ML, couverture photo des bâtiments.
- Boucle d'audit : `09_audit_sample.py` (page HTML d'échantillon à vérifier), `audit_score.py` (exactitude réelle + fusion dans
  `labels/human_labels.csv`, appliqué en priorité par 03 et utilisé comme exemples par 08).
- CI : actions mises à jour (checkout, setup-python, gitleaks).

## 0.2.2
- Nouvelle étape optionnelle `08_ml_classify` : classifieur sur la géométrie (aire, compacité, voisinage, hauteur, étages) entraîné
  sur les bâtiments aux tags fiables, validé par validation croisée spatiale, appliqué aux bâtiments « inconnu » (seuil de probabilité).
- Règles : étages, `residential`, amenity/tourism OSM quand `building=yes`.
- README : `Unblock-File` pour run.ps1 ; `.\run.ps1 ml` installe les dépendances ML.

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
