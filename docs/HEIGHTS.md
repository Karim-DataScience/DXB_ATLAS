# Hauteurs des bâtiments (GlobalBuildingAtlas)

83 % des bâtiments du pilote n'ont pas de hauteur : sans elle, pas de 3D LoD1 correcte. GlobalBuildingAtlas (TU Munich, 2025)
fournit une hauteur modélisée (imagerie PlanetScope 3 m) pour presque tous les bâtiments du monde ; l'article annonce une RMSE de 1,5 à
8,9 m selon les continents. **Licence : CC BY-NC 4.0 (usage non commercial)**. Sur Dubaï, la qualité est mesurée par l'étape 12 contre les
hauteurs connues (OSM/Overture) : lis `vs_known_bias`, `vs_known_mae`, `vs_known_rmse` dans `.\run.ps1 status`.

## Étapes
    .\run.ps1 heights                       # installe fiona (requis par le script officiel produce_lod1.py)
    python src\fetch_gba.py --dry-run     # liste les fichiers de la tuile e055_n30_e060_n25 et leur taille
    python src\fetch_gba.py               # télécharge (plusieurs Go, ~1 Go par fichier) et lance produce_lod1.py
    .\run.ps1 run                         # 12_ingest_heights complète `height`, reclasse, réapplique tes labels

Prévois de l'espace disque (data\raw\gba, plusieurs Go) et du temps : la fusion des emprises et des hauteurs lit des fichiers de ~1 Go.
La tuile est cherchée par son nom (heights.tile dans config.yaml : ouest, nord, est, sud).

## Règles
- Une hauteur déjà connue (OSM/Overture) n'est JAMAIS remplacée ; les autres reçoivent la hauteur GBA (`height_source = 'gba'`).
- Appariement : le polygone GBA qui recouvre le plus le bâtiment, à au moins `heights.min_overlap` (0,5).
- Les tours déduites d'une hauteur GBA ont `class_method = 'gba_height_rule'` (confiance 0,6) et ne servent pas à entraîner le ML.
- Le calcul est mis en cache (signature des fichiers) : les lancements suivants ne relisent pas les Go.

## Dépannage
| Symptôme | Action |
|---|---|
| « Aucun fichier pour la tuile » | vérifier `heights.tile` ; relancer avec `--dry-run` |
| `No module named 'fiona'` | `.\run.ps1 heights`, puis relancer `fetch_gba.py` (les fichiers sont conservés) |
| `UnicodeEncodeError ... cp1252` | corrigé en v0.4.1 (UTF-8 forcé) |
| `produce_lod1.py a échoué` | lire la fin du message ; essayer `python produce_lod1.py --help` dans `data\raw\gba` ; installer ses dépendances |
| « Aucune entité GBA dans la zone » | la zone (`area`) n'est pas dans la tuile téléchargée |
| RMSE élevée contre les hauteurs connues | n'utiliser GBA que pour trier (bas / moyen / haut), pas pour des mètres exacts |
