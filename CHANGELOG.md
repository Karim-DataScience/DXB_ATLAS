# Changelog

## 0.35.0
- Contours de résidence (ex. BLVD Heights, The Lofts, 29 Boulevard) : ils étaient montés en bloc plein à la hauteur de leurs tours. Ramenés à un socle de 24 m (valeur choisie).

## 0.34.0
- **Tours sur socle large** : quand une partie montant à 90 % de la hauteur couvre 30 à 70 % de l'emprise, on dessine un socle de 24 m puis la tour (avant : l'emprise entière jusqu'au sommet).
- Il Primo et Address Sky View repris d'après photos : forme, couleur du relief, texture (motif dessiné, remplaçable par ComfyUI).
- Formes : fente ou arête centrale (`fente_m`, `fente_prof`, `fente_azimut`), écartement des ailettes, couleur du relief, anneaux sur les passerelles.

## 0.33.0
- Socles trop hauts : une grande emprise à hauteur estimée (GBA, DEWA) portant une tour d'au moins 100 m est ramenée à 24 m (valeur choisie, pas mesurée).

## 0.32.0
- Formes : angles arrondis, balcons ondulés, profil libre, couronne en arc brisé (`lancette`) ; `reports/formules.md` donne la formule de chaque tour nommée.
- Façades texturées : relief et brillance tirés de l'image. Description libre par tour (`formes.csv`) pour sa texture.

## 0.31.0
- **Formes des tours** (`src/shapes.py`, `labels/formes.csv`, `docs/FORMES.md`) : dalles en saillie, ailettes, retraits, fuselage, torsion, 7 couronnements. Relief par défaut pour toute tour de 60 m et plus.
- `formes.csv` prérempli pour quelques tours, de mémoire, non vérifié.

## 0.30.0
- Textures : Z-Image Turbo utilisé s'il est installé (sinon SDXL) ; étages mesurés dans l'image pour fixer l'échelle ; raccord sans miroir.
- NON TESTÉ : Z-Image sur un vrai ComfyUI.

## 0.29.1
- ComfyUI : les modèles audio, 3D et détourage sont ignorés ; `--model` devient facultatif ; message clair quand aucun modèle d'image n'est installé.

## 0.29.0
- **Textures ComfyUI** (`src/comfy_textures.py`, `docs/COMFY.md`) : une façade générée par tour d'après sa fiche, sans clic. Les façades photo restent prioritaires.
- `docs/FORMES.md` : étude de la fidélité des formes.
- NON TESTÉ : un vrai ComfyUI (testé avec un serveur simulé).

## 0.28.1
- Correction : `photo_textures.py fetch` plantait à l'ouverture de la base (`read_only` inconnu). Test de bout en bout ajouté.

## 0.28.0
- **Façades photo** (`src/photo_textures.py`, `docs/PHOTOS.md`) : photos Mapillary choisies par tour, clic de 4 coins, redressement, texture appliquée au bâtiment.
- Tunnels OSM (couche < 0) retirés des routes dessinées en surface.
- NON TESTÉ : le téléchargement Mapillary, la page de clic dans un navigateur réel, la scène réelle.

## 0.27.0
- Grands blocs : toiture en zones peu contrastées avec édicules, vitrage en bandeaux, teinte sable à la place du gris clair. Décor inventé, pas relevé.
- NON TESTÉ : la scène réelle.

## 0.26.0
- Grands blocs (emprise de 2 500 m² et plus, ou 6 000 m² au-dessus de 60 m) : façade « socle » à larges baies, en beige, crème ou gris clair au lieu du blanc.
- `reports/big_blocks.csv` : blocs de 40 m et plus, pour contrôler leur hauteur.
- NON TESTÉ : la vraie base et la scène réelle.

## 0.25.0
- Fiches : bandeaux moins contrastés (effet « zèbre »), blanc et bleus moins saturés.
- Sol : teinte sable chaude (`POLY_TINT` dans `blender/surfaces.py`).
- NON TESTÉ : la vraie texture Poly Haven et la scène réelle.

## 0.24.0
- **Tours sur socle** : quand les parties d'un bâtiment (couverture < 70 %) montent à 60 m ou plus et dépassent sa hauteur de 30 %, l'export dessine le socle puis les tours. Avant, seul le socle était dessiné.
- `labels/fiches_tours.csv` prérempli : hauteurs (Wikipedia, « List of tallest buildings in Dubai ») et façades proposées, non vérifiées (colonne note).
- NON TESTÉ : la vraie base, le rendu de la scène réelle.

