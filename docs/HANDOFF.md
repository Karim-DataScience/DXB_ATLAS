# PASSATION : dxb-atlas (version 0.16.1, 22 décembre 2026)

## A. Message à coller au début de la nouvelle conversation
```
Tu reprends un projet en cours : dxb-atlas. Objectif : produire des PLANS DE DRONE 3D d'un réalisme très élevé sur Dubaï (descente depuis la cime des tours, travellings bas entre les tours)
pour des vidéos immobilières (Stake Immo Invest, ~800 biens ; quartiers les plus fournis : Business Bay, Downtown, Dubai Marina, Dubai Sports City, mais ~60 % des biens sont dispersés dans ~17 autres quartiers).
Zones faites : Dubai Marina (pilote, 10 modèles 3D placés) ; Downtown + Business Bay (zone `downtown_bay`, ingérée, pas encore validée au rendu).
Je joins l'archive du projet, mes derniers logs, captures, reports\tallest.csv et la liste complète de mes biens. LIS D'ABORD docs/HANDOFF.md, docs/ROADMAP_REALISME.md, CHANGELOG.md, docs/SOURCES.md.

Règles de travail :
- Français, direct, chiffré. Windows 11, PowerShell 5.1 (`Unblock-File .\run.ps1` après chaque dézippage ; pas de `&&` ; guillemets SIMPLES autour d'un argument contenant [ ] ou des guillemets doubles,
  ex. 'offset_m=[0.5,-0.5]' ; commencer chaque session par `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8` et redéfinir `$B` et `$H`), venv Python 3.13 (.venv ; toujours `python -m ...` ou `.\.venv\Scripts\python.exe`),
  RTX 5070 Ti (12 Go de VRAM), Blender 5.1.1 (D:\Program Files\Blender Foundation\Blender 5.1\blender.exe), ffmpeg installé. Projet D:\DXB_ATLAS ; dépôt Karim-DataScience/DXB_ATLAS.
- Tu es le chef d'orchestre : quand je dis « Continuer », tu choisis l'étape la plus utile, tu la livres et tu la justifies. Une seule question quand une décision m'appartient.
- Tout ce que tu écris est NON TESTÉ tant que je n'ai pas lancé `.\run.ps1 test`, `.\run.ps1 run` et Blender. Tu ne peux exécuter ni DuckDB spatial ni Blender : teste hors ligne les fonctions pures et dis clairement ce qui ne l'est pas.
- Chaque livraison = zip du projet (SANS data, logs, reports, labels, exports, assets lourds, ni `assets\models\models.json` : c'est mon fichier) + version + CHANGELOG + commandes PowerShell (test, run, rendu)
  + TOUJOURS les commandes git (add -A ; commit -m ... ; push ; tag + push du tag quand c'est validé au rendu).
- Je lance parfois les commandes AVANT d'avoir dézippé : vérifie le nombre de tests passés dans mes logs. Mes rendus successifs écrasent le même fichier : donne des noms uniques (`Copy-Item ... nom_unique.png`).
- Lis mes logs et captures avant d'agir ; ne devine pas. Sois honnête sur l'incertitude. Jamais de secret dans la conversation.
- ML local de préférence (12 Go). Les étiquettes de Claude et de ChatGPT ne sont PAS des étiquettes humaines.
- Sources : ce qui n'est pas à moi, CC0 ou sous licence lue et compatible reste une référence pour l'œil, pas un ingrédient du produit publié. Ne m'aide pas à récupérer en masse des modèles que leur auteur ne propose pas au téléchargement.

Première action : lis la passation, dis-moi en 10 lignes l'état du projet et la priorité n°1, puis fais-la.
```

