# PASSATION : dxb-atlas (version 0.7.3, 9 décembre 2026)

## A. Message à coller au début de la nouvelle conversation
```
Tu reprends un projet en cours : dxb-atlas. Objectif réel : produire des PLANS DE DRONE en 3D qui descendent de la cime des tours de Dubaï jusqu'au sol,
avec bâtiments, végétation, routes, eau, puis circulation et foule, pour des vidéos immobilières (Stake Immo Invest). Zone pilote : Dubai Marina.
Je joins l'archive du projet et mes derniers rapports. LIS D'ABORD docs/HANDOFF.md, docs/PLAN.md, docs/SOURCES.md, README.md, CHANGELOG.md et docs/*.md.

Règles de travail :
- Français, direct, chiffré. Windows 11, PowerShell 5.1, venv Python 3.13 (.venv ; ses lanceurs .exe sont cassés : toujours `python -m ...`), RTX 5070 Ti
  (12 Go de VRAM), Blender 5.1.1 (D:\Program Files\Blender Foundation\Blender 5.1\blender.exe), ffmpeg installé. Projet D:\DXB_ATLAS ; dépôt Karim-DataScience/DXB_ATLAS.
- Tu es le chef d'orchestre : quand je dis « Continuer », tu choisis l'étape la plus utile et tu la livres. Une seule question quand une décision m'appartient.
- Tout ce que tu écris est NON TESTÉ tant que je n'ai pas lancé `.\run.ps1 test` puis `.\run.ps1 run` (et Blender pour le rendu). Tu ne peux exécuter ni DuckDB ni Blender :
  teste hors ligne les fonctions pures et dis clairement ce qui ne l'est pas.
- Chaque livraison = zip du projet (sans data/logs/reports/labels/exports) + version + CHANGELOG + commandes PowerShell (test, run, status, git add/commit/push/tag).
- Lis mes logs et captures avant d'agir ; ne devine pas. Sois honnête sur l'incertitude. Jamais de secret dans la conversation.
- Les étiquettes de Claude et de ChatGPT ne sont PAS des étiquettes humaines (labels_tool.py, labels/ai_labels.csv).

Première action : lis la passation, dis-moi en 10 lignes l'état du projet et la priorité n°1, puis fais-la.
```

## B. Où en est le projet (9 décembre 2026)
### Objectif
Plans de drone de la cime des tours jusqu'au sol (bâtiments, végétation, routes, eau, circulation, foule) ; première cible : **Time Place** (Dubai Marina), trouvée dans les données :
classe `tour`, 158 m (OSM/Overture, non vérifié ailleurs), est 181,7 m / nord -220,5 m du centre, rayon 22,8 m. Niveaux de détail et points de contrôle : `docs/PLAN.md`. Sources futures et
niveau de réalisme atteignable : `docs/SOURCES.md`.

### Ce qui marche (validé par ses logs et captures)
- Pipeline 13 étapes en ~4 min, 121 tests au vert (9 décembre). Export `exports/pilot_marina_lod1.glb` : 2 587 bâtiments LoD1 + **sol, eau Overture (151 polygones), routes (3 142) et sentiers (1 517), arbres (518)**, 133 k triangles, 11 Mo.
- `blender/drone_scene.py` : descente en spirale (maths testées), import GLB, ciel, soleil, caméra animée, `--still N`, `--preview`, `--render`, `--tower "nom"` (index de 541 bâtiments nommés),
  `--lonlat/--height/--radius` pour un bâtiment absent. Rendu EEVEE 1080p : ~0,4 s par image (600 images ~4 min). Vidéo : `ffmpeg -framerate 30 -i exports\drone\frame_%04d.png -c:v libx264 -pix_fmt yuv420p video.mp4`.
- `blender/facades.py` : fenêtres procédurales par étage (12 matériaux, 0 échec dans Blender 5.1.1), styles par classe, palette `realistic` (défaut) ou `class` (couleurs de débogage).
  Corrigé en 0.7.3 (non revu dans Blender) : fondu anti-moiré de 500 à 1 500 m (il commençait à 150 m : tours lointaines lisses) ; tours en mur-rideau, villas, chantier sans fenêtres.
- Hauteurs : DEWA (prismes ~2019, 66 % dans la tolérance max(5 m ; 15 %), erreur médiane 8 m) + OSM/Overture ; GBA inutilisable pour les tours.
- Étiquettes : 60 « humaines » (auteur des 60 à confirmer) ; Claude 100 (`ia_claude`), ChatGPT 100 (`audit_100_complete.csv`, **à ré-exporter : fichier vide à l'import**).

### Questions ouvertes
1. **Saut 445 <-> 516 m** du plus haut bâtiment d'un run à l'autre (Six Senses Residences, chantier, 516 m OSM, contre Aeternitas 445 m) sans changement de code ni de l'empreinte des hauteurs connues
   (`known_heights_digest` 56d9c6ffef37 constant). `export_digest` (maintenant au mètre) et `tallest5` (id, nom, hauteur, source des 5 plus hauts) ont été ajoutés pour le localiser : comparer deux runs de sens opposé.
2. Mesure vision 0,37 contre une IA, non applicable ; première classe prometteuse : `villa_maison` (audit ciblé non fait : seulement 14 bâtiments prédits « villa » avec photo).
3. Licences avant publication d'une vidéo promotionnelle : GBA CC BY-NC (retirer ou licencier), DEWA non vérifiée, Mapillary CC BY-SA, OSM/Overture ODbL.
4. FABDEM est CC BY-NC-SA : pour un usage promotionnel, préférer Copernicus DEM GLO-30 (Dubaï est très plat : faible enjeu).

### Prochaines étapes recommandées (ordre)
1. Valider visuellement 0.7.3 (palette réaliste, fondu) puis **rendre Time Place** : `--tower "Time Place" --still 300` puis `--render`.
2. Réalisme des formes : parties de bâtiments (podium + tour) via Overture `building_part` et tags OSM (`roof:shape`, `building:part`), couronnements des ~10-30 tours repères.
3. Rue : circulation et foule (SUMO + instances Blender), mobilier urbain, ciel/HDRI Poly Haven (CC0), matériaux PBR (ambientCG/Poly Haven, CC0).
4. Étiquettes : définitions écrites des classes, arbitrage humain des seuls désaccords, audit ciblé `villa_maison` ; ré-exporter l'audit ChatGPT.
5. 2e zone (Downtown ou JLT) sans changer le code : `--area`.

### Décisions déjà prises (ne pas rediscuter)
- Une hauteur connue (OSM/Overture) n'est jamais remplacée. Les hauteurs GBA sont ignorées par les règles de classe ; `dewa_in_classes: false` tant qu'aucun audit sur des bâtiments sans hauteur connue.
- Une prédiction (ML, vision) n'est écrite dans `class` que si la borne basse de l'IC 95 % de l'exactitude auditée atteint 0,70, mesurée contre des étiquettes HUMAINES.
- Un test qui échoue = on corrige avant de poursuivre ; chaque module = fonctions pures testées.
- Les rapports CSV et `exports/` ne sont pas versionnés.

### Pièges rencontrés (déjà corrigés, à ne pas refaire)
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
