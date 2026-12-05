# Couche 3D DEWA (SLPK `Rooftops3_WM`)

Constats sur `Dubai_3D.slpk` (inspection du 4 décembre 2026) :
- type `3DObject`, I3S 1.6, profil `meshpyramids`, EPSG:3857, étendue ~ 54,98-55,55 E / 24,8-25,2 N, 5 232 nœuds ;
- **un seul attribut : OBJECTID**. La hauteur n'est pas un champ : elle est dans la géométrie (facettes de toit) ;
- les `mbb` par entité du document de features sont identiques pour toutes les entités d'un nœud : inutilisables ;
- géométrie : triangles non indexés ; en-tête (vertexCount, featureCount), puis position / normal / uv0 / color, puis id et `faceRange`.

## Extraction
    python src\run_pipeline.py --steps 13_ingest_dewa        # (après 03 et 12) ou .\run.ps1 run
La hauteur d'un bâtiment = percentile 98 de l'altitude des facettes de toit contenues dans son emprise, étalonnée par régression contre
les hauteurs connues (OSM/Overture). Lis dans `.\run.ps1 status` : `r2_rel` / `r2_abs` (quelle référence de z colle le mieux),
`calibration_slope` / `calibration_intercept` (ce que DEWA doit subir pour coller aux hauteurs connues), `rmse_vs_known`.

## Limites
- Le décalage au sol est mesuré sur Dubai Marina (côtier, plat). Pour la ville entière, il faudra un modèle de terrain (FABDEM).
- Les facettes sont des morceaux de toit : un bâtiment sans facette dans son emprise n'a pas de hauteur DEWA.
- `slpk_fetch_attributes.py` n'a plus d'objet pour cette couche (un seul champ, déjà téléchargé).
