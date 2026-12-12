# Textures du sol (optionnelles, CC0)

Dossier par couche ; chaque dossier contient au plus : `color.jpg|png` (obligatoire pour activer la couche), `normal.jpg|png` (carte OpenGL, pas DirectX),
`roughness.jpg|png`, `tile_m.txt` (une seule valeur : mètres couverts par une répétition ; défaut ground 6, road 5, path 2).

    assets/textures/ground/color.jpg  normal.jpg  roughness.jpg  tile_m.txt     sable / sol
    assets/textures/road/ ...                                                   asphalte
    assets/textures/path/ ...                                                   dalles, trottoirs, sentiers

Sans color.* dans un dossier, la couche reste en bruit procédural. Les textures ne sont pas versionnées (voir .gitignore) ; noter la source et la licence dans `SOURCES.txt` du dossier.