## 0.23.0
- **Fiches des tours** (`src/fiches.py`, `labels/fiches_tours.csv`, `.\run.ps1 fiches`) : hauteur vérifiée, style (6 choix) et couleurs, bâtiment par bâtiment. Voir `docs/FICHES.md`.
- L'export applique les fiches (maillage « fiche~style~mur~vitre ») et écrit `exports/<zone>_towers.json` (bâtiments de 40 m et plus, nommés ou non).
- 6 tests. Façades des 6 styles rendues dans Blender 5.1.2 (module `bpy`, scène d'essai, CPU). NON TESTÉ : la scène réelle, OptiX, PowerShell, la vraie base.

## 0.22.1
- **0.22.0 rendue** : 11 905 arbres et arbustes, surfaces sans échec ; pelouses brunes, sol rosé à motif répété, images en 67 à 92 s (13 s avant).
- Pelouses de nouveau procédurales (vert plus profond) ; textures désaturées, chaussée assombrie ; au-delà de 150 à 700 m elles fondent vers leur couleur moyenne.
- Cycles garde la géométrie d'une image à l'autre (`use_persistent_data`). NON TESTÉ dans Blender.

## 0.22.0
- **Matières Poly Haven** pour le sol, les zones bâties, les routes, les sentiers, les places, les plages et les pelouses.
- **Arbres instanciés** (`blender/vegetation.py`) : palmiers procéduraux à folioles (`src/palm.py`), arbres et arbustes Poly Haven. Il faut relancer l'export. NON TESTÉ dans Blender.

## 0.21.0
- **0.20.0 validée** : vidéo Cycles de 600 images par `render.ps1`, environ 1 h de rendu hors mise en veille.
- **Relief des toits** (`src/rooftops.py`, `export.roof_details`) : acrotères et édicules sur les toits d'au moins 8 m et 120 m² de la zone détaillée. Décor inventé. Il faut relancer l'export.
- **Sol moins uni** (`blender/ground_variation.py`) : taches claires et sombres de 140 m sur le sol, les zones bâties, les places et les pelouses.
- `docs/PASSATION_UE5.md` : état du module et étude Unreal Engine 5.8, pour la prochaine discussion. Toits et sol NON TESTÉS dans Blender.

## 0.20.0
- **0.19.0 rendue chez l'utilisateur** : 252 tests, 13 maillages marqués ; variations convaincantes, mais toitures mouchetées vues de haut et stores trop contrastés.
- Stores plus discrets (11 %), blocs techniques moins nombreux et effacés au-delà de 800 m.
- **`render.ps1` + `shots.json`** : un plan = une entrée ; `-Mode images` (contrôle) ou `-Mode video` (MP4 final en Cycles). NON TESTÉ.

## 0.19.0
- **0.18.0 validée chez l'utilisateur** : 249 tests, soleil à 48° d'élévation, ombres cohérentes avec le ciel.
- **Variations par bâtiment** (`src/islands.py`, `blender/facades.py`) : teinte des murs et du vitrage, stores sur 18 % des fenêtres, toitures grises ou beiges avec blocs techniques. `--no-variation` pour l'ancien rendu. NON TESTÉ dans Blender.

## 0.18.0
- **Cycles validé chez l'utilisateur** (images 200 et 560) : reflets et contrastes meilleurs qu'EEVEE, retenu pour le rendu final.
- **Soleil aligné sur le ciel HDRI** (`src/sunpos.py`) : il avait une orientation fixe, sans lien avec le soleil visible dans le ciel. `--no-sun-align` pour l'ancien comportement. 3 tests ; NON TESTÉ dans Blender.

## 0.17.2
- **0.17.1 validée** : couronne dessinée (18 292 bâtiments), images 150 / 300 / 450 bonnes ; l'image 560 était collée à une façade.
- La spirale signale les bâtiments qu'elle traverse (comme le travelling) ; nouvelle option `--start-deg`. NON TESTÉ dans Blender.

## 0.17.1
- **La couronne de la 0.17.0 n'était pas dessinée** : l'export relisait la base après l'avoir fermée (`Connection already closed`). La lecture a lieu avant la fermeture.
- Test de bout en bout `tests/test_context_e2e.py` (données synthétiques au format Overture).

## 0.17.0
- **0.16.3 validée au rendu** (`dt_still_42_v0163.png`) : Burj Khalifa entier, flèche sans bandes, aucun modèle mal placé.
- **Couronne de contexte** : 2,5 km de bâtiments simplifiés et de grandes routes autour de la zone (`src/fetch_context.py`, `src/context.py`, `export.context_margin_m`). Décor lointain, hauteurs Overture seules. 3 tests ; lecture DuckDB et rendu NON TESTÉS.

## 0.16.3
- **0.16.2 vérifiée chez l'utilisateur** : 240 tests, Paramount sortie du classement des 20 plus hauts, Burj Khalifa 828 m.
- **Modèles 3D de la Marina posés dans Downtown** : la recherche partielle envoyait « 23 Marina » sur « Address Dubai Mall (2009-2023) », « Marina 101 » sur « ... 1011B » et « Marina Crown » sur « Canal Crown ». Un modèle exige maintenant le nom exact.
- **Flèche du Burj Khalifa rayée** : les parties étroites (< 8 m) et hautes (>= 100 m) vont dans le matériau `fleche`, sans fenêtres.
- **Cadrage** : `--aim-height` limite la hauteur visée en spirale. NON TESTÉ dans Blender.

## 0.16.2
- **Hauteurs Wikidata lues sans leur unité** : `wdt:P2048` rendait le nombre brut, donc des pieds lus comme des mètres. « Paramount Hotel Midtown » sortait à 850 m (plafond) ; hauteur publiée par le CTBUH : 258 m (846 pieds). La requête demande maintenant la valeur normalisée en mètres (`psn:P2048`, meilleur rang) ; plusieurs valeurs : la plus grande, de façon déterministe. `logic.wikidata_query` / `logic.wikidata_rows`, 2 tests. NON TESTÉ contre le serveur Wikidata.
- Il faut relancer tout le pipeline (l'étape 03 repart des sources) : l'étape 05 seule garderait l'ancienne hauteur si la nouvelle manque.
- `pyproject.toml` : version 0.11.0 -> 0.16.2.
- **Passation réécrite** (`docs/HANDOFF.md`, état 0.16.1) pour reprendre dans une nouvelle conversation : message à coller, état, décisions, pièges, questions ouvertes, étapes, commandes, archivage. Ancienne version conservée : `docs/HANDOFF_0.11.0.md`.
- Premier rendu de `downtown_bay` (`dt_still_42.png`) : la zone se rend (Creek, canal de Business Bay, quartiers bas) ; une dalle très haute (~600 m) domine l'image et la cible n'est pas confirmée (noms anglais seulement en 0.16.1) ; hauteurs suspectes à vérifier dans `reports\tallest.csv`.

## 0.16.1
- **Première exécution de `downtown_bay`** (25 min) : 14 449 bâtiments (Overture), 14 367 exportés, GLB 71,7 Mo, 475 535 triangles, 7 984 palmiers + 3 372 arbres plantés, 4 035 routes pour la circulation, 20 381 tirets ; hauteurs : DEWA 9 018, OSM/Overture 1 051, GBA 2 552, défaut 1 725. 76 % de classes « inconnu ».
- **Étape 11 (vision) : `MemoryError` après 19 min** (18 482 photos pour 4 636 bâtiments) ; ses prédictions ne sont de toute façon pas appliquées (seuil 0,70). Corrections : sauvegarde du cache d'embeddings toutes les 50 lots + libération mémoire ; nouvelle option `run_pipeline.py --skip 11_vision_classify` (étapes inconnues refusées).
- **Burj Khalifa plafonné à 600 m** (réel : 828 m) par `export.max_height: 600` -> 850. Deux autres hauteurs suspectes à vérifier dans `reports\tallest.csv` : « Paramount Hotel Midtown » 600 m et « Al Fattan Currency House » 402 m (Wikidata).
- **Noms arabes** : l'index contenait `names.primary` (arabe pour Burj Khalifa) : introuvable avec `--tower "Burj Khalifa"`. `common.pick_name_expr` choisit `names.common['en']` si présent, sinon le nom principal (essaie chaque forme sur le fichier réel ; test avec un vrai Parquet).
- Avertissements attendus et sans gravité : modèles de la Marina « absents des bâtiments nommés » (autre zone) ; correction de hauteur Six Senses « sans bâtiment » (propre à la Marina).

## 0.16.0
- **Cycles (3 images fixes)** : les `cy_N` sont les rendus Cycles eux-mêmes. Plan haut : peu de différence avec EEVEE ; plan moyen : ombres douces et verre transparent nets ; fin au sol : trop sombre (arche noire) avec `--exposure-end 0.4` : essayer 1,3. 20 s / 11 s / 11 s par image fixe (démarrage de Blender inclus).
- **Plan de production par biens** : `src/properties_plan.py` (pur, 3 tests) lit l'export du scraping Stake et regroupe les biens par zone et par immeuble. Sur les 35 premiers biens : 60 % dispersés dans 17 quartiers ; Downtown + Business Bay + DIFC + City Walk = 9 biens dont 6 actifs ; Marina = 5 biens dont 1 seul actif ; The Bridge (Sports City) = 3 biens dans un seul immeuble. Actif = statut différent de « Sorti ».
- **Zone `downtown_bay`** (config.yaml, ~5,6 x 5,6 km, bornes approximatives à vérifier sur carte) + `area_db` : une base DuckDB par zone (`data/dubai_atlas_downtown_bay.duckdb`) pour qu'un run n'écrase pas la Marina. `common.connect` lit `area_db` (1 test).
- Rappel : l'usage « non commercial » déclaré doit être confirmé pour des vidéos promotionnelles (GBA CC BY-NC fournit encore 269 hauteurs).

## 0.15.2
- **Rampe d'exposition validée** (`frame_0120_expo.png`) : fin de descente nettement plus claire ; la suppression de `mesh_9` a retiré les enseignes SEPHORA / FOOD & GROCERIES (ouverture vide à la place de la vitrine). `mesh_1` masqué aussi.
- **Vidéo de test faussée** : `ffmpeg` a collé les 600 `frame_*.png` du dossier, dont 480 anciennes (rendu du 14 décembre, sans voitures) derrière les 120 nouvelles. `drone_scene.py --render` supprime maintenant les images de numéro supérieur à la durée demandée ; `ffmpeg -frames:v N` pour limiter.
- **Correction manuelle de Six Senses non appliquée** : ma ligne CSV contenait une virgule dans la note (« (OSM), pas la hauteur prévue ») -> « trop de colonnes », `height_overrides_applied: 0`, 516 m toujours affichés. Note sans virgule à écrire.
- Coupure réseau pendant le `run` : étape 04 `degraded` (Panoramax injoignable, sans couverture dans la zone : sans conséquence) ; `git push` de la branche à refaire (le tag `v0.15.0` est parti).

## 0.15.1
- **Dôme corrigé et vérifié** : `frame_0001` et `frame_0026` montrent le dôme en panneaux de verre bleu (`material_from` actif depuis `models.json` ; le `still_42_lot4` montrant des rayures était périmé).
- **Séquence de 4 s (120 images, EEVEE, 1080p)** : 10,2 min trois fois de suite (reproductible), soit ~5,1 s par image ; 600 voitures créées (« Circulation : 600 voitures sur 537 routes ») ; à confirmer à l'œil dans la vidéo que les voitures bougent. 20 s de vidéo = 600 images = ~51 min en EEVEE.
- **Marques réelles dans le modèle de la Princess Tower** : texture `stores.jpg` (mesh_9) avec des enseignes de marques (SEPHORA, « FOOD & GROCERIES »), vue sur `frame_0120` : à masquer avant toute publication (`hide=mesh_9`, vérifier aussi `mesh_1` = `logo.jpg`).
- Plan final trop sombre (`frame_0120`) : `--exposure-end` ajoute une rampe d'exposition sur la séquence.
- Six Senses Residences : hauteur 84 m (état actuel) par correction manuelle `labels\height_overrides.csv` (valeur par défaut proposée, décision éditoriale à confirmer).

## 0.15.0
- **Lot 4 validé au rendu** (`still_413_lot4.png`) : tirets blancs axiaux et bords de trottoir visibles ; export : 1 205 segments de trottoir, 9 210 tirets, 180 760 triangles, GLB 37,9 Mo.
- **Lot 5, circulation animée** : `src/traffic.py` (pur, 5 tests : voies par sens, conduite à droite, boucle, virages, plan déterministe) ; l'export écrit `exports/<zone>_traffic.json` (routes primaires à résidentielles) ; `blender/traffic_scene.py` crée jusqu'à 600 voitures (carrosserie + habitacle, 6 couleurs) déplacées à chaque image par un gestionnaire `frame_change_pre`. Options `--no-traffic`, `--cars-per-km`. DÉCOR plausible (pas du trafic réel). NON TESTÉ dans Blender 5.1.
- Bateaux : reportés à la demande de l'utilisateur.
- Dôme de la Princess Tower : toujours rayé sur `still_42_lot4.png` alors que `models_set material_from=mesh_2:mesh_3` a été appliqué ; à vérifier (ligne « material: mesh_2 <- mesh_3 » au rendu, clé présente dans models.json, ordre des images copiées).

## 0.14.1
- **Lot 2 validé au rendu** : 5 674 palmiers + 2 459 arbres sur 893 160 m² de pelouse libre, aucun avertissement ; GLB 11,9 -> 34,6 Mo. Eau : dégradé turquoise étendu, proche de la référence.
- **Placement** : `fit=auto` appliqué à 5 tours ; rapport d'aires corps du modèle / empreinte : Princess 1,12, Cayan 0,88, Emirates Crown 1,07, Marina Crown 1,25, Ocean Heights 1,19 (tailles cohérentes à ~25 % près). Valeurs à figer : voir la sortie `fit ... a figer`.
- **Lot 4 (routes), premier incrément** : `scene_layers.build_road_details` ajoute des trottoirs de 2,5 m de chaque côté des routes urbaines (maillage `path`, z 0,15 : sous les sentiers OSM et sous les routes) et des tirets blancs axiaux (3 m / 6 m, 8 m libres aux extrémités) sur les routes primaires à tertiaires (maillage `marking`). DÉCOR plausible, pas des données ; désactivable (`export.road_details: false`, `export.sidewalk_m`). 5 tests.
- `models_set.py` : raccourcis `hide=mesh_1,mesh_2`, `flip=`, `opaque=`, `material_from=mesh_2:mesh_3` (sans guillemets).
- Le dôme de la Princess Tower est de nouveau rayé sur `still_42_lot2` : le correctif `material_from` n'avait pas été écrit dans `models.json` (il ne vivait que dans la ligne de commande).

## 0.14.0
- **Eau validée au rendu** (`still_42_eau.png`) : dégradé turquoise près des côtes -> bleu profond, vagues animées, aucun avertissement à l'export (`water_shore` : 1500 x 1500, 32 % d'eau). Réglage : rampe élargie (turquoise jusqu'à ~55 m, bleu profond plus vert, moins marine) pour se rapprocher de la vidéo de référence ; `shore_dmax_m` plus grand demanderait un nouvel export.
- **Lot 2, arbres plausibles** : `src/scatter.py` (pur, 6 tests) sème palmiers (70 %) et arbres (30 %) dans les pelouses Overture, hors bâtiments, routes (largeur + 2 m) et eau, distance minimale 9 m, graine fixe 42, plafond 12 000 ; `scene_layers.palm` / `build_scattered`.
  Réglages `export.scatter_trees`, `scatter_min_dist_m`, `scatter_max`, `scatter_seed` dans config.yaml. Ce sont des arbres INVENTÉS (pas des données) : à ne pas présenter comme la végétation réelle d'un bien. Mesure hors base : ~2 s pour 26 000 masques. NON TESTÉ sur ta base ni dans Blender.

## 0.13.1
- **Placement mesuré sur Marina** (`--fit-report`) : rotation 0 trop fausse pour les tours rectangulaires (IoU actuel -> meilleur) : Emirates Crown 0,70 -> 0,93 (49 deg), Princess Tower 0,70 -> 0,88 (45 deg), Ocean Heights 0,70 -> 0,82 (-31 deg), Cayan 0,74 -> 0,82 (76,5 deg), Marina Crown 0,69 -> 0,80 (-38 deg).
  Tours rondes (23 Marina, Ciel, Marina 101, Torch) : IoU plat (0,40 a 0,58) quelle que soit la rotation, donc ce n'est pas un problème d'orientation (écart de taille ou de contour : le rapport d'aires corps du modèle / empreinte est maintenant affiché). Marina Pinnacle : 0,56 avec 6,5 m de décalage, suspect (mauvaise empreinte ?).
  Décalages ~0 pour presque toutes : le centrage est bon. Nouvel outil `src/models_set.py` (modifie `models.json` proprement, sauvegarde .bak).
- **Eau, lot 1** : `src/water_depth.py` (pur, 6 tests) cuit une carte de distance au rivage (PNG + JSON, `exports\pilot_marina_water_shore.*`, 3 km autour du centre, 4 m/pixel, plafond 250 m, ~2 s) à l'export ;
  `blender/surfaces.py` lit cette carte en coordonnées monde et applique une rampe turquoise -> bleu profond ; vagues animées (bruit 4D piloté par l'image, `--static-water` pour les couper). NON TESTÉ dans Blender 5.1 ; sans carte, l'eau garde sa couleur unie.

## 0.13.0
- **Placement des modèles 3D : mesure et ajustement automatique.** Soupçon de l'utilisateur : bâtiments « mal placés ». Cause probable : `models.json` pose les modèles avec `rotation_deg: 0`, alors que beaucoup de tours sont tournées par rapport au nord.
  `src/model_fit.py` (pur, 14 tests) : IoU entre la silhouette du corps du modèle (enveloppe convexe entre 40 et 60 % de la hauteur) et l'empreinte, recherche de la meilleure rotation (pas de 3 degrés puis 0,5) et du meilleur décalage, rotations équivalentes signalées (symétrie de 180 degrés d'un rectangle).
  `--fit-report` (diagnostic, ne change rien) et clé `"fit": "auto"` (applique rotation et décalage) ; la ligne « a figer dans models.json » donne les valeurs à recopier.
  L'index des bâtiments contient maintenant l'empreinte (`ring_m`) : relancer `.\run.ps1 run` pour le régénérer.
- Comparaison avec la vidéo de drone de référence (CC) : eau turquoise près du rivage et bleu profond au large (la nôtre est d'un bleu uni saturé), brume dorée, végétation dense, yachts dans la marina, circulation, dôme de la Princess Tower argenté. À traiter par lots (voir roadmap) : eau, arbres, bateaux, circulation, routes/trottoirs.

## 0.12.4 (en cours)
- **Dôme de la Princess Tower : coupable identifié = `mesh_2`.** Masquer `mesh_2` fait disparaître les rayures noires et blanches (dôme lisse dessous) ; masquer `mesh_13`, `mesh_14` ne change rien, `mesh_3` presque rien. `mesh_2` utilise `cladding_glass_map.jpg` (1024x512) comme couleur : c'est un MASQUE noir/blanc (cladding / verre), pas une couleur. `mesh_3` porte `cladding_glass_color.jpg` (même taille).
  Correctif testable : `material_from` (manifeste) / `--material-from "Princess Tower=mesh_2:mesh_3"` : `mesh_2` prend le matériau de `mesh_3` (hypothèse : mêmes UV, à confirmer sur le rendu). Repli : `hide: ["mesh_2"]`.
- Les images « flip » du diagnostic précédent étaient des copies périmées (`--flip-mesh` n'existait pas encore dans la version lancée) : non testé.

## 0.12.2
- **5 modèles 3D de la Marina placés** (Marina 101, 23 Marina, Cayan Tower, The Torch, Ciel Tower) via `models_scan.py --write` : échelles 1,000 / 1,029 / 0,953 / 0,974 / 1,000 ; 0 ignoré. Rendu `still_42` : Marina 101 remplacée par son modèle (verre bleu, couronne ouverte). Licences et sources à noter dans `SOURCES.txt` de chaque dossier avant toute publication.
- `facade_textures.py` : entonnoir de diagnostic. Marina 101 : 1 200 paires mur x photo, 914 du mauvais côté, 180 milieu hors image, 106 mur entier hors image, 0 retenue (murs de 56 à 62 m, vues de rue trop proches). Piste mise en pause (voir roadmap).
- **Diagnostic du dôme de la Princess Tower** : `drone_scene.py --hide-mesh "Princess Tower=mesh_17"` et `--opaque-mesh "Princess Tower=mesh_16"` (répétables) ; clés `hide` / `opaque` possibles dans `models.json` (noms sans suffixe `.001`). Suspects : matériaux `BLENDED` à texture d'alpha seule (`mesh_15`, `mesh_16`, `mesh_17`).
- **Dôme Princess Tower : première piste écartée.** Masquer ou rendre opaques `mesh_15`, `mesh_16`, `mesh_17` ne change RIEN au rendu (6 images identiques) : ce ne sont pas les grilles à alpha. Suspects suivants (d'après `inspect_glb.py`) : `mesh_3` (560 faces, 80 % de normales vers l'intérieur, textures couleur + métal/rugosité), `mesh_14`, `mesh_2`, `mesh_13`. Nouvelle option `--flip-mesh` / clé `flip` (inversion des normales) ; messages de log en ASCII (`hidden:`, `opaque:`, `flipped:`) car la console PowerShell casse les accents (`Select-String "masqué"` ne trouvait rien).
- Lot 2 de modèles scanné : Emirates Crown, Marina Crown, Marina Pinnacle, Ocean Heights ajoutés au manifeste. À la main : Marina Heights (0,82, douteux). Hors zone pilote (absents de l'index Marina) : Burj Khalifa, Burj Al Arab, Address Boulevard, Dubai Mall -> nécessitent la 2e zone (`--area`, étape 6 de la roadmap).
- Tests : `models.base_name`, `parse_cli_pairs`, clés `hide` / `opaque` du manifeste.

## 0.12.1 (en cours)
- **Échec du calage 0.12.0 constaté sur Marina 101** : murs redressés = ciel, asphalte, plusieurs tours. Cause mesurée avec `src/mly_info.py` sur 4 photos : le cap BRUT se trompe de 24, 96 et 198 degrés ; le tangage n'est pas nul (+19, +15, -36, +9 degrés) ; les caméras ont des champs de 86 à 130 degrés (pas 75) et deux sont déformées (fisheye).
  Conséquence à garder en tête : `photo_building` (liaison par cap brut) et donc la classification par vision reposent sur des caps souvent faux.
- **Pose calculée par l'API (SfM) + vraie caméra** : `facade_tex.make_camera / project_enu / visible_z_span / plan_cameras / render_wall / draw_wall_outline` (perspective et fisheye, distorsion k1 k2, panoramas écartés).
  Convention de rotation VÉRIFIÉE sur 4 photos réelles : R = Rodrigues(computed_rotation) est monde -> caméra (est, nord, haut ; caméra droite, bas, avant) ; le cap de l'axe de visée retrouve `computed_compass_angle` à 0,1 degré (test de non-régression avec les valeurs réelles).
  `facade_textures.py` réécrit : photos voisines dans une fenêtre de ~140 m (plus le cap brut), poses en cache `data\media\mapillary\<id>.json`, images 2048 px, murs redressés avec distorsion, contours courbes sur les photos. L'ancien `plan()` / `wall_quad()` reste dans le module mais n'est plus utilisé.
- `mly_info.fetch_info` (cache JSON). Dépendances `numpy` et `pillow` déclarées dans `requirements.txt` ; test de redressement Pillow protégé par `importorskip` (la CI n'installait pas Pillow : cause probable de l'échec du run #64, reproduite hors ligne en bloquant Pillow).
- 25 tests façade (dont 4 valeurs réelles de l'API), `ruff check .` ok. NON TESTÉ : SQL, réseau, rendu sur tes vraies photos, hauteur d'objectif supposée de 2,5 m.

## 0.12.0
- **0.11.0 validée** : 167 tests, run complet ok (191 s), mer jusqu'à l'horizon, `chantier_as_tower` = 1, Cycles 128 éch. = 16,7 s pour `still_42` (EEVEE : 23,4 s ; temps Cycles d'un plan bas encore à mesurer).
- **Étape 2 : textures de façade Mapillary (premier incrément, UN bâtiment)** : `src/facade_tex.py` (fonctions pures : murs de l'empreinte avec normale extérieure, score photo/mur, projection sténopé, plage d'altitudes visible,
  homographie + redressement Pillow, contrôle `quad_in_image`) et `src/facade_textures.py` (outil : `python src\facade_textures.py --building "Marina 101"` -> `exports\facades\<nom>\` : murs redressés, `overlay_*.jpg`, `facades.csv`).
  15 tests (`tests/test_facade_tex.py`) au vert hors base. NON TESTÉ : la SQL sur ta base, le téléchargement, et surtout le CALAGE réel (Mapillary donne GPS + cap, pas la pose : décalage de plusieurs mètres possible ; régler `--yaw` / `--fov`).
  Pas encore branché sur Blender : il faut d'abord juger les `overlay_*.jpg`.
- `blender/inspect_glb.py` : liste les matériaux d'un GLB (textures, alpha, normales, plage de hauteur par mesh) ; sert à trouver la cause du dôme rayé de la Princess Tower (suspects : `mesh_15` à `mesh_17`, matériaux `BLENDED` à texture d'alpha seule).

## 0.11.0
- **Tour grise de `frame_0030` expliquée** : Marina 101 est de classe `inconnu` (donc avec fenêtres, 425 m, source `wikidata`) ; la tour aveugle est un chantier (style « béton nu sans fenêtres »). Nouveau `export.chantier_as_tower_m: 100` : les chantiers de 100 m et plus sont rendus comme des tours achevées
  (clé `tour`, fenêtres) ; 0 pour garder le béton nu. Métrique `chantier_as_tower`. Test ajouté.
- **Mer lointaine** : `export.water_margin_m: 15000` : l'eau Overture est prolongée jusqu'à 15 km autour de la zone (simplification ~20 m, SQL `logic.scene_water_outer`), pour remplacer la plaine beige ; 0 pour désactiver. NON TESTÉ (SQL, données).
  Si l'océan n'est pas dans la couche `water` d'Overture ou si ses polygones dépassent 4 000 sommets, rien ne change (voir `water_skipped`).
- **Cycles** : `drone_scene.py --engine cycles --samples 128 --texture-limit 2048` (GPU OptiX puis CUDA, échantillonnage adaptatif, débruitage OptiX, arbre de lumière). NON TESTÉ ; EEVEE reste le défaut (aperçus).
- `docs/ROADMAP_REALISME.md` : état des lieux et ordre des étapes pour le réalisme.

## 0.10.2
- **0.10.1 validée** (run 9eed00ff : `ground_extent_m` 63 630 x 64 196, 161 tests) : sur `still_42`, plus de bande dure à l'horizon, un dégradé brumeux. La plaine beige au-delà de la zone de données reste (aucune donnée au-delà de la zone) ;
  le tracé d'essai `250,-300@50;250,200@60;400,600@80` traversait Marina Terrace, Marina Tower, Bayside Residence, Iris Blue et Marina Diamond 1 (carte SVG + collisions).
- `src/route_planner.py` : trajet de vol bas SANS collision (A* sur une grille de 8 m, tours gonflées de 25 m, seuls les bâtiments dont le toit dépasse l'altitude - 8 m bloquent), simplifié en points de passage ; affiche la ligne `--waypoints` prête à coller et écrit `exports/map.svg`.
  Départ/arrivée dans un bâtiment : ramenés à la case libre la plus proche ; trajet impossible : erreur explicite. 5 tests purs ; l'accès à la base n'a pas pu tourner côté Claude.

## 0.10.1
- **0.10.0 validée** (158 tests ; `Brume : 39 matériaux, couleur d'horizon (0.318, 0.336, 0.412)`). Défaut constaté sur `still_42` : la bande d'horizon restait beige, car le bord du sol (3 km) était plus près que la fin de la brume (6 km) et le HDRI montrait un « sol » sombre sous l'horizon.
  Corrigé : `ground_margin_m` 1 500 -> 30 000 (le sol atteint l'horizon), caméra `clip_end` 60 000 m, ciel sous l'horizon remplacé par la couleur d'horizon mesurée (nœuds du monde). NON TESTÉ dans Blender.
- **Travelling** : l'exemple de la 0.10.0 (`Marina 101@150;Princess Tower@100`) plaçait les points AU CENTRE de tours de 414 m et 425 m : la trajectoire traversait les bâtiments (avertissement correct). Nouvelle syntaxe `Nom[dx,dy]@alt` (centre du bâtiment décalé en mètres).
- `src/map_svg.py` : carte SVG de la zone (bâtiments, eau, grille de 250 m en coordonnées locales) avec aperçu de la trajectoire (vert = libre, rouge = traverse un bâtiment, points numérotés) : lire les coordonnées avant de rendre. 2 tests de forme (XML valide, nord en haut) ;
  l'accès à la base n'a pas pu tourner côté Claude.

## 0.10.0
- **Plan en travelling** : `drone_scene.py --shot travelling --waypoints "Marina 101@120;Princess Tower@80;300,-200@40"` vole le long de points de passage (noms de bâtiments ou `est,nord` en mètres, altitude `@m`),
  spline de Catmull-Rom centripète, vitesse constante avec départ/arrivée adoucis (`--no-ease`), regard `--look-ahead` m devant et `--pitch`° vers le bas ; avertit si la trajectoire traverse un bâtiment de l'index (`dronepath.collisions`).
  5 tests purs (`tests/test_travelling.py`). Un nom introuvable arrête le rendu au lieu d'être ignoré.
- **Brume atmosphérique globale** (`blender/haze.py`) : remplace la brume du seul sol. Chaque matériau (bâtiments, modèles, sol, eau) est mélangé vers la couleur d'horizon (mesurée sur le HDRI : médiane de la bande équatoriale ;
  repli bleu clair sans HDRI) entre `--haze-near` 1 000 m et `--haze-far` 6 000 m ; `--no-haze` pour désactiver. NON TESTÉ dans Blender 5.1 ; 3 tests avec fausse API.

## 0.9.4
- **Princess Tower texturée validée** (run 274ff222 du 13 décembre : 600 images en 17 min, export `replaced_by_model: 1`, vidéo `princess_tower_v093.mp4`) : façades, podium avec arche et enseigne, couronne complète. Défaut à traiter : le modèle porte
  des affiches de démonstration (« Coffee shop », numéro +1234567890, « New York », « GROCERIES ») sur les vitrines du podium, à remplacer avant publication.
- `src/models_scan.py` : repère les dossiers de modèles de `assets/models/`, les rapproche par nom de l'index des bâtiments (suffixes « - Dubai Marina », « The », accents ; chiffres différents = jamais une correspondance sûre) et ajoute au manifeste
  les correspondances sûres (`--write`), jamais en écrasant ; les douteuses sont listées. 3 tests.

## 0.9.3
- Validé sur `still_413` / `still_152` (run du 13 décembre) : le noyau vitré montre des fenêtres derrière les balcons ; la couronne (dôme, anneaux) est visible mais reste ouverte entre l'anneau et le dôme (géométrie du fichier) et un disque blanc (toit du noyau, à 86 % de la hauteur) se voit sous les anneaux.
- Les modèles fournis avec textures ne sont plus recolorés sur les entrées déjà liées à une texture. `info.json` du modèle actuel : `textures_skipped: true` (aucune texture dans le fichier).

## 0.9.2
- **Modèle Princess Tower placé et visible** (frames 152, 413, 520, 585 : dôme et aiguille, terrasse avec palmiers et piscines, arche du podium). Le fichier était nommé autrement ; `check_models.py` l'a détecté.
- Le modèle téléchargé est **creux** : ses 9 matériaux sont opaques, les vitres étaient dans des textures absentes du fichier, donc on voit le ciel à travers les ouvertures. Ajout d'un **noyau vitré** (`proxy` dans le manifeste) : cylindre ou pavé
  posé dans le modèle (rayon = 88 % du rayon du corps, hauteur = 86 % du modèle), avec le matériau de façade `tour` de la scène. À régler à l'œil : `radius_scale`, `height_ratio`, `radius_m`, `material`. 1 test géométrie + validation. NON TESTÉ dans Blender.

## 0.9.1
- `still_42` après 0.9.0 : la Princess Tower a disparu (boîte retirée par l'export, modèle non visible) : cause non établie, pas de sortie Blender. L'export ne retire désormais un bâtiment QUE si le fichier du modèle existe (avertissement sinon, boîte conservée) ;
  `python src\check_models.py` liste fichier / bâtiment / hauteur pour chaque modèle du manifeste. Brume d'horizon visible (bande mauve) : réglage conservé.

## 0.9.0
- **Modèles 3D externes** : `assets/models/models.json` + `src/models.py` + `blender/landmark_models.py`. Un GLB remplace la boîte LoD1 d'un bâtiment nommé : l'étape 14 ne le dessine plus (`replaced_by_model`, `--no-models`, `export.use_models`),
  Blender place le modèle sur le centre du corps du bâtiment de l'index, au sol, mis à l'échelle de la hauteur de l'index (sauf écart < 2 %), avec rotation/décalage/matériaux réglables. Exemple fourni : Princess Tower (414 m natif,
  matériaux sans textures donc recolorés). 6 tests purs. NON TESTÉ dans Blender 5.1 : import, parentage, matériaux.
- `still_42` (0.8.2) : brume d'horizon insuffisante (bande taupe toujours nette) -> début à 1 200 m, fin à 4 000 m ; béton `urban` assombri (il ressortait presque blanc).

## 0.8.2
- Tri de l'usage du sol corrigé d'après `land_used.csv` (run a50d97b1, 694 zones ignorées) : 518 `tree/tree` + 19 `tree_row` ignorés (points et lignes, déjà couverts par la couche arbres) ; `recreation/pitch` (26), `forest` -> `grass` ;
  `beach_resort`, `shingle` -> `beach` ; nouveau type `urban` (béton gris procédural, z -0,25) pour `residential` (53), `developed` (industrial, commercial, brownfield, retail), `education`, `entertainment`.
  `construction` (37) reste du sol nu. Aucun `pedestrian` n'existe dans les données Overture de la zone : le type `plaza` ne sert pas ici (la grande place de `still_595` est du `ground`, dans aucune zone).

## 0.8.1
- **0.8.0 validée** (run a50d97b1) : `land_areas` 1 003 ; dessinés : `grass` 242 polygones (parcs bien visibles sur `still_42`), `beach` 12 ; 694 zones ignorées, **aucune `plaza`** : sous-types/classes à examiner (`reports/land_used.csv`).
- Brume d'horizon (`surfaces.add_haze`) : le sol se mélange à `HAZE_COLOR` entre 2 500 et 6 000 m de la caméra, pour effacer la bande rectiligne de fin de sol vue au loin. Couleur estimée à l'œil sur la capture ; NON TESTÉ dans Blender.

## 0.8.0
- **Couche d'usage du sol** : l'étape 01 télécharge aussi Overture `land_use` et `land` (facultatif) ; l'étape 03 crée `land_areas` (id, layer, subtype, class, geom) ; l'étape 14 dessine trois nouvelles couches plates entre le sol et l'eau :
  `beach` (z -0,20), `plaza` (-0,15), `grass` (-0,10) selon `scene_layers.land_kind` (sous-types/classes Overture). `reports/land_used.csv` liste chaque zone et le type retenu ; métriques `land_areas`, `land_polygons`, `land_ignored`.
  `export.layers` du config : `[ground, land, water, roads, trees]` (retirer `land` pour désactiver).
- `blender/surfaces.py` : matériaux `beach`, `plaza`, `grass` (bruit procédural) ; `beach` réutilise les textures de `ground/`, `plaza` celles de `path/` (ou leur propre dossier `assets/textures/beach|plaza/`) ; `grass/` : sa propre texture ou bruit.
- NON TESTÉ côté Claude : téléchargement Overture, SQL (`land_areas`, `scene_land`), rendu Blender. La correspondance sous-types/classes Overture -> beach/plaza/grass vient du schéma tel que je le connais : lire `land_used.csv` et corriger `LAND_*` dans `scene_layers.py` si des zones attendues ne sont pas retenues.

## 0.7.11
- Textures Poly Haven vérifiées (textures.zip : ground = aerial_beach_01, road = asphalt_03, path = square_tiles_03 ; noms de fichiers et dossiers corrects, tile_m 6 / 4 / 2). Couleur moyenne RVB : road 82, 67, 56 et path 110, 97, 85,
  donc brunes : explique les routes brunes vues d'en haut sur `still_42`. Nouveau : saturation/valeur appliquées à `color.*` (défaut road 0.35, path 0.6), réglables par `tone.txt` dans le dossier de la couche. Test ajouté.

## 0.7.10
- **`labels/height_overrides.csv`** : corrections manuelles de hauteur, appliquées à la fin de l'étape 05 (après OSM, DEWA, Wikidata), `height_source = 'manual'` (jaune avec `--color-by source`). Colonnes `id` (prioritaire) ou `name`,
  `height_m`, `note` ; `#` = commentaire. Gabarit : `docs/height_overrides.example.csv`. Lignes illisibles, hors 1-1000 m, sans bâtiment ou ambiguës (nom partagé) : avertissement, jamais d'écriture silencieuse.
  Métriques `height_overrides_applied/missing/ambiguous`. 2 tests purs (lecture) ; l'application SQL n'a pas pu tourner côté Claude.
- `blender/surfaces.py` : textures optionnelles `assets/textures/<ground|road|path>/color|normal|roughness.(jpg|png)` + `tile_m.txt`, projetées en coordonnées monde ; repli sur le bruit procédural si `color.*` est absent.
  `assets/textures/README.md`, `.gitignore` (images et HDRI non versionnés). NON TESTÉ dans Blender ; test avec fausse API.
- Vu sur `still_42` / `still_595` : eau OK (reflets de ciel, variations) ; sable presque blanc (surexposé) ; trottoir sans joints ; horizon du HDRI gris et bande de sol rectiligne au loin.

## 0.7.9
- **0.7.8 validée sur 2 runs** : `export_digest` a4c5ba164b54 identique, Six Senses Residences 516 m (source `wikidata`) en tête, `tallest5` stable. 18 hauteurs remplacées par Wikidata (15 `osm_overture`, 3 `dewa`).
  Conséquence : Six Senses a des parties OSM (~84 m, état du chantier) maintenant rejetées (`hauteur_incoherente`, 3 -> 4), la tour est donc dessinée en boîte de 516 m (hauteur prévue).
- `blender/surfaces.py` : sol (sable), routes (asphalte), sentiers, arbres, troncs et eau procéduraux (bruit en coordonnées monde, relief fin, vaguelettes), à la place des aplats du GLB.
  Eau mate sans `--hdri` (évite un horizon dans le reflet du ciel uni), brillante avec. `--no-surfaces` pour revenir aux aplats. NON TESTÉ dans Blender 5.1 ; 3 tests avec fausse API (`tests/test_surfaces.py`).

## 0.7.8
- **Cause trouvée du saut 445 <-> 516 m** (Six Senses Residences) : l'étape 05 (`link_landmarks`) écrasait la hauteur d'un bâtiment par celle de Wikidata via `UPDATE ... FROM`, et quand plusieurs repères visaient
  le même bâtiment DuckDB en retenait un au hasard. Elle tourne après l'étape 13, d'où `known_heights_digest` constant. Preuve : requête du 12 décembre, après un run : Six Senses = 84 m, classe `chantier`,
  source `osm_overture` (donc 84 m = OSM/Overture ; 516 m = Wikidata, apparu seulement quand ce repère était retenu). Les 4 autres sauts de hauteur (Ciel Tower 377 <-> 366 m en 0.6.4) viennent probablement du même mécanisme.
- Correction : un repère -> son bâtiment le plus proche (puis plus petit id) ; un bâtiment -> un seul repère (celui qui porte une hauteur d'abord, puis le plus proche, puis plus petit qid). La hauteur Wikidata
  remplace toujours celle du bâtiment, mais `height_source` devient `wikidata` (couleur violette avec `--color-by source`). Test `test_landmarks_on_same_building_pick_one_deterministically` (NON EXÉCUTÉ côté Claude :
  extension spatial indisponible). Effet attendu : Six Senses fixé à 516 m (le repère porte une hauteur) ou à 84 m selon les repères Wikidata de la zone ; `tallest5` et `export_digest` stables d'un run à l'autre.
- Décision à prendre (la tienne) : 516 m est la hauteur prévue (tour en construction, classe `chantier`), 84 m l'état d'avancement OSM. Pour une vidéo promotionnelle des biens de Stake Immo Invest, c'est un choix éditorial.

## 0.7.7
- **Run 0.7.6 (12 décembre)** : 110 parties Overture, 110 rattachées ; 60 bâtiments en ont ; 16 dessinés en parties (41 volumes : Princess Tower, Ciel Tower, Six Senses, Address Jumeirah...),
  44 repliés en LoD1 (33 couverture < 70 %, 8 sans hauteur, 3 hauteur incohérente : Cavalli Tower, Verde, Marina Shores). **Time Place n'a aucune partie** : sa forme reste une boîte.
- `reports/parts_used.csv` : colonnes `building_height_m` et `parts_top_m`, pour savoir si un rejet « hauteur incohérente » vient de la partie ou de la hauteur du bâtiment.
- **Saut 445 <-> 516 m : encore là** (516 aux runs 77bada17, 1fdb2b8c...; 445 au run 40827d45). Ce run : Six Senses (516 en OSM/Overture dans les runs 516) absente du top 5 ; `chantier_above_suspect_height` 1 -> 0.
  Wikidata (145 -> 157 repères) n'est pas en cause : 145 dans les runs 516 comme 445. Piste : hauteur ou classe de `fa065f2e...` qui varie d'un run à l'autre dans la base (voir la requête de la passation).

## 0.7.6
- **Parties de bâtiment (niveau 2, première brique)** : l'étape 01 télécharge aussi `building_part` (facultatif, une panne n'arrête rien) ; l'étape 03 crée la table `building_parts`
  (id, building_id, height, min_height, roof_shape, geom ; métriques `building_parts`, `building_parts_linked`) ; l'étape 14 dessine les parties (podium + tour : murs de `min_height` à `height`)
  à la place de l'emprise unique, UNIQUEMENT si la couverture de l'emprise par les parties avec hauteur est >= 70 % et si leur sommet est à moins de 25 % de la hauteur connue du bâtiment
  (`parts.py`, fonctions pures). Sinon repli LoD1 (maillage identique). `--no-parts` ou `export.use_parts: false` pour désactiver. `reports/parts_used.csv` : bâtiment, nombre de parties, couverture, décision.
  Métriques : `buildings_with_parts`, `parts_drawn`, `parts_rejected` (couverture / hauteur_incoherente / sans_hauteur). Les hauteurs, `tallest5` et `export_digest` ne dépendent pas des parties.
- `mesh3d.extrude(..., z0)` : murs à partir d'une altitude (défaut 0, comportement inchangé). 5 tests (`tests/test_parts.py`).
- NON TESTÉ : les requêtes SQL (`logic.export_parts`, création de `building_parts`) n'ont pas pu tourner hors ligne (extension spatial de DuckDB indisponible côté Claude). Couverture réelle d'Overture `building_part`
  sur Dubai Marina et pour Time Place : inconnue, `parts_used.csv` le dira. Toits inclinés (`roof_shape`) : colonne conservée, pas encore dessinée.
- `drone_scene.py` : le chemin `--hdri` relatif est résolu depuis la racine du projet.

## 0.7.5
- **Bande d'horizon dans le verre (0.7.4) : cause confirmée par rendu** : reflet spéculaire du ciel uni (Nishita) dans un verre très lisse (rugosité 0,08, métal 0,5). Corrigé en rendant le verre plus mat
  (rugosité 0,45, métal 0,1, spéculaire 0,2) : `still_300` sans bande. Un premier essai à métal 0 seul ne suffisait pas (le spéculaire restait).
- `--hdri fichier.hdr` (Poly Haven, CC0) : ciel et reflets réels (rotation `--hdri-rotation`), active `gloss` (verre brillant) dans `facades.apply`. Sans `--hdri`, comportement 0.7.4 (verre mat).
  NON TESTÉ dans Blender. Avec un HDRI qui contient un soleil, mettre `--sun 0` pour éviter une double lumière.

## 0.7.3
- **Rendu validé (Time Place, 9 décembre)** : `still_300.png` et `frame_0100.png` : fenêtres procédurales visibles et alignées par étage (12 matériaux, 0 en échec dans Blender 5.1.1), canaux de la Marina en bleu
  (eau Overture : 151 polygones, 0 échec de triangulation). Défauts relevés : (1) le fondu anti-moiré commençait à 150 m et rendait les tours lointaines lisses ; (2) la palette par classe
  (tours roses, immeubles bleus) est une palette de débogage, pas un rendu réaliste ; (3) fenêtres trop sombres et contrastées par rapport au mur.
- `facade_math.FADE_NEAR/FAR` = 500/1 500 m (à 24 mm et 1080p, 1 pixel ~ 0,23 m à 300 m : une fenêtre de 1,7 m reste nette bien plus loin). Styles de façade par classe (`facades.STYLES`) :
  tour = mur-rideau (surtout du verre, travée 1,8 m), immeuble, commercial, villa (petites fenêtres), chantier (béton nu). `--palette realistic|class` (défaut realistic : couleurs de mur
  neutres, vitrage sombre). NON REVU dans Blender : les valeurs sont des points de départ à régler à l'œil.
- 01 télécharge l'eau via `python -m overturemaps` (corrigé en 0.7.2, confirmé : `water_bytes` 6,4 Mo). Ton premier essai a échoué sur « Could not fetch STAC catalog : getaddrinfo failed » : coupure DNS passagère, pas un défaut du code.
- `export_digest` est calculé au mètre (écarts de 0,1 m sans effet) ; `tallest5` = id, nom, hauteur, source des 5 plus hauts : **le saut 445 <-> 516 m reste inexpliqué** (516 m : run 22:47 avec eau ; 445 m :
  run 22:38 sans eau ; mais aussi des runs 516 sans eau avant) : comparer `tallest5` entre deux runs de sens opposé.
- `docs/HANDOFF.md` réécrit pour reprendre le projet dans une nouvelle conversation (message à coller, état, questions ouvertes, étapes) ; `docs/SOURCES.md` : sources et données futures, trois niveaux de réalisme
  (volumes + façades procédurales / formes crédibles / photoréalisme de quelques tours), conditions d'usage des images et vidéos (Mapillary, Pexels, Pixabay, FPV, 360°, YouTube CC), vigilance drones aux Émirats.
- Plan : FABDEM est sous CC BY-NC-SA, à remplacer par Copernicus DEM GLO-30 pour un usage promotionnel.
- Run v0.7.2 : 121 tests OK ; 13 étapes OK ; v0.7.2 poussé (le `git push origin v0.7.2` a échoué une première fois : DNS, repassé).

## 0.7.2
- **Cause de la mer manquante trouvée** : `overturemaps.exe` du venv est cassé (« Fatal error in launcher » : le lanceur garde l'ancien chemin `C:\Users\karim\Downloads\dubai-atlas\...`, le venv
  a été déplacé), alors que `python -m overturemaps` fonctionne (161 entités d'eau téléchargées sur ta zone d'essai). L'étape 01 appelle maintenant `sys.executable -m overturemaps`.
  Les autres lanceurs `.exe` du venv (pytest.exe, pip.exe...) sont probablement cassés aussi : utiliser `python -m ...`, ou recréer le venv.
- **Façades procédurales** (`blender/facades.py`, maths dans `src/facade_math.py`) : fenêtres alignées par étage (3,5 m) et par travée (3,2 m) sur les murs, piloées par l'altitude Z et la
  coordonnée le long du mur u = nx*y - ny*x (pas d'UV, quelle que soit l'orientation) ; toits unis ; verre sombre, peu rugueux, un peu métallique ; au-delà de 150 m le motif se fond dans sa moyenne
  (35 % de vitre) pour éviter le moiré en vidéo. `drone_scene.py` l'applique par défaut (`--no-facades` pour l'éteindre) ; un matériau en échec est laissé tel quel et signalé.
  **NON TESTÉ dans Blender 5.1** : les maths sont testées hors Blender, la structure des nœuds avec une fausse API (couleur, rugosité, métal liés ; opérations valides ; sol exclu).
- Rendu d'essai (still_300, Marina 101, soleil 2,5 / exposition -0,8) : couleurs plus naturelles qu'au premier rendu mais encore pastel et plates (aucun détail de façade, d'où ce correctif) ;
  rendu complet interrompu à l'image 250/600 (Ctrl+C), ~0,4 s par image.
- `find_building.py "Time Place"` : trouvé, classe `tour`, **158 m (source OSM/Overture)**, est 181,7 m, nord -220,5 m, rayon 22,8 m (hauteur non vérifiée ailleurs).
- Run v0.7.1 : 115 tests OK, `named_buildings_indexed` 541, sol 6 630 x 7 196 m. `labels_tool import-ai` pour `audit_100_complete.csv` n'a pas été relancé (fichier du disque vide).

## 0.7.1
- **Plan de drone S0 validé (premier rendu, 8 décembre)** : import du GLB en 0,73 s, 600 images 1080p rendues en ~4 min (EEVEE, ta machine), 985 m de trajectoire, vidéo de 20 s par ffmpeg.
  Vu sur 6 images extraites de `marina_101.mp4` : trajectoire correcte (de la cime de Marina 101 à 4 m du sol), pas de trou, pas de scintillement dans le rendu.
  **Défauts constatés** : (1) rendu délavé, tout tire vers le blanc (soleil à 4,0 et AgX par défaut) ; (2) pas de mer : l'eau Overture n'est pas téléchargée, la bande bleu foncé à l'horizon est le bas du ciel ;
  (3) le bord du sol est visible (marge de 300 m) ; (4) Marina 101 est classé `inconnu` donc gris clair (hauteur 425 m, source DEWA).
  Les hachures des captures du viewport Blender sont du z-fighting du VIEWPORT (clip_start 0,01 m par défaut) ; le rendu de la caméra (clip_start 1 m) ne les montre pas.
- `drone_scene.py` : `--sun` (défaut 2,5) et `--exposure` (défaut -0,8 EV) avec AgX et contraste moyen-fort ; `--still N` (une image pour régler lumière et cadrage) ; `--preview` (une image sur 20) ;
  `--tower` cherche dans **l'index de tous les bâtiments nommés** (`exports/<zone>_buildings_index.json`) ; `--lonlat LON,LAT --height H --radius R --name X` pour un bâtiment absent des données.
- `src/buildings_index.py` (recherche par nom : sans accents, ni casse, ni mots génériques comme « Dubai Marina »), `src/find_building.py "Time Place"` : ce que les données savent d'un bâtiment.
- Marge de sol 1 500 m (`export.ground_margin_m`). L'avertissement de téléchargement de l'eau donne maintenant le code de retour et le message (il était vide).
- Run v0.7.0 : 110 tests OK ; 130 558 triangles, GLB de 11 Mo, 3 142 segments de route, 1 517 sentiers, 518 arbres ; `max_height_m` 445 ; `export_digest` af899f81e268.
- `labels_tool import-ai` a signalé « 0 lignes lues, colonnes [] » pour `audit_100_complete.csv` : le fichier sur ton disque est vide ou illisible (la copie envoyée ici contenait 100 lignes). À ré-exporter.

## 0.7.0
- **Objectif recadré** : plans de drone de la cime des tours jusqu'au sol, avec bâtiments, végétation, routes, eau, puis circulation et foule. `docs/PLAN.md` réécrit :
  4 niveaux de détail selon l'altitude de la caméra, points de contrôle sous forme de plans de drone, examen critique des deux textes de stack fournis.
- **Scène complète exportée** (`scene_layers.py`, pur et testé hors ligne) : sol, **eau** (Overture `water`, rognée à la zone et simplifiée ; téléchargée par `01` en best effort),
  **routes** et **sentiers** (rubans à largeur par classe : motorway 14 m ... footway 2,5 m, rail exclu), **arbres** OSM en low-poly (~28 triangles). Altitudes de pose espacées
  (sol -0,30 ; eau 0 ; sentiers 0,20 ; routes 0,35-0,55 m) contre le scintillement. Limites : routes à plat, sol plat.
- `exports/<zone>_landmarks.json` : 20 tours les plus hautes (nom, centre est/nord, hauteur, rayon). `src/dronepath.py` (spirale de descente, testée) et
  `blender/drone_scene.py` (import du GLB, ciel, soleil, caméra animée, rendu optionnel) : **le script Blender est NON TESTÉ** (pas de Blender ici).
- **Pour cerner le saut 445 <-> 516 m** : `export_digest` (empreinte id + hauteur des bâtiments dessinés) et `hidden_digest` (empreinte des emprises écartées) ; `reports/hidden_pruned.csv`
  (qui est écarté, par qui, de quelle hauteur). Les deux runs 0.6.7 et 0.6.9 ont la **même empreinte de hauteurs connues (56d9c6ffef37)** : le saut vient donc après l'étape 13
  (export ou écartement), pas des données connues ; à confirmer avec ces empreintes au prochain saut.
- **Défaut corrigé** : `labels_tool import-ai` ne disait rien quand il n'importait aucune ligne (`audit_100_complete.csv` : « 0 ajoutées ») ; il affiche maintenant lignes lues, colonnes
  trouvées, s'arrête s'il n'y a rien d'exploitable, et détecte le séparateur (`;` des CSV réenregistrés par Excel). Nouvelle commande `rename` (ia_a -> ia_claude, etc.).
- Run v0.6.9 : 98 tests OK ; `human_labels_applied` = 60 (les 81 étiquettes IA ne sont plus appliquées comme humaines) ; `max_height_m` 516 (Six Senses Residences, chantier) ;
  `chantier_above_suspect_height` = 1, `above_suspect_height` = 0.

## 0.6.9
- **Étiquettes IA séparées des étiquettes humaines.** Les deux jeux d'audit viennent de Claude et de ChatGPT (pas d'un humain) : or `labels/human_labels.csv` est
  appliqué par 03/12/13 en `class_method = 'human'` (confiance 1,0, priorité absolue) et sert de vérité terrain à 11 (évaluation, sonde). Au run suivant l'import,
  81 étiquettes IA auraient été écrites comme humaines. Nouveau `labels_tool.py` : `demote` (retire du magasin humain, range chez l'annotateur IA ; ne retire
  jamais une classe différente), `import-ai`, `status` (comptes, accord deux à deux, kappa, consensus), `consensus` (-> `labels/consensus_labels.csv`).
  Magasin `labels/ai_labels.csv` : une ligne par bâtiment et par annotateur.
- `audit_score.py --labeler NOM` : tout nom autre que `human` range les étiquettes dans `ai_labels.csv`, écrit `audit_metrics_<source>_<NOM>.json` et n'alimente aucune
  porte d'application.
- Mesuré sur les deux jeux (78 bâtiments communs) : accord 55 % (kappa 0,46) ; 43 bâtiments en consensus (villa 15, commercial 15, chantier 6, tour 3, immeuble 2,
  annexe 1, autre 1) ; la vision est juste sur 27 de ces 43 (63 %) : indicatif, étiquettes IA et échantillon petit.
- `docs/PLAN.md` : plan de développement 0.6.9 -> 1.0, points de contrôle chiffrés, rôle de LM Studio / Ollama, risques de licence.
- Run v0.6.8 : 93 tests OK ; restauration de la porte ML (0,167 sur 60) et de la mesure vision (0,37 sur 81) confirmées ; l'audit ciblé `--pred villa_maison --n 30`
  n'a trouvé que **14** bâtiments prédits « villa_maison » avec photo locale (donc au plus 14 à auditer, pas 30).

## 0.6.8
- **Audit de 100 bâtiments (vision)** : 81 étiquetés, 19 « je_ne_sais_pas » (9 sur des bâtiments prédits « autre »). Exactitude de la vision (zero-shot,
  near3_80) **0,37 (IC 95 % 0,27-0,48)** contre 0,27 pour « toujours commercial_public » ; échantillon `mixed` = moitié des cas les MOINS sûrs, donc estimation
  pessimiste de l'exactitude sur l'ensemble. Précision par classe prédite (n, borne basse de Wilson) : villa_maison 8/8 (0,68), commercial_public 9/16 (0,33),
  chantier 5/9 (0,27), tour 3/10 (0,11), immeuble_residentiel 2/11 (0,05), annexe 1/9 (0,02), autre 2/17 (0,03). Seule `villa_maison` est prometteuse.
- **Deux jeux d'étiquettes qui divergent** : `audit_labels_100.csv` (export de l'outil, utilisé) et `audit_100_complete.csv` (avec colonnes `confidence` et
  `comment`, auteur non précisé) s'accordent à **55 % (kappa 0,46)** sur 78 bâtiments communs ; l'accord monte avec la confiance annoncée (0,68 si « élevée », 0,29 si
  « faible »). Confusions : villa/immeuble résidentiel, commercial/immeuble, tour/chantier. Tant que deux lectures s'accordent à 55 %, une exactitude mesurée contre
  une seule est plafonnée. Le second fichier n'est PAS importé dans `labels/human_labels.csv`.
- **Défaut corrigé (le mien)** : `audit_score` retombait sur la source « ml » quand le CSV n'avait pas de colonne `source` : l'audit vision (0,37) a écrasé
  `audit_metrics_ml.json` et `audit_metrics.json`, la porte du ML géométrique (0,167 sur 60 labels ; borne basse 0,09 -> 0,27). Effet pratique nul (< 0,70),
  mais mesure fausse. Désormais : colonne `source` du CSV > `--source` > `reports/audit_sample_meta.json` (écrit par 09) > « unknown » (n'alimente aucune porte).
- `09_audit_sample.py --pred CLASSE` : n'audite que les bâtiments prédits dans cette classe (stratégie `random` par défaut dans ce cas) pour mesurer la
  précision d'une classe sans biais. `audit_score` ajoute `wilson_lower` par classe prédite.
- Run v0.6.7 : 92 tests OK ; `max_height_m` redevenu **445** (Aeternitas) sans que le code touche aux hauteurs connues ; `known_heights_digest` = 56d9c6ffef37
  (444 hauteurs). Le 516 de Six Senses Residences n'est plus dans le jeu de données de ce run : la donnée amont change entre runs (cause non tracée).

## 0.6.7
- **516 m identifié** (`reports/tallest.csv`, run 23e723c7) : « Six Senses Residences », classe `chantier`, source OSM/Overture : hauteur PRÉVUE d'un
  bâtiment en construction, pas une erreur de pipeline. Suivent « Aeternitas » 445 m (OSM), **Marina 101 425 m (hauteur DEWA calibrée, conforme à la
  hauteur publiée de cette tour, que je cite de mémoire)**, Princess Tower 414, 23 Marina 392, Ciel Tower 366, Elite Residence 360. Les chantiers sont
  exemptés de l'avertissement `suspect_height` (compte à part : `chantier_above_suspect_height`).
- **Toujours inexpliqué** : pourquoi le plus haut est passé de 445 (run 0f2835d2, 0.6.3) à 516 (run d948ffc5, 0.6.4) alors que le journal montre les
  caches OSM/Overture « cached » à chaque run depuis le 1er décembre, et pourquoi Ciel Tower vaut 377 m dans `dewa_gaps.csv` (run 0.6.3) et 366 m dans
  `tallest.csv`. Les hauteurs connues ont donc changé entre ces runs ; la cause amont n'est pas tracée. Nouveau : `known_heights_n` et
  `known_heights_digest` (empreinte des hauteurs connues, étape 13) : si elle change d'un run à l'autre alors que le code ne touche pas aux
  hauteurs, la donnée amont a changé. Piste : `data/manifest.json` (empreintes des fichiers bruts) à comparer.
- Chevauchements (`overlaps.csv` nouveau format, 112 paires) : 0 aire quasi égale, 46 emprises < 5 % de la grande, 37 entre 5 et 20 %, 25 entre 20 et
  50 %, 4 entre 50 et 90 % : ce sont des parties dans des contours, l'élagage de rendu est adapté.
- Les noms arabes de `tallest.csv` sont corrects en UTF-8 ; l'affichage déformé venait de `Get-Content` (PowerShell 5.1 lit en ANSI) : utiliser
  `Get-Content -Encoding UTF8`.
- Run v0.6.6 : 91 tests OK ; DEWA calibré (0,662 ; 0,612) ; export 2 587 bâtiments en 1,6 s.

## 0.6.6
- **Correction d'une erreur d'analyse de 0.6.5** : j'avais attribué `max_height_m` 445 -> 516 m aux estimateurs de prisme. C'est faux : en v0.6.5
  l'estimateur est revenu à `z_abs_max` (pente 0,973, décalage -0,59 m, comme en 0.6.3) et `prism_vs_abs_conflicts` = 0 sur les 2 149 bâtiments DEWA
  (`dewa_height_conflicts.csv` vide) ; pourtant 516 m persiste, et le bâtiment le plus haut (`fa065f2e-2ea3-41e0-9833-84a2e5936d47`) a pour source
  `osm_overture` (hauteur connue, non issue de DEWA). **Cause du passage de 445 à 516 entre les runs 0f2835d2 (0.6.3) et d948ffc5 (0.6.4) : inconnue.**
  Les comptes par source (402 / 269 / 154 / 1 762) sont identiques. Pistes non vérifiées : changement du cache OSM/Overture ou de tes labels entre les
  deux runs, ou une hauteur OSM erronée jusque-là masquée (plus haut bâtiment attendu dans la zone : ~445 m).
- Acquis : les prismes DEWA ont partout la même hauteur que l'altitude absolue du toit (0 conflit > 5 m sur 2 149 bâtiments) : base à z = 0 sur
  toute la zone, pas seulement sur les 369 paires. Les estimateurs de prisme n'apportent rien ; ils restent comme garde-fou (charge de la preuve).
- `14_export_3d` écrit `reports/tallest.csv` (les 20 plus hauts : id, nom, classe, hauteur utilisée, source) et avertit si un bâtiment dépasse
  `export.suspect_height` (450 m). `export_rows` renvoie aussi le nom.
- Run v0.6.5 : 90 tests OK, 13 étapes OK, DEWA calibré (0,662 ; borne basse 0,612).

## 0.6.5
- **Régression de v0.6.4 corrigée** : les 3 estimateurs de prisme (`h_ent_max`, `h_ent_p98`, `h_span`) ont donné sur les 369 paires connues EXACTEMENT
  les mêmes scores que `z_abs_max` (part dans la tolérance 0,662 ; erreur médiane 7,941 ; R2 0,653 pour les trois). Lecture (déduite des
  scores identiques, non vérifiée directement) : la base des prismes est à z = 0 absolu (z_min = -cz) : la hauteur est l'altitude absolue du toit,
  pas de décalage de sol ; `z_min` n'apporte rien sur ces paires. Mais `h_ent_max` a été retenu sur un ex æquo et `max_height_m` de l'export est
  passé de 445 à 516 m : au moins un bâtiment SANS hauteur connue a été gonflé (aucun bâtiment de la zone ne mesure 516 m ; probable prisme qui
  descend sous zéro, non vérifié).
- **Charge de la preuve** : un estimateur de prisme ne remplace l'estimateur de base que s'il gagne >= 0,01 de part dans la tolérance
  (`calib.pick_with_burden_of_proof`). Retour à `z_abs_max` sur les données actuelles, donc hauteurs de v0.6.3.
- Nouveau diagnostic `reports/dewa_height_conflicts.csv` (+ métrique `prism_vs_abs_conflicts`) : bâtiments où `h_ent_max` et `z_abs_max` divergent de
  plus de 5 m, ou hauteur de prisme / toit > 450 m, avec nom, classe et source finale : à lire pour trouver le coupable du 516 m.
- `14_export_3d` indique `tallest` : [identifiant, source de hauteur, mesurée/défaut] du bâtiment le plus haut.
- Run v0.6.4 : 89 tests OK, 13 étapes OK, DEWA calibré (0,662 ; borne basse 0,612).

## 0.6.4
- **Nature de la couche DEWA établie** (`slpk_mesh_check`, 9 nœuds, 52 720 triangles, 245 entités) : `Rooftops3_WM`, 3DObject / MeshPyramid I3S 1.6,
  **82,4 % de l'aire en murs, 17,6 % en toits, 0 % de pentes**, sans texture (attributs : position, normale, UV, couleur), étendue verticale médiane
  d'une entité 23,5 m. Ce sont des **prismes (emprise extrudée, toit plat), pas des toits seuls** : le nom de la couche et mes docs (« facettes de
  toit ») étaient trompeurs. Conséquence : la couche est du LoD1 (comme mon export) mais avec des PARTIES de hauteurs différentes (podium + tour).
- **Millésime confirmé** (`dewa_gaps.csv`, 75 bâtiments à hauteur connue sans DEWA, dont 22 de >= 100 m) : Ciel Tower (377 m), Address Jumeirah
  Resort (303), Marina Gate 2 et 3, Vue de Lac, LIV Lux, Cavalli Tower, Sobha Seahaven, Viewz by Danube… : constructions récentes ou en chantier. 13 des 75
  sont déjà classés `chantier`. La couche ne couvre donc pas les bâtiments récents ; OSM/Overture reste la référence actuelle.
- 3 nouveaux estimateurs « hauteur de prisme » dans `fill_heights_from_dewa` (`h_ent_max`, `h_ent_p98` = toit - base de l'entité, `h_span` = sommet
  - base la plus basse du bâtiment) : indépendants de l'altitude du sol, utilisent `z_min` déjà présent dans ton cache `dewa_roofs`. La validation
  croisée choisit le meilleur parmi 11 ; si aucun ne bat `z_abs_max`, rien ne change. Test avec sol variable (l'altitude absolue y échoue).
- Run v0.6.3 : 88 tests OK ; résultats DEWA inchangés (0,662 ; borne basse 0,612) ; `slpk_mesh_check` en 2,1 s.

## 0.6.3
- **Rendu v0.6.2 validé** (captures Blender du 6 décembre) : 71 emprises cachées écartées (`hidden_pruned`), 2 587 bâtiments, 46 372 triangles,
  plus de pointillés visibles sur les façades. `overlap_near_equal_area` = 0 : aucun doublon à aires égales, ce sont des parties imbriquées.
  Un détail à contrôler : sur la capture avec sélection, une forme conique grise et des pointes sur des tours rouges (hauteur DEWA/GBA
  aberrante ou emprise dégénérée ; non diagnostiqué).
- **Question « Dubai_3D.slpk, source sûre ? »** : la SLPK vient du service `DEWA_Solar_Calculator_7_Building_Scene_Layer` (config `slpk.base_url`) ;
  le lien avec la couche « Dubai 3D Building Layer » du Scene Viewer (item 962efd58…) n'est pas vérifié ici. Deux risques non mesurés :
  **millésime (2019 ?)** : bâtiments récents absents, tours alors en construction sous-estimées (hypothèse pour les 22 tours sous-estimées de >
  40 m) ; **conditions d'utilisation** de la couche.
- `slpk_mesh_check.py` (nouveau) : échantillonne les nœuds les plus profonds et mesure la part d'aire de toits / murs / pentes, les attributs de
  sommets, les matériaux et les métadonnées de la couche -> `reports/slpk_mesh_check.json`. Dit si la SLPK contient de vrais volumes (murs) ou
  seulement des toits, donc si on peut l'exporter directement en 3D au lieu d'extruder des emprises.
- `13_ingest_dewa` : `dewa_vs_known.csv` a une colonne `name` ; nouveau `reports/dewa_gaps.csv` (bâtiments à hauteur connue SANS facette DEWA,
  du plus haut au plus bas) et métriques `known_without_dewa`, `known_ge100_without_dewa` : si des tours récentes y figurent, le millésime est confirmé.

## 0.6.2
- **Chevauchements mesurés (run bacd9606, v0.6.1)** : 112 paires d'emprises, dont **109 à >= 99 %** (la plus petite est entièrement dans la plus
  grande) et 1 seule à moins de 50 % ; 153 bâtiments impliqués (5,8 %) ; une grande emprise en contient jusqu'à 12 (parties dans un contour).
  Ce sont des emprises imbriquées, pas des voisins : quand la petite a la même hauteur que la grande, toits et murs se confondent
  (scintillement = pointillés vus dans Blender). Hypothèse non vérifiée : les hauteurs égales.
- **Élagage de rendu** (`export.prune_hidden: true`) : une emprise contenue (>= 99 %) dans une plus grande ET pas plus haute (0,5 m près) n'est pas
  dessinée : elle est invisible dans le volume de la grande. Une emprise contenue mais plus haute (tour sur podium) est conservée. Les
  données ne sont pas modifiées ; `hidden_pruned` donne le nombre d'emprises écartées.
- `overlap_pairs` renvoie (petite, grande, recouvrement de la petite, rapport d'aires) ; `reports/overlaps.csv` : `inner_id,outer_id,
  overlap_of_inner,area_ratio` ; nouvelle métrique `overlap_near_equal_area` (doublons probables : recouvrement >= 99 % et aires à 10 % près).
- Run v0.6.1 : 85 tests OK, DEWA reproductible (0,662 ; borne basse 0,612 ; dispersion 0,022), export en 1,6 s avec le diagnostic.

## 0.6.1
- **Rendu validé dans Blender 5.1** (captures du 6 décembre) : échelle en mètres, Z vers le haut, un objet par classe, couleurs, normales et
  cylindres corrects. Défaut visible : traits en pointillés sur des façades de tours (murs superposés d'emprises qui se chevauchent).
- **Mesure DEWA non reproductible, corrigée** : la part dans la tolérance valait 0,656 / 0,667 / 0,659 sur trois runs aux données identiques
  (plis de validation croisée dépendant de l'ordre des lignes renvoyé par DuckDB) alors que le seuil est 0,60. `evaluate_estimator` trie
  les paires et répète la validation croisée 10 fois (graines fixes) : sur le CSV, **0,662, borne basse 0,612, quel que soit l'ordre**.
  La dispersion entre découpages est de 0,022 (`cv_tol_spread`) : la marge de 0,012 au-dessus du seuil reste faible.
- `.\run.ps1 export --color-by source` : les arguments supplémentaires sont maintenant transmis (échec constaté en v0.6.0).
- `14_export_3d` mesure les chevauchements d'emprises (`overlap_pairs_ge10pct`, `overlap_pairs_ge50pct`, `reports/overlaps.csv`) : à lire pour
  savoir combien de bâtiments sont des doublons Overture/OSM (à fusionner) plutôt que de vrais bâtiments voisins.

## 0.6.0
- **Export 3D LoD1** (`14_export_3d.py`, `.\run.ps1 export`, aussi dernière étape optionnelle du pipeline) : chaque emprise est extrudée jusqu'à
  sa hauteur -> `exports/<zone>_lod1.glb` (+ `.obj` / `.mtl`). Un maillage et un matériau par classe ; `--color-by source` colore par origine de
  la hauteur (bleu OSM/Overture, vert DEWA, orange GBA, rouge = hauteur par défaut) pour contrôler le rendu. Sol plat, sans plancher, 1 unité =
  1 m, Y vers le haut (Blender l'importe correctement en Z vers le haut). Bâtiments sans hauteur : `export.default_height` (6 m), comptés dans
  `default_height_used`. `mesh3d.py` (pur) : projection locale, triangulation en oreilles avec trous (pont), murs sortants, écriture GLB/OBJ.
- Résultat du run v0.5.2 sur ta machine (73 tests OK) : DEWA **calibré** : `z_abs_max`, part dans la tolérance 0,667, borne basse 0,617
  (seuil 0,60), pente 0,973, décalage -0,59 m, 1 579 hauteurs GBA remplacées, 201 inconnus remplis, `unknown_dewa_ge100` = 13 (classes
  inchangées : `dewa_in_classes: false`). Sources de hauteur : dewa 1 780, osm_overture 444, gba 272, aucune 162.
- **Piège corrigé** : une fois DEWA calibré, `reports/dewa_vs_known.csv` contenait 2 149 lignes dont 1 780 où `known_height` recopiait
  `height_dewa` (circulaire, inutilisable pour valider). Il ne contient plus que les hauteurs OSM/Overture. `reports/*.csv` et `exports/` ne
  sont plus versionnés (`git rm --cached reports/dewa_vs_known.csv` si déjà suivi : le commit v0.5.2 n'a enregistré que des fins de ligne).
- Mesuré, NON livré : remplacer DEWA par GBA quand DEWA <= 45 m. Validation croisée imbriquée sur les 369 paires : 0,699 contre 0,667 dans la
  tolérance (seuil 45 m choisi à chaque pli), mais McNemar exact p = 0,23 (21 cas gagnés contre 13 perdus) : pas démontré. Dans la bande 12-50 m
  de l'ancien CSV, DEWA calibré a un biais de +22 m (GBA : -0,2 m) : surveiller les bâtiments de 12 à 50 m.

## 0.5.2
- **DEWA : le « R2 = 0,65 » venait de ~10 % de paires aberrantes, pas d'une couche inutilisable.** Analyse de `dewa_vs_known.csv`
  (369 paires, hors cible = rien n'a été relancé) : erreur absolue médiane **8,6 m**, 56 % des bâtiments à moins de 10 m, 64 % à moins de
  max(5 m ; 15 %) SANS aucun étalonnage ; Spearman 0,82. Mais 28 tours sous-estimées de plus de 40 m (22 ont une hauteur connue > 100 m ;
  médiane 3 facettes : le sommet manque) et 18 bâtiments surestimés de plus de 40 m (souvent une grande emprise de podium ou une
  étiquette OSM douteuse : OSM 15-25 m alors que GBA et DEWA disent 60-170 m). Les moindres carrés étaient tirés par ces points (pente 0,79,
  décalage +19 m, R2 0,65) ; sans les 10 % de pires résidus le R2 monte à 0,95 ; la régression robuste donne pente ~0,97, décalage ~-0,6 m :
  l'altitude absolue des toits DEWA ~ hauteur réelle.
- `calib.py` (nouveau, pur, testé) : droite de Huber (départ Theil-Sen, échelle fixée), tolérance max(5 m ; 15 %), borne basse de Wilson,
  validation croisée 5 plis. `fill_heights_from_dewa` choisit l'estimateur sur la part de bâtiments dans la tolérance **hors échantillon**
  et exige une borne basse >= `heights.dewa_min_tol_lower` (0,60, mon choix, à ajuster) et une pente dans [0,7 ; 1,4]. Remplace
  `dewa_min_r2`. Sur le CSV : meilleur estimateur `z_abs_max`, part 0,664, borne basse 0,614 : **passe de justesse** (marge 0,014).
- Les hauteurs DEWA ne servent PAS aux règles de classe tant que `heights.dewa_in_classes` est faux (défaut) : échantillon de validation
  biaisé (bâtiments à hauteur connue) et `08_ml_classify` entraîne sur la règle de hauteur (fuite). `unknown_dewa_ge100` donne le nombre
  d'inconnus qu'elles feraient passer en tour si on l'activait.
- Défaut corrigé pendant le développement : l'échelle MAD ré-estimée à chaque itération faisait dériver l'ajustement (pente 0,39 sur des
  données synthétiques) ; elle est désormais fixée une fois.
- Nouvelles métriques : `tol_table` (8 estimateurs), `cv_tol`, `cv_tol_lower`, `cv_med_ae`, `cv_gt50`, `identity_tol`, `dewa_in_classes`.

## 0.5.1
- DEWA sur Marina : 21 444 facettes, 2 149 bâtiments couverts, mais étalonnage insuffisant (369 paires, R2 0,65, pente 0,79,
  décalage +19 m, RMSE brute 46 m). **Défaut corrigé** : en cas d'étalonnage insuffisant, la v0.5.0 remplaçait quand même 1 579
  hauteurs GBA (fiables sous 50 m) par des valeurs DEWA non étalonnées. `height` n'est désormais modifiée que si l'ajustement est bon ;
  sinon la valeur brute reste dans `height_dewa` (diagnostic).
- 8 estimateurs de toit comparés (relatif/absolu x médiane/p90/p98/max) ; `reports/dewa_vs_known.csv` pour analyser les écarts.
- `docs/HANDOFF.md` (passation), `.\run.ps1 pack` (archive du projet sans données ni secrets).

## 0.5.0
- **Couche 3D DEWA exploitée** : la SLPK (`Rooftops3_WM`, 3DObject, I3S 1.6, 5 232 nœuds, EPSG:3857) ne contient que l'attribut OBJECTID ;
  la hauteur est donc déduite de la géométrie des toits. `13_ingest_dewa` décode les tampons de sommets (`i3s_geom.py`), extrait une
  facette par entité, la rattache au bâtiment qui la contient, et **étalonne** l'altitude contre les hauteurs connues (régression) ;
  hauteur DEWA = source `dewa` (ou `dewa_unreliable` si l'ajustement est mauvais, ignorée pour classer). Remplace les hauteurs GBA.
- Mesure GBA par tranche de hauteur connue : 0-12 m biais +0,9 / MAE 3,2 ; 12-50 m biais -0,2 / MAE 12,8 ; 50-100 m biais -30 ;
  plus de 100 m biais -99 : fiable sous ~50 m, inutilisable pour les tours.
- Correctif : l'attribut OBJECTID I3S 1.6 est décrit par `objectIds` (et non `attributeValues`).

## 0.4.2
- **Hauteurs GBA mesurées sur Dubaï** (338 bâtiments ayant aussi une hauteur connue) : biais -49,8 m, MAE 53 m, RMSE 76 m : GBA
  sous-estime fortement. Effet pervers constaté : « villa_maison » passait de 319 à 1 357 (hauteurs GBA faibles = règle « bâtiment bas »).
  Les hauteurs GBA sont désormais **ignorées par la classification** (elles servent à l'extrusion 3D, avec `height_source = 'gba'`) ;
  l'étape 12 publie l'erreur par tranche de hauteur connue (`vs_known_by_bin`).
- **SLPK DEWA** : `slpk.py` (lecture I3S : JSON, tampons d'attributs), `inspect_slpk.py` (rapport `reports/slpk_inspect.json`),
  `slpk_fetch_attributes.py` (le script de téléchargement initial ne récupérait que l'attribut `f_0`).

## 0.4.1
- **Bug bloquant** : `07_manifest` plantait (`PermissionError`) dès que `data/raw/gba/` existait : il hachait aussi les dossiers. Il ne lit
  plus que les fichiers et résume le contenu de `gba/` par tailles (sans empreinte).
- `fetch_gba` : `produce_lod1.py` plantait sous Windows (emoji dans un `print`, console cp1252) : UTF-8 forcé ; `fiona` manquant détecté
  avant de lancer le script (`.\run.ps1 heights`). Les fichiers déjà téléchargés (650 Mo) sont conservés.
- Coordonnées GBA déjà en degrés détectées automatiquement (certains fichiers ODbL).

## 0.4.0
- **Hauteurs** (83 % manquantes) : `fetch_gba.py` télécharge GlobalBuildingAtlas (TU Munich, hauteurs LoD1 modélisées sur imagerie
  PlanetScope, CC BY-NC 4.0 : usage non commercial) pour la tuile de Dubaï et lance le script officiel `produce_lod1.py` ;
  `12_ingest_heights` lit le résultat en flux, apparie chaque bâtiment (recouvrement >= 50 %), complète `height` sans jamais
  remplacer une hauteur connue (`height_source = 'gba'`), puis reclasse et réapplique les labels humains.
- Qualité mesurée sur Dubaï : biais, MAE et RMSE de GBA contre les hauteurs connues (métriques de l'étape).
- Les tours déduites d'une hauteur GBA ont `class_method = 'gba_height_rule'` (confiance 0.6, exclues de l'entraînement du ML).

## 0.3.4
- Rapport de vision : exactitude d'une réponse constante (baseline majoritaire), probabilité d'obtenir mieux que la baseline par hasard,
  rappel par classe, et **tests de McNemar appariés** de chaque cellule contre la référence (`tests_vs_baseline`).
- Lecture de la v0.3.3 (48 bâtiments, 42 % de « autre ») : aucun écart entre cellules n'est significatif ; sur les 28 vrais bâtiments
  le zero-shot ne trouve que 32 % (tours : 2 sur 13) contre 46-54 % pour la sonde (tours : 10-11 sur 13).

## 0.3.3
- Mesure v0.3.2 sur les mêmes 57 bâtiments : zero-shot 42 %, pondération par visibilité 25 %, sonde 55 %, empilement 40 %
  (zero-shot v0.3.1 avec les 3 photos les plus proches : 59 %). Des photos lointaines montrent d'AUTRES bâtiments : la pondération par
  visibilité prenait n'importe quelle tour pour la cible (15 « autre » sur 21 prédits tour ou commercial).
- **Recadrage sur le bâtiment visé** : la fenêtre horizontale de l'image où se projette l'empreinte du bâtiment (cap + position de la
  caméra + champ supposé `fov_deg`), complétée en carré. Une photo où le bâtiment est hors champ est écartée (mauvaise liaison).
- **Banc d'essai apparié** : 4 variantes de choix de photos (proches / réparties, entière / recadrée) x méthodes, évaluées sur les mêmes
  bâtiments étiquetés. `vision_metrics.json` : une cellule par `variante/méthode`.
- `audit_score` prévient quand le fichier n'apporte aucun nouveau label (cas où l'ancien CSV est relu).

## 0.3.2
- **Test en échec corrigé** (`save_photos` : DuckDB 2.0 refuse `register()` si un résultat de la connexion n'est pas consommé) : curseur dédié. C'était aussi la cause du CI rouge.
- Lecture de `vision_metrics.json` (49 bâtiments) : le zero-shot reconnaît les 20 bâtiments « autre » mais seulement 2 tours sur 13 ;
  la sonde reconnaît 10 tours sur 13 mais moins bien « autre » et « commercial ». Les deux méthodes sont complémentaires.
  Hypothèse : à 8-80 m on ne voit que le pied d'une tour, et « autre » = souvent « le bâtiment n'est pas visible sur la photo ».
- Photos réparties sur les distances (proche / moyen / loin, 6 par bâtiment, jusqu'à 250 m) au lieu des 3 plus proches.
- Quatre méthodes comparées : zero-shot, zero-shot pondéré par la visibilité, sonde (embeddings pondérés), empilement
  (sonde + zero-shot + géométrie). Retenue : meilleure borne basse de l'IC 95 %. Avec 49 labels, les intervalles se chevauchent encore.

## 0.3.1
- **Performance** : les insertions de photos se faisaient ligne par ligne (`executemany`, ~4 ms/ligne) : c'est ça, et non Mapillary,
  qui coûtait ~90 % des 97 min de moissonnage (et 28 min pour 9 tuiles vectorielles). Insertion en masse via Arrow ; le décodeur
  de tuiles vectorielles traite 50 000 points en 0,5 s.
- **Bug** : la porte d'application de `11_vision_classify` ne s'ouvrait jamais, même avec une exactitude suffisante (message « () » vide).
- Mode `vector` validé sur le pilote (rappel 100 % au contrôle) : devient le mode par défaut.
- Vision : embeddings CLIP mis en cache ; **sonde linéaire** entraînée sur tes labels, comparée au zero-shot sur les mêmes labels
  (le zero-shot seul : ~57 % d'exactitude, IC 95 % 43-70 %). La méthode à la meilleure borne basse est retenue.
- Audit : `09_audit_sample` utilise les photos locales (plus de liens périmés), 3 photos par bâtiment, raccourcis clavier, progression
  conservée, tirage `mixed` (moitié incertains, moitié aléatoire stratifié) ; `audit_score` sépare les mesures par source (vision/ml).

## 0.3.0
- `11_vision_classify` : classification zero-shot des façades par CLIP sur les photos Mapillary reliées aux bâtiments
  (téléchargement parallèle avec cache disque, URL périmées renouvelées, agrégation par bâtiment, évaluation sur les labels humains,
  écriture dans `class` seulement si la borne basse de l'exactitude mesurée atteint le seuil).
- `audit_score` retrouve seul le dernier `audit_labels*.csv` (Téléchargements, `audit.search_dirs`).
- `.\run.ps1 vision` installe les dépendances (PyTorch CUDA 12.8 pour RTX 50xx), `.\run.ps1 gpu` vérifie le GPU.

## 0.2.5
- Audit humain de 60 bâtiments : exactitude réelle du ML géométrique ~17 % (IC 95 % : 9-28 %), très loin des 86 % de la validation
  croisée. Cause : parmi les « inconnu », 15 sur 60 sont des tours sans hauteur et 23 sont « autre » ; le modèle ne connaissait ni l'un ni l'autre.
  Les prédictions ML ne sont donc plus écrites dans `class` tant que l'audit ne les valide pas (`ml.apply_requires_audit`).
  Elles restent consultables dans `ml_predictions`. `tour` devient une classe du modèle (sans fuite, hauteur non utilisée).
- Mapillary : le contrôle d'intégrité a mesuré 32 % de rappel (2877/8996 images) même avec des tuiles de 0.003 degré : les grosses
  tuiles répondent lentement avec des résultats partiels, sans jamais atteindre `limit`. Tuile 0.0015, subdivision aussi sur réponse
  lente (`mapillary_slow_s`), latences p50/p95 dans les métriques, contrôle sur des tuiles de 0.0005.

## 0.2.4
- Correctif `09_audit_sample` : tri aléatoire non supporté dans une fenêtre DuckDB -> tri déterministe par hash.
- ML : l'exactitude de validation croisée était optimiste (fuite : les étages définissaient les labels ET servaient de variable).
  Les classes dérivées des étages ont maintenant `class_method = floors_rule` et ne servent plus d'exemples.
  Hauteur/étages retirés des variables par défaut (absents chez les « inconnu »), modèle régularisé, probabilités calibrées
  (médiane précédente de 1.0 : surconfiance).
- Nouveau `10_verify_mapillary` : contrôle d'intégrité (rappel sur petites tuiles). Tuile initiale 0.003 degré.
  Constat : deux moissonnages du pilote ont donné 16 374 puis 20 446 images, avec seulement ~4 700 en commun.
- OSM : les couches déjà téléchargées sont réutilisées (`--force` pour refaire) : -2 min par lancement.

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
