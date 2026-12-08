r"""Cherche un bâtiment par nom dans l'index de l'export 3D : ce que les données savent de lui (hauteur, source, position).

    python src\find_building.py "Time Place"
    python src\find_building.py "Marina 101"
Si rien n'est trouvé, le bâtiment est absent d'OSM/Overture sous ce nom : donne sa position à blender\drone_scene.py avec --lonlat LON,LAT --height H.
"""
import sys

import buildings_index
from common import load_config, path


def main():
    if len(sys.argv) < 2:
        raise SystemExit('usage : python src\\find_building.py "nom"')
    cfg = load_config()
    index = buildings_index.load_index(path("exports", f"{cfg['area']}_buildings_index.json"))
    if not index:
        raise SystemExit("Index absent : lance d'abord  .\\run.ps1 export")
    hits = buildings_index.search(index, " ".join(sys.argv[1:]))
    if not hits:
        print(f"Aucun bâtiment nommé comme « {' '.join(sys.argv[1:])} » parmi {len(index)} bâtiments nommés.")
        return
    for b in hits:
        known = {"defaut": "hauteur INCONNUE (6 m par défaut)", "aucune": "hauteur INCONNUE"}.get(b["height_source"], b["height_source"])
        print(f"{b['name']} | classe {b['class']} | {b['height_m']} m ({known}) | est {b['east_m']} m, nord {b['north_m']} m, rayon {b['radius_m']} m | id {b['id']}")


if __name__ == "__main__":
    main()