## B. État du projet (0.16.1)
### Ce qui marche (validé par logs et captures chez l'utilisateur)
- Pipeline 13 étapes (Marina : ~4 min ; `downtown_bay` : ~25 min dont 19 min d'étape vision inutile, à ignorer avec `--skip 11_vision_classify`) : Overture, OSM, DEWA, GBA, Mapillary, Wikidata -> DuckDB -> GLB.
- **Zones** (`config.yaml: areas`) : `pilot_marina` (3,9 x 3,9 km), `downtown_bay` (~5,6 x 5,6 km : Downtown + Business Bay + DIFC + City Walk ; bornes approximatives à vérifier sur une carte), `pilot_downtown`, `dubai` (large). `area_db` : une base DuckDB par zone (downtown_bay a la sienne).
  Lancer : `.\.venv\Scripts\python.exe src\run_pipeline.py --area downtown_bay --skip 11_vision_classify` ; rendre : `drone_scene.py -- --area downtown_bay --tower "..."`.
- **Hauteurs** : OSM/Overture > Wikidata (écrase) ; DEWA ; corrections manuelles `labels\height_overrides.csv` (note SANS virgule). Plafond `export.max_height` = 850 m.
- **Modèles 3D** (`assets\models\<dossier>\model.glb` + `models.json`, outil `src\models_scan.py [--write]`, `src\models_set.py` pour modifier le manifeste sans erreur) : 10 tours de la Marina placées
  (Princess Tower, Marina 101, 23 Marina, Cayan, Ciel, The Torch, Emirates Crown, Marina Crown, Marina Pinnacle, Ocean Heights). Rotation ajustée automatiquement sur l'empreinte : `drone_scene.py --fit-report`, clé `fit: auto`, puis valeurs figées.
  Princess Tower : dôme corrigé par `material_from {"mesh_2": "mesh_3"}` (mesh_2 utilisait un masque noir/blanc comme couleur) ; enseignes de marques réelles masquées (`hide mesh_9, mesh_1`).
- **Environnement** : eau avec dégradé turquoise -> bleu profond selon la distance au rivage (carte cuite par `src\water_depth.py`) et vagues animées (`--static-water` pour les couper) ; ~8 000 palmiers et arbres INVENTÉS dans les pelouses (`src\scatter.py`) ;
  trottoirs de 2,5 m et tirets axiaux sur les routes (décor plausible) ; 600 voitures animées (`src\traffic.py`, `blender\traffic_scene.py`, `--no-traffic`) ; brume ; HDRI ; rampe d'exposition `--exposure-end`.
- **Caméra** : spirale (`--tower`), travelling (`--shot travelling --waypoints`), planificateur de trajet, Cycles (`--engine cycles --samples N --texture-limit 2048`).
- **Outils** : `properties_plan.py` (plan de production par biens), `mly_info.py` (pose SfM Mapillary), `facade_tex.py` / `facade_textures.py` (redressement de façades : en pause), `inspect_glb.py`, `model_fit.py`.
- Tests : ~238 au vert à la 0.16.1 (236 chez l'utilisateur à la 0.16.0). CI GitHub : lint ruff + pytest.

### Mesures de rendu (1080p)
- EEVEE : ~5,1 s par image en animation (120 images = 10,2 min, mesuré trois fois). 20 s de vidéo (600 images) ~ 51 min.
- Cycles 96 échantillons : 20 s / 11 s / 11 s par image FIXE (démarrage de Blender inclus). Coût par image en animation : à mesurer (rendre 15 puis 30 images, soustraire).
- Cycles apporte surtout les ombres douces et le verre transparent de près ; plan haut : peu de différence. Fin au sol trop sombre : essayer `--exposure -0.5 --exposure-end 1.3`.

### À valider / non testé
- Zone `downtown_bay` : première image (`--area downtown_bay --tower "Burj Khalifa"`) vue : la zone se rend (Creek, canal de Business Bay, tours, quartiers bas) mais la cible n'a pas été confirmée (noms anglais ajoutés en 0.16.1 : relancer l'export avec la 0.16.1).
- Hauteurs suspectes dans `downtown_bay` : « Paramount Hotel Midtown » 600 m et « Al Fattan Currency House » 402 m (Wikidata) à vérifier dans `reports\tallest.csv` avant de corriger ; Burj Khalifa était plafonné à 600 m (corrigé : 850).
- Voitures : créées (« 600 voitures sur 537 routes ») mais mouvement jamais vu (la vidéo de test mélangeait d'anciennes images ; corrigé : `--render` supprime les images de numéro > durée).
- Forme grise unie près du dôme sur la `frame_0054` de la Marina : non identifiée. Sommet de Marina 101 : à comparer à la réalité.

### Décisions déjà prises (ne pas rediscuter)
- Une hauteur connue OSM/Overture n'est remplacée que par Wikidata ou une correction manuelle ; GBA ne remplace jamais une hauteur connue (mais en fournit encore 2 552 dans downtown_bay quand rien d'autre n'existe).
- Une prédiction ML/vision n'est écrite dans `class` que si la borne basse de l'IC 95 % atteint 0,70 contre des étiquettes HUMAINES (aujourd'hui 0,46 et 0,09 : jamais appliquée).
- Un test qui échoue = on corrige avant de poursuivre ; modules = fonctions pures testées. CSV, `exports\`, textures, HDRI et GLB ne sont pas versionnés.
- Façades depuis les photos de rue Mapillary : ABANDONNÉ pour les tours (on ne voit que les 30-50 premiers m ; le cap brut se trompe de 24 à 198 degrés ; la pose calculée `computed_rotation` est fiable : R = Rodrigues(vecteur) monde->caméra, repère est-nord-haut / droite-bas-avant, vérifié à 0,1 degré).
  Les vidéos de drone (propres ou sous licence) sont la voie pour les façades et les tours « héros » (COLMAP/GLOMAP, Gaussian Splatting).
- Bateaux : reportés. Voitures : pas prioritaires. Arbres, trottoirs, marquages, voitures = DÉCOR plausible, pas des données (à ne jamais présenter comme la réalité d'un bien précis).
- Six Senses Residences à 84 m (état actuel). Aeternitas (445 m, tour prévue, Wikidata) : décision éditoriale en attente.
- Les enseignes de marques réelles trouvées dans des modèles sont masquées avant toute publication.
- 1080p pour l'instant ; ML local en priorité.

### Pièges rencontrés (déjà corrigés, à ne pas refaire)
- Un paramètre nommé comme une variable locale de `mesh3d.extrude` (`base`) casse les murs : nommer `z0`.
- `UPDATE ... FROM` DuckDB avec plusieurs lignes par cible = choix aléatoire : une ligne par cible, tri explicite.
- Blender ne résout pas les chemins relatifs depuis le dossier courant : partir de `ROOT`. Les modèles de l'export ne retirent la boîte que si leur fichier existe.
- Modèle sans textures = tour creuse ; un matériau « masque » peut être importé comme couleur (bandes noires et blanches) : `material_from`.
- Brume : le sol doit atteindre l'horizon (`ground_margin_m: 30000`, `clip_end` 60 000 m).
- Console PowerShell : accents cassés dans `Select-String` -> messages Blender en ASCII ou `[Console]::OutputEncoding = UTF8`. Variables `$B`/`$H` perdues à chaque nouvelle session.
- Argument PowerShell avec des crochets ou des guillemets : quotes simples ; `models_set.py` accepte `hide=mesh_1,mesh_2` et `material_from=mesh_2:mesh_3` sans guillemets.
- Une virgule dans la note d'une ligne de `height_overrides.csv` = « trop de colonnes » et correction ignorée.
- Nom de fichier de rendu réutilisé : copier chaque image sous un nom unique ; ne jamais assembler `frame_%04d.png` sans `-frames:v N` (anciennes images).
- Les noms Overture sont souvent arabes (`names.primary`) : `pick_name_expr` préfère `names.common['en']`.
- La vision (étape 11) consomme toute la RAM sur une grande zone : l'ignorer (`--skip`).
- Hypothèses non vérifiées présentées comme des faits : annoncer l'incertitude, demander la preuve (capture, requête, sortie console).
- Anciens pièges (venv déplacé, CRLF, DuckDB executemany, Overpass User-Agent, jeton Mapillary masqué, `audit_score --source`, McNemar...) : voir CHANGELOG et `docs/HANDOFF_0.11.0.md`.

### Questions ouvertes
1. **Usage commercial** : l'utilisateur avait déclaré « non commercial » (GBA CC BY-NC acceptable) ; une vidéo promotionnelle pour Stake Immo Invest peut être commerciale : à confirmer (si oui : écarter GBA, 2 552 hauteurs dans downtown_bay).
2. **Licences des modèles 3D** (10 chargés, ~65 disponibles chez l'utilisateur) : source + licence non notées ; sans cela ils restent des références pour l'œil. Princess Tower : fichier d'origine douteux (Sketchfab payant).
3. Liste complète des biens à fournir (`labels\properties.tsv`, colonnes Bien, Ville, Source, Prix, Statut, Dernier scrape) -> `properties_plan.py` ; les quartiers à géolocaliser y sont listés.
4. Vidéo de référence « Dubai by drone » (Drone Snap, CC selon l'utilisateur) : vérifier la licence affichée (CC BY = attribution) ; usage prévu : référence de réalisme.
5. Modèles ComfyUI installés (Flux ? SDXL ? vidéo ?) pour une passe de réalisme IA sur les rendus (SDXL + ControlNet profondeur est le plus sûr en 12 Go).
6. Autorisation de vol drone à Dubaï (Dubai Civil Aviation Authority) avant toute captation pour photogrammétrie.
7. Marina Heights (« douteux » 0,82), Marina Pinnacle (IoU 0,56, décalage 6,5 m : mauvaise empreinte ?), tours rondes (23 Marina, Ciel, Marina 101, Torch : IoU plat 0,4-0,58 : écart de taille, pas de rotation).

### Prochaines étapes recommandées (ordre)
1. Relancer `downtown_bay` avec la 0.16.1 (`--skip 11_vision_classify`, ~6 min), rendre le Burj Khalifa, vérifier les bornes de la zone et corriger les hauteurs suspectes (`tallest.csv`).
2. Lancer `properties_plan.py` sur la liste complète : fixer les zones et les immeubles prioritaires (6 biens actifs sur 35 dans downtown_bay, 1 seul dans la Marina ; 60 % dispersés).
3. Ajouter les modèles 3D de Downtown (dossier par tour, `models_scan --write`, `--fit-report`, figer rotation/décalage, `SOURCES.txt` par dossier).
4. Lumière : Cycles, `--exposure-end 1.3`, coût par image ; décider EEVEE (aperçus) / Cycles (finals).
5. Variété des ~2 500 bâtiments génériques (façades, toits) : c'est le plus gros écart visuel avec les vidéos de référence.
6. Outil « par bien » : CSV -> plan de caméra -> rendu -> vidéo (industrialiser les ~800 biens), avec file de rendu nocturne.
7. Bateaux (marinas), lampadaires, piétons ; vérifier le mouvement des voitures.
8. Deux tours « héros » par photogrammétrie (captation propre, 70 % de recouvrement) ou modèles achetés ; passe de réalisme ComfyUI sur le contexte (pas sur le bien promu).
9. Nettoyage des licences et page de crédits avant publication.

### Commandes utiles (PowerShell)
```powershell
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
cd D:\DXB_ATLAS ; Unblock-File .\run.ps1
$B = "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
$H = "assets\hdri\kloofendal_48d_partly_cloudy_puresky_2k.hdr"
.\run.ps1 test ; .\run.ps1 run                                                     # Marina
.\.venv\Scripts\python.exe src\run_pipeline.py --area downtown_bay --skip 11_vision_classify
python src\models_scan.py [--write] ; python src\models_set.py rotation_deg=45.0 'offset_m=[0.0,0.0]' fit=null "Princess Tower"
python src\properties_plan.py labels\properties.tsv
& $B -b --python blender\drone_scene.py -- --tower "Princess Tower" --still 42 --hdri $H --exposure -0.5 --sun 1.5
& $B -b --python blender\drone_scene.py -- --area downtown_bay --tower "Burj Khalifa" --still 42 --hdri $H --exposure -0.5 --sun 1.5
& $B -b --python blender\drone_scene.py -- --tower "Princess Tower" --duration 4 --render --engine cycles --samples 96 --texture-limit 2048 --hdri $H --exposure -0.5 --exposure-end 1.3 --sun 1.5
ffmpeg -y -framerate 30 -i exports\drone\frame_%04d.png -frames:v 120 -c:v libx264 -pix_fmt yuv420p exports\drone\video.mp4
```
Options utiles de `drone_scene.py` : `--engine cycles`, `--exposure-end`, `--fit-report`, `--hide-mesh`, `--opaque-mesh`, `--flip-mesh`, `--material-from`, `--no-models`, `--no-traffic`, `--cars-per-km`, `--static-water`, `--no-haze`, `--pitch`, `--look-ahead`, `--duration`, `--palette class`.

### Archiver le projet (PowerShell, depuis D:\)
```powershell
cd D:\
tar -a -c -f DXB_ATLAS_COMPLET_22_12.zip --exclude .venv --exclude data --exclude logs --exclude reports --exclude mlruns --exclude models --exclude .git --exclude __pycache__ --exclude .ruff_cache --exclude .pytest_cache --exclude .env --exclude "*.duckdb" --exclude "*.parquet" --exclude "*.npz" --exclude "*.log" --exclude "*.hdr" --exclude "*.glb" --exclude "*.png" --exclude "*.jpg" --exclude "*.bak" DXB_ATLAS
```
À joindre en plus : `reports\tallest.csv`, `reports\parts_used.csv`, `reports\land_used.csv`, `labels\properties.tsv` (liste complète des biens), `logs\pipeline_runs.jsonl`, la sortie de `.\run.ps1 test` et de `run`, et les captures récentes (`still_*`, `dt_still_*`).
`assets\models\models.json` : à fournir à part si tu veux que je le relise (il n'est pas dans mes zips).

### Checklist de sécurité et d'hygiène
- [ ] Régénérer le jeton Mapillary s'il a été collé dans une conversation ; le garder dans `.env`.
- [ ] `git ls-files | findstr /i "\.env \.hdr \.glb"` ne doit renvoyer que `.env.example`.
- [ ] Sauvegarder hors dépôt : `labels\*.csv`, `assets\` (textures, HDRI, modèles, `models.json`), `data\*.duckdb`.
- [ ] Une ligne `SOURCES.txt` (URL + licence) par dossier de modèle 3D avant toute publication.
- [ ] Masquer toute marque ou enseigne réelle présente dans un modèle.
