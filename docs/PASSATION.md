# Passation — dxb-atlas 0.22.1 (27 décembre 2026)

## Message à coller au début de la nouvelle discussion
> Lis PASSATION.md. Résume en 10 lignes l'état et la priorité, puis fais la priorité n° 1 (fiches des tours à moins de 1 km du Burj Khalifa).
> Réponses en français, directes et chiffrées. Chaque livraison : zip + version + CHANGELOG + commandes PowerShell et git, en disant ce qui n'est pas testé.

À joindre : ce fichier, le zip du projet (`DXB_ATLAS_v0_22_1_passation.zip`), les trois dernières images de `exports\videos\`,
`exports\downtown_bay_buildings_index.json` et `reports\tallest.csv` (ces deux fichiers ne sont pas dans le zip).

## Objectif et règles fixées par Karim
- Ville réaliste (Dubaï, d'abord autour du Burj Khalifa ou de la Marina), bâtiments proches ou identiques aux vrais.
- **Pas de vidéo finale** tant qu'au moins 70 % des bâtiments ne sont pas réalistes.
- Sol, arbres, routes et chemins photoréalistes. Prêt à télécharger textures et modèles (Poly Haven ou autre).
- Intéressé par des images satellite à labelliser pour typer les maisons des zones pavillonnaires.
- Le module doit resservir à d'autres projets (Stake Immo est un projet à part, mis de côté).
- Unreal Engine 5.8 : à étudier dans une discussion dédiée, pas maintenant (voir `docs/PASSATION_UE5.md`).

## Machine
Windows, PowerShell 5.1, `D:\DXB_ATLAS`, venv `.venv`, Blender 5.1 (`D:\Program Files\Blender Foundation\Blender 5.1\blender.exe`),
RTX 5070 Ti Laptop (Cycles OptiX), ffmpeg installé. Zips téléchargés dans `$env:USERPROFILE\Downloads`.
Dépôt : https://github.com/Karim-DataScience/DXB_ATLAS (branche main, dernier commit vu : a84c2d2 ; dernier tag connu : v0.17.2 ou 0.20.0, à vérifier).

## Commandes
```powershell
cd D:\DXB_ATLAS
.\run.ps1 test                                                    # 260 tests en 0.22.1
.\.venv\Scripts\python.exe src\run_pipeline.py --area downtown_bay --steps 14_export_3d
.\render.ps1 -Shot burj_khalifa                                   # 3 images de contrôle dans exports\videos
```

## Ce qui marche
- `downtown_bay` : 14 367 bâtiments dessinés, couronne de contexte de 18 292 volumes, 2 405 toits avec acrotères et édicules.
- Burj Khalifa en modèle 3D, seul bâtiment « réel ».
- 11 905 arbres instanciés (7 984 palmiers procéduraux, 3 921 arbres Poly Haven) et 3 921 arbustes.
- Textures Poly Haven (`assets\polyhaven`, téléchargées par `get_polyhaven.ps1`), soleil aligné sur le HDRI, Cycles 128 échantillons.
- Trajectoire sans collision ; plan décrit dans `shots.json`.

## État des images 0.22.1
- Pelouses redevenues vertes, rose supprimé.
- Le sol est maintenant trop pâle et gris-blanc : le sable manque de chaleur et de contraste (`POLY_TONE` dans `blender/surfaces.py`).
- Tours voisines : boîtes à petites fenêtres. C'est le principal « cube blanc ».
- Temps par image fixe : 59 à 78 s (13 s avant les arbres détaillés). Temps d'une vidéo non mesuré depuis `use_persistent_data`.

## Lacunes mesurées (détail : document « Audit dxb-atlas » https://claude.ai/artifact/UKA86FmRayXNvXkCD93mH9)
- 10 938 bâtiments sur 14 449 sans type connu (76 %) ; 1 725 hauteurs par défaut (12 %).
- Tours de 100 m et plus estimées par DEWA : erreur moyenne 46 m, biais -41 m.
- 57 bâtiments nommés de 100 m et plus à moins de 1 km du Burj Khalifa, 153 à moins de 2 km (ancien index).
- Classification automatique rejetée ; 60 étiquettes humaines ; photos Mapillary reliées à 6 133 bâtiments.

## 0.23.0
Priorité 1 : l'outil de fiches est livré (`docs/FICHES.md`). Reste à remplir `labels\fiches_tours.csv` et à contrôler le rendu réel.

## Priorités
1. **Fiches des tours à moins de 1 km** : générer un CSV (id, nom, hauteur actuelle, lien photo) ; Karim remplit hauteur vérifiée, style de façade,
   couleur ; le rendu applique la fiche bâtiment par bâtiment (aujourd'hui les bâtiments d'une classe sont fusionnés : prévoir un attribut ou un maillage par style).
2. Réchauffer le sol ; vérifier l'échelle des textures en vue rapprochée.
3. Lotissements : regrouper les emprises identiques (et photos Mapillary), 6 à 10 maisons types.
4. Modèles 3D : Address Boulevard (non apparié), Dubai Mall (échelle 27 %, retiré du manifeste), fontaines.
5. Couronne de contexte : façades et toits au moins sur la partie proche ; tours lointaines trop basses.
6. Atteindre 70 % des pixels de bâtiment fidèles ou plausibles, puis vidéo.

## Images satellite
Google Maps interdit l'entraînement de modèles et le tracé de bâtiments à partir de son contenu. OpenAerialMap (CC BY 4.0) : couverture de Dubaï à vérifier.
Maxar Open Data : CC BY-NC, couverture non vérifiée. Voies sans images aériennes : formes des emprises et photos Mapillary.

## Avant toute publication
Origine et licence des modèles 3D inconnues ; hauteurs GBA sous CC BY-NC (usage non commercial). Voir `DATA_LICENSES.md`.

## Pour l'assistant : tester ici
L'extension spatiale DuckDB ne se télécharge pas directement. Dans un venv : `pip install duckdb==2.0.0 duckdb-extensions duckdb-extension-spatial==2.0.0 pytest numpy shapely pillow pyyaml pyarrow requests`,
puis `from duckdb_extensions import import_extension; import_extension('spatial')`, puis `pytest --ignore=tests/test_vision_select.py` (251 passés, 4 sautés en 0.22.1).
Ni Blender ni PowerShell ne sont disponibles : tout rendu et tout `.ps1` est « non testé » tant que Karim ne l'a pas lancé.
Pièges déjà rencontrés : appariement de noms partiel (modèles posés au mauvais endroit), lecture de la base après `con.close()`, motif Python absent d'un fichier dans un script de modification.
