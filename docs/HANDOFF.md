# PASSATION — dxb-atlas (version 0.7.2, 9 décembre 2026)

## A. Message à coller au début de la nouvelle conversation
```
Tu reprends un projet en cours : dxb-atlas, un atlas spatial open data de Dubaï (bâtiments, routes, arbres, photos de rue, monuments,
hauteurs), classifié et relié entre sources. Je te joins l'archive du projet (code, config, docs, labels humains) et mes derniers
résultats. LIS D'ABORD docs/HANDOFF.md, README.md, CHANGELOG.md et docs/*.md : tout le contexte, les décisions et les pièges y sont.

Règles de travail :
- Réponds en français, de façon directe et chiffrée. Je suis sous Windows 11, PowerShell 5.1, venv Python 3.13 (.venv), GPU RTX 5070 Ti
  portable (12 Go VRAM), 32 Go de RAM. Projet : D:\DXB_ATLAS ; dépôt GitHub Karim-DataScience/DXB_ATLAS.
- Tu es le chef d'orchestre : quand je dis « Continuer », tu choisis l'étape la plus utile et tu la livres. Je ne veux pas de questions
  inutiles ; une seule question quand une décision m'appartient (licence, priorité).
- Tu ne peux ni exécuter DuckDB ni accéder à mon réseau : tout ce que tu écris est NON TESTÉ tant que je n'ai pas lancé
  `.\run.ps1 test` puis `.\run.ps1 run`. Ne prétends jamais le contraire. Teste hors ligne ce qui est testable (fonctions pures).
- Chaque livraison = une archive zip du projet (sans data/logs/reports/labels), un numéro de version, un CHANGELOG, et les commandes
  PowerShell exactes : test, run, status, puis git add / commit / push / tag.
- Je te renvoie mes logs et rapports (pipeline_runs.jsonl, reports/*.json|csv). Lis-les avant d'agir ; ne devine pas ce qu'ils contiennent.
- Sois honnête sur l'incertitude (intervalles de confiance, baseline, effectifs). Pas d'optimisme sur 48 labels.
- Jamais de secret dans le code, les logs ou la conversation. Mon jeton Mapillary a été collé dans une ancienne conversation : il doit être régénéré.

Première action : lis la passation, dis-moi en 10 lignes ce que tu as compris de l'état du projet et de la priorité n°1, puis
fais-la.
```

## B. Contexte détaillé

### Objectif
Atlas de Dubaï à partir de sources ouvertes : empreintes et hauteurs de tous les bâtiments, classes (tour, villa, immeuble, commercial…),
routes, arbres, photos de rue reliées aux façades, monuments Wikidata, puis rendu 3D (Blender / glTF). Usage **non commercial**
(confirmé : vidéos immobilières Stake Immo Invest, projet perso). Zone pilote : Dubai Marina (55.125,25.065 → 55.160,25.100), 2 658 bâtiments.

### État du code (tags poussés : v0.2 … v0.5.0 ; v0.5.2 poussé ; v0.6.0 poussé ; v0.6.1 poussé ; v0.6.2 poussé ; v0.6.3 poussé ; v0.6.4 poussé ; v0.6.5 poussé ; v0.6.6 poussé ; v0.6.7 poussé ; v0.6.8 poussé ; v0.6.9 poussé ; v0.7.0 poussé ; v0.7.1 poussé ; v0.7.2 à pousser)
| Étape | Rôle | Statut sur le pilote |
|---|---|---|
| 01_ingest_overture | bâtiments + routes Overture (CLI `overturemaps`) | ok, en cache |
| 02_ingest_osm | OSM via Overpass (bâtiments, routes, arbres) | ok, en cache ; Overpass exige un User-Agent |
| 03_build_db | fusion Overture+OSM, aire, classes par règles, labels humains | ok |
| 12_ingest_heights | hauteurs GlobalBuildingAtlas (GBA) | ok, voir mesures |
| 13_ingest_dewa | hauteurs de toit de la couche 3D DEWA (SLPK) | calibré (v0.5.2) : 0,667 dans max(5 m ; 15 %), borne basse 0,617 ; 1 780 hauteurs DEWA |
| 14_export_3d | emprises extrudées -> GLB / OBJ (Blender) | validé visuellement dans Blender 5.1 (2 658 bâtiments, 47 712 triangles, 4 Mo) ; chevauchements mesurés en 0.6.1 |
| 04_harvest_media | Mapillary (mode `vector` : tuiles z14), Panoramax, Wikidata | ok : 415 533 photos |
| 10_verify_mapillary | contrôle d'intégrité (rappel sur petites tuiles) | 100 % |
| 05_link_media | photo -> façade (rayon cap+position), monument -> bâtiment | 171 836 photos liées, 1 642 bâtiments avec photo |
| 11_vision_classify | CLIP ViT-L/14, 4 variantes de photos x zero-shot/sonde, comparaison appariée | ~60 % sur 48 labels, non appliqué |
| 08_ml_classify | classifieur sur la géométrie | non appliqué (audit 17 %) |
| 06_quality_checks / 07_manifest | contrôles + traçabilité | ok |
Outils manuels : `run_pipeline.py --status|--steps|--area`, `09_audit_sample.py`, `audit_score.py`, `fetch_gba.py`, `inspect_slpk.py`.
Fichiers clés : `config.yaml` (zones, seuils, variantes, chemins), `src/common.py` (logs JSON, secrets masqués, `step()`), `src/logic.py`
(SQL testable : classification, liaisons, hauteurs), `labels/human_labels.csv` (**données précieuses, versionnées**).

