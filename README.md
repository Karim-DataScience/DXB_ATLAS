# Dubai Atlas

Base spatiale unique de Dubaï (bâtiments, routes, arbres, photos, monuments) fusionnée depuis des sources ouvertes.

## Installation
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    export MAPILLARY_TOKEN="MLY|..."        # optionnel mais recommandé

## Exécution (zone pilote définie dans config.yaml -> area)
    cd src
    python 01_ingest_overture.py   # bâtiments + routes Overture
    python 02_ingest_osm.py        # bâtiments, routes, arbres OSM (Overpass)
    python 03_build_db.py          # fusion, dédoublonnage, classification par règles
    python 04_harvest_media.py     # Mapillary + Panoramax + Wikidata
    python 05_link_media.py        # photo -> façade, monument -> bâtiment

Sorties : `data/dubai_atlas.duckdb` (tables buildings, roads, roads_osm, trees, photos, landmarks,
photo_building, landmark_building, vue building_coverage). Ouvrable dans QGIS (couche DuckDB) ou via Python.

## Limites connues (V1)
- OSM : relations multipolygones ignorées ; pour tout Dubaï, passer par l'extrait Geofabrik + ogr2ogr plutôt qu'Overpass.
- Liaison photo -> bâtiment : rayon sans gestion des occlusions (arbres, véhicules), donc approximative.
- KartaView non intégré ; Panoramax : couverture à vérifier sur Dubaï.
- La classification est pour l'instant basée sur des règles ; la segmentation satellite viendra à l'étape suivante.
- Licences : Overture (ODbL/CDLA selon couche), OSM (ODbL), Mapillary (CC-BY-SA), Wikidata (CC0). Les attributions sont à conserver.
