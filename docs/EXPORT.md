# Export 3D LoD1

    .\run.ps1 export                                  # exports\pilot_marina_lod1.glb (+ .obj, .mtl)
    python src\14_export_3d.py --color-by source      # exports\pilot_marina_lod1_source.glb : d'où vient chaque hauteur ?

Blender : File > Import > glTF 2.0 (.glb). 1 unité = 1 m, origine = centre de la zone, sol plat à z = 0. Pour l'OBJ, garder les réglages
d'import par défaut (le fichier est en Y vers le haut).

## Scène complète (0.7.0)
Le GLB contient en plus des bâtiments : **sol** (un grand quadrilatère à -0,30 m), **eau** (Overture `water`, rognée à la zone), **routes** et **sentiers** (rubans à largeur par classe, à plat), **arbres** (OSM, low-poly).
`export.layers` dans `config.yaml` choisit les couches ; `--buildings-only` exporte les bâtiments seuls. Limites : routes à plat (ni ponts ni échangeurs), sol plat, eau sans vagues (matériau à faire dans Blender).
`exports\<zone>_landmarks.json` : les 20 tours les plus hautes (nom, centre est/nord en mètres, hauteur, rayon) ; `blender\drone_scene.py` s'en sert.

## Plan de drone dans Blender (NON TESTÉ hors Blender)
    & "C:\Program Files\Blender Foundation\Blender 5.1\blender.exe" --python blender\drone_scene.py -- --tower "Marina 101" --duration 20
Ajoute `--render` pour produire les images dans `exports\drone\`. Options : `--turns`, `--margin`, `--top-over`, `--end-height`. Adapte le chemin de Blender.

## Choisir le bâtiment du plan de drone
    python src\find_building.py "Time Place"          # ce que les données savent : hauteur, source, position
    ... --python blender\drone_scene.py -- --tower "Time Place" --still 300      # une image pour régler la lumière
    ... --python blender\drone_scene.py -- --tower "Time Place" --preview        # une image sur 20, rapide
    ... --python blender\drone_scene.py -- --tower "Time Place" --render         # animation complète
Bâtiment absent des données (récent, pas encore dans OSM) : `--name "Time Place" --lonlat LON,LAT --height H --radius R` ; LON,LAT = clic droit sur Google Maps (copie « lat, lon » : inverser).
Vidéo : `ffmpeg -framerate 30 -i exports\drone\frame_%04d.png -c:v libx264 -pix_fmt yuv420p exports\drone\video.mp4`.

## Façades et lumière
`--no-facades` désactive les fenêtres procédurales ; `--sun`, `--exposure` règlent la lumière. Toujours tester avec `--still N` avant un rendu complet.

## Règles
- Toit triangulé (trous reliés par un pont), murs verticaux, pas de plancher.
- Hauteur : `height` telle quelle, plancher `export.min_height` (3 m), plafond `export.max_height` ; absente -> `export.default_height` (6 m).
- La qualité de la hauteur dépend de sa source : OSM/Overture (connue), DEWA (médiane d'erreur ~8 m, sommets de tours parfois manquants),
  GBA (inutilisable au-dessus de ~50 m). Contrôle visuel : `--color-by source`.
- Pas de terrain (FABDEM prévu), pas de toits inclinés (LoD1), pas de texture.

## Élagage des emprises cachées
Une emprise contenue (>= 99 %) dans une plus grande et pas plus haute n'est pas dessinée (`export.prune_hidden`, métrique `hidden_pruned`). Une tour
sur un podium (contenue mais plus haute) reste. Détail des paires : `reports\overlaps.csv`.

## Limites connues (non testées sur tes données)
- Une emprise auto-intersectée donne un toit partiel : comptée dans `triangulation_failures` (avertissement).
- Grosses zones (Dubaï entier) : le GLB est écrit en une fois en mémoire ; à découper par quartier avant de passer à l'échelle.
