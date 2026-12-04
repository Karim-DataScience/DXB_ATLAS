# Couche 3D DEWA (Building Scene Layer) en SLPK

Source : `DEWA_Solar_Calculator_7_Building_Scene_Layer` (ArcGIS SceneServer). Le script `download_slpk.py` a produit `Dubai_3D.slpk`.

## Limite connue du téléchargement initial
Il ne récupère que l'attribut `f_0` de chaque nœud (`attributes/f_0/0`). Or la hauteur, l'aire de toit, etc. sont dans d'autres
champs (`f_1`, `f_2`...). `slpk_fetch_attributes.py` complète sans toucher à la SLPK : les tampons vont dans `data\raw\slpk_attrs\`.

## Étapes
    python src\inspect_slpk.py                       # écrit reports\slpk_inspect.json (petit) : à envoyer pour décider de l'extraction
    python src\slpk_fetch_attributes.py --list       # champs : nom -> clé
    python src\slpk_fetch_attributes.py --fields Height,Roof_Area   # noms exacts donnés par --list (insensibles à la casse)

## Ce qu'on cherche
Pour chaque entité : une emprise (ou boîte englobante `mbb`), une hauteur, un identifiant. Avec cela, la couche DEWA devient la source de
hauteurs de référence (mesurée, pas modélisée) et sert à valider GlobalBuildingAtlas.
