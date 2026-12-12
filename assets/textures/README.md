# Textures du sol (optionnelles, CC0)

Dossier par couche ; chaque dossier contient au plus : `color.jpg|png` (obligatoire pour activer la couche), `normal.jpg|png` (carte OpenGL, pas DirectX),
`roughness.jpg|png`, `tile_m.txt` (une seule valeur : mètres couverts par une répétition ; défaut ground 6, road 5, path 2).

    assets/textures/ground/color.jpg  normal.jpg  roughness.jpg  tile_m.txt     sable / sol
    assets/textures/road/ ...                                                   asphalte
    assets/textures/path/ ...                                                   dalles, trottoirs, sentiers

Sans color.* dans un dossier, la couche reste en bruit procédural. Les textures ne sont pas versionnées (voir .gitignore) ; noter la source et la licence dans `SOURCES.txt` du dossier.

Teinte (optionnel) : `tone.txt` = « saturation valeur » (défaut road 0.35 1.0, path 0.6 1.0, ground 1.0 1.0). Les textures Poly Haven d'asphalte et de dalles sont brunâtres ; baisser la saturation les grise.
Résolution : 2K suffit (4K = 3 couches x 3 cartes x 64 Mo décompressés en mémoire, chargement plus lent pour un gain invisible en 1080p).