### Résultats à connaître
- **Classes** : 60 % des bâtiments restent `inconnu` (1 592 / 2 658).
- **ML géométrique** : 86 % en validation croisée mais **17 % (IC 9-28 %)** à l'audit humain (60 bâtiments) : biais de sélection.
- **Vision** (48 bâtiments étiquetés appariés) : meilleure cellule 60 % (zero-shot, 3 photos proches) contre 41,7 % pour « toujours autre » ;
  **aucun écart entre variantes n'est significatif**. Sur les 28 vrais bâtiments : zero-shot 32 %, sonde 46-54 % (tours 10-11/13). Le
  recadrage sur le bâtiment visé et la pondération par visibilité n'ont pas aidé (la pondération a nui).
- **Labels humains** : 60 (23 « autre », 15 tours, 9 immeubles, 6 villas, 5 commerces, 2 chantiers). Signification de « autre » = à
  clarifier (« bâtiment non visible sur la photo » ou « autre type » ?). L'audit de 100-150 bâtiments n'a pas été fait (l'ancien CSV est relu).
- **GBA vs hauteurs connues** (338 bâtiments) : 0-12 m biais +0,9 / MAE 3,2 ; 12-50 m biais -0,2 / MAE 12,8 ; 50-100 m biais -30 ;
  plus de 100 m biais -99 m. Fiable sous ~50 m, inutilisable pour les tours.
- **DEWA** (`Rooftops3_WM`, 3DObject I3S 1.6, EPSG:3857, 5 232 nœuds, **un seul attribut OBJECTID** : la hauteur est dans la géométrie) :
  21 444 facettes sur le pilote, 2 149 bâtiments couverts. Le z absolu (centre du nœud + z) colle à la hauteur : erreur médiane 8,6 m,
  64 % dans max(5 m ; 15 %) sans étalonnage. Le R2 de 0,65 était faussé par ~10 % de paires aberrantes (tours dont le sommet manque,
  podiums, étiquettes OSM douteuses). v0.5.2 : régression robuste + validation croisée ; `dewa_in_classes: false`.
  Faiblesses mesurées : tours > 100 m (22/182 sous-estimées de > 40 m), bande 12-50 m (18 % dans la tolérance).
- **Mapillary** : les requêtes par boîtes renvoyaient des résultats partiels (rappel 32 %) ; les tuiles vectorielles z14 sont complètes.

### Décisions déjà prises (ne pas rediscuter)
- Une hauteur connue (OSM/Overture) n'est jamais remplacée. Les hauteurs GBA sont **ignorées par les règles de classe**.
- Une prédiction (ML, vision) n'est écrite dans `class` que si la **borne basse de l'IC 95 % de l'exactitude auditée atteint 0,70**.
- Les labels humains ont priorité absolue (`class_method = human`), réappliqués après tout reclassement.
- Un test échoue = on corrige avant de poursuivre ; chaque module = fonctions pures testées.

### Backlog priorisé
1. **DEWA** : couche de prismes (murs 82 %), millésime ~2019 confirmé (22 tours récentes absentes) ; v0.6.4 a testé les estimateurs de hauteur de prisme : aucun gain (base à z = 0, hauteur = altitude du toit), régression 516 m corrigée en 0.6.5. Prochaine étape probable : export direct des prismes DEWA (parties podium + tour) complété par Overture pour les bâtiments récents. (calibré, marge de 0,017 sur la borne 0,60) : comprendre les tours sous-estimées (sommet absent :
   dédoublonnage « nœud le plus profond » par fid ? facettes hors emprise ?). Auditer des bâtiments SANS hauteur connue avant
   `dewa_in_classes: true`. Terrain (FABDEM) pour le décalage au sol à l'échelle de la ville.
2. **Audit humain** (100 faits le 7 décembre : vision 0,37 ; seule `villa_maison` prometteuse ; 2 jeux d'étiquettes à 55 % d'accord : fixer des définitions de classes écrites avant d'en auditer plus). Étape suivante : `09_audit_sample.py --pred villa_maison --n 30` puis `audit_score.py --source vision` ; si >= 28/30, porte par classe dans 11. Ancien texte : `09_audit_sample.py --n 100` -> étiqueter dans le navigateur -> `audit_score.py` ; viser 300 labels ; fixer la définition de « autre ».
3. **Export 3D** : livré en v0.6.0 (GLB/OBJ). Reste : ouvrir dans Blender et juger le rendu, terrain FABDEM, CityJSON, découpage par quartier.
4. **Passage à l'échelle** (Dubaï entier) : Overture via CLI sur l'emprise `dubai`, OSM via extrait Geofabrik (pas Overpass), Mapillary en
   tuiles vectorielles (~1 100 tuiles), GBA (tuile déjà couverte), DEWA (couvre l'émirat) ; traiter par quartiers ; taille de la base.
5. **Satellite** (objectif d'origine : routes, arbres, bâtiments par segmentation) : Sentinel-2 (10 m) ; attention, les conditions d'Esri
   World Imagery interdisent le moissonnage de masse et l'entraînement.
6. Plus tard : KartaView (non intégré), Panoramax (aucune couverture), images Commons, MLflow/DVC, Docker, dépôt public (licences).

### Pièges rencontrés (déjà corrigés, à ne pas refaire)
- OBJECTIF RÉEL (dit le 8 décembre) : plans de drone de la cime des tours au sol avec bâtiments, végétation, routes, eau, circulation, foule : voir `docs/PLAN.md` (niveaux de détail, plans de contrôle S0-S3).
- audit_labels_100.csv = étiquettes de Claude ; audit_100_complete.csv = étiquettes de ChatGPT (dit par l'utilisateur) : annotateurs IA, pas des humains.
- Un label n'est « humain » que s'il vient d'un humain. Claude, ChatGPT ou un modèle local = annotateur IA (`audit_score.py --labeler ia_xxx`, `labels_tool.py`). Plan : `docs/PLAN.md`.
- `audit_score` ne doit jamais supposer la source : sans colonne `source`, passer `--source vision|ml` (sinon la porte du ML géométrique est écrasée).
- Le venv a été déplacé : ses lanceurs `.exe` (overturemaps.exe, pytest.exe, pip.exe...) pointent vers l'ancien chemin et échouent ; toujours `python -m ...` ou recréer le venv.
- Dans PowerShell 5.1, `Get-Content` lit en ANSI : les accents/arabe d'un CSV UTF-8 s'affichent déformés sans que le fichier le soit (`-Encoding UTF8`).
- Ne pas attribuer un changement de résultat à la dernière modification sans le contre-test : en 0.6.5 j'ai « corrigé » 516 m en revenant à `z_abs_max` et le 516 est resté (cause inconnue, voir CHANGELOG 0.6.6 ; `reports\\tallest.csv`).
- Ne jamais laisser un ex æquo (au 6e chiffre) sur les paires connues choisir un estimateur plus risqué : il peut diverger sur les bâtiments sans hauteur connue (v0.6.4 : 445 -> 516 m). Charge de la preuve >= 0,01.
- Une métrique de validation croisée doit être indépendante de l'ordre des lignes SQL (trier, graines fixes) : sinon la porte qualité bascule d'un run à l'autre.
- `dewa_vs_known.csv` ne doit contenir que les hauteurs OSM/Overture : une fois DEWA calibré, y inclure les lignes `dewa` le rend circulaire.
- Régression de Huber : ne pas ré-estimer l'échelle MAD à chaque itération (dérive) ; partir de Theil-Sen, échelle fixée.
- Les rapports CSV ne sont pas versionnés (fins de ligne CRLF = commits de 2 000 lignes sans contenu).
- PowerShell : `Unblock-File .\run.ps1` ; `&&` et `export` n'existent pas ; variables d'environnement via `$env:`.
- DuckDB 2.0 : `executemany` ligne par ligne = ~4 ms/ligne (utiliser Arrow, `register` sur un curseur) ; `ORDER BY random()` interdit dans
  une fenêtre ; `fetchone()` non consommé bloque `register()` ; une connexion = un seul processus en écriture.
- Overpass : 406 sans User-Agent ; nœuds : `out body`. Mapillary : grosses tuiles = lentes et partielles ; token masqué dans les logs.
- Windows cp1252 : le script officiel GBA imprime des emoji (UTF-8 forcé) ; `produce_lod1.py` exige `fiona`.
- `07_manifest` : ne hacher que des fichiers (data/raw contient des dossiers).
- scikit-learn 1.9 plante sur des colonnes entièrement vides ; les classes dérivées des étages ne doivent pas servir d'exemples (fuite).
- Une comparaison de variantes sur 48 labels ne prouve rien : utiliser McNemar (déjà dans `vision_metrics.json`) et la baseline majoritaire.

### Archiver le projet (PowerShell, depuis D:\)
Code seul, à joindre à une conversation (garde `labels\`, `config.yaml`, `docs\` ; exclut données, venv, secrets) :
```powershell
cd D:\
tar -a -c -f DXB_ATLAS_COMPLET_05_12.zip --exclude .venv --exclude data --exclude logs --exclude reports --exclude mlruns --exclude models --exclude .git --exclude __pycache__ --exclude .ruff_cache --exclude .pytest_cache --exclude .env --exclude "*.duckdb" --exclude "*.parquet" --exclude "*.npz" --exclude "*.log" DXB_ATLAS
tar -tf DXB_ATLAS_COMPLET_05_12.zip | findstr /i "\.env human_labels"     # doit montrer human_labels.csv et AUCUN .env
```
Raccourci : `.\run.ps1 pack` (crée `..\DXB_ATLAS_COMPLET_jj_mm.zip`).
Sauvegarde avec les données (base DuckDB, caches d'embeddings, fichiers bruts ; sans le cache d'images Mapillary re-téléchargeable) :
```powershell
tar -a -c -f DXB_ATLAS_BACKUP_05_12.zip --exclude .venv --exclude mapillary --exclude __pycache__ --exclude .ruff_cache --exclude .pytest_cache --exclude .env DXB_ATLAS
```
(`.env` à sauvegarder à part, dans un gestionnaire de mots de passe. Au-delà de quelques Go : `tar -czf DXB_ATLAS_BACKUP_05_12.tar.gz ...`.)
À joindre en plus à la nouvelle conversation (petits fichiers) : `reports\vision_metrics.json`, `reports\dewa_vs_known.csv`,
`reports\quality_latest.md`, `logs\pipeline_runs.jsonl`, et la sortie de `.\run.ps1 status`.

### Checklist de sécurité et d'hygiène
- [ ] Régénérer le jeton Mapillary (collé dans une conversation), le mettre dans `.env` (jamais versionné).
- [ ] `git ls-files | findstr /i "\.env"` ne doit rien renvoyer ; gitleaks tourne dans la CI.
- [ ] Licences : GBA hauteurs CC BY-NC 4.0 (non commercial, citer Zhu et al. 2025) ; Mapillary CC BY-SA ; OSM/Overture ODbL ;
      **couche DEWA : conditions d'utilisation à vérifier avant toute redistribution** (service ArcGIS public, pas forcément open data).
- [ ] Sauvegarder `labels/human_labels.csv` (commité) et `data/dubai_atlas.duckdb` + `data/media/emb_*.npz` (caches coûteux).
- [ ] Fermer les PR Dependabot redondantes ; vérifier la CI après chaque push.
