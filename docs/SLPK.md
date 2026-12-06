# Couche 3D DEWA (SLPK `Rooftops3_WM`)

Constats sur `Dubai_3D.slpk` (inspection du 4 décembre 2026) :
- type `3DObject`, I3S 1.6, profil `meshpyramids`, EPSG:3857, étendue ~ 54,98-55,55 E / 24,8-25,2 N, 5 232 nœuds ;
- **un seul attribut : OBJECTID**. La hauteur n'est pas un champ : elle est dans la géométrie (facettes de toit) ;
- les `mbb` par entité du document de features sont identiques pour toutes les entités d'un nœud : inutilisables ;
- géométrie : triangles non indexés ; en-tête (vertexCount, featureCount), puis position / normal / uv0 / color, puis id et `faceRange`.

## Extraction
    python src\run_pipeline.py --steps 13_ingest_dewa        # (après 03 et 12) ou .\run.ps1 run
La hauteur d'un bâtiment = percentile 98 de l'altitude des facettes de toit contenues dans son emprise, étalonnée par régression ROBUSTE (Huber) contre
les hauteurs connues (OSM/Overture) ; v0.5.2 : voir calib.py. Lis dans `.\run.ps1 status` : `tol_table` (part dans la tolérance par estimateur, hors échantillon), `cv_tol` / `cv_tol_lower`,
`calibration_slope` / `calibration_intercept`, `cv_med_ae`, `cv_gt50`, `identity_tol` (sans étalonnage). Le R2 classique reste dans `r2_table`
(comparaison seulement : il est faussé par les valeurs aberrantes).

## Limites
- Le décalage au sol est mesuré sur Dubai Marina (côtier, plat). Pour la ville entière, il faudra un modèle de terrain (FABDEM).
- Les facettes sont des morceaux de toit : un bâtiment sans facette dans son emprise n'a pas de hauteur DEWA.
- `slpk_fetch_attributes.py` n'a plus d'objet pour cette couche (un seul champ, déjà téléchargé).

## Défauts connus (analyse du 5 décembre, 369 paires)
- Tours > 100 m : 22 sur 182 sous-estimées de plus de 40 m (médiane 3 facettes : le sommet est absent de la couche ou rattaché à un autre nœud).
- Bande 12-50 m : seulement 18 % dans la tolérance (GBA y est meilleure : erreur médiane 6,2 m contre 9,6 m, n = 61).
- Grandes emprises (> 10 000 m2, podium + tours) : la hauteur connue (podium) et le toit le plus haut ne mesurent pas la même chose.
Piste non livrée : GBA si DEWA <= 40 m, sinon DEWA (71 % dans la tolérance contre 67 % DEWA seul, **sur les mêmes 306 paires ayant servi à
choisir le seuil**, donc optimiste).

## Provenance, millésime, conditions d'utilisation (à vérifier)
- Source déclarée dans `config.yaml` : service ArcGIS `DEWA_Solar_Calculator_7_Building_Scene_Layer`. Millésime supposé 2019 (dit par toi, non vérifié :
  `python src\\slpk_mesh_check.py` recopie les métadonnées de la couche). Conséquences à tester : bâtiments postérieurs à 2019 absents
  (`reports\\dewa_gaps.csv`), tours alors en construction sous-estimées (`reports\\dewa_vs_known.csv`, colonne `name`).
- Conditions d'utilisation : non vérifiées (service public, pas forcément open data). Une vidéo immobilière promotionnelle est plus proche d'un usage
  commercial que d'un usage de recherche : à clarifier AVANT de publier (même remarque pour GBA, CC BY-NC).

## Mesuré le 6 décembre (slpk_mesh_check, run v0.6.3)
- La couche est faite de **prismes** : 82,4 % de l'aire en murs, 17,6 % en toits plats, 0 % de pentes. « Facette de toit » (docs antérieures) est inexact :
  une entité = une partie de bâtiment extrudée de `z_min` (base) à `z_max` (toit). Pas de texture.
- Millésime : les 22 bâtiments connus de >= 100 m sans DEWA sont récents (Ciel Tower, Address Jumeirah Resort, Marina Gate 2/3, Vue de Lac, LIV Lux…).
- Piste v0.7 : exporter directement les prismes DEWA là où ils existent (parties de hauteurs différentes : podium + tour) et compléter avec les emprises
  Overture extrudées (OSM/Overture) pour les bâtiments récents absents de la couche.
- Run v0.6.4 : les estimateurs « hauteur de prisme » (toit - base) sont identiques à l'altitude absolue du toit sur les 369 paires : la base des prismes est
  à z = 0 (déduit, non vérifié directement). Ne pas en attendre un gain ; voir `reports\\dewa_height_conflicts.csv` pour les cas où ils divergent.
