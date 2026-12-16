# Feuille de route réalisme (13-14 décembre 2026)

Objectif : plans de drone d'un réalisme très élevé, ML et inférence en local de préférence, 1080p puis 4K. Décisions de l'utilisateur : portefeuille de ~800 biens, quartiers les plus fournis
Business Bay, Dubai Marina, Downtown, Dubai Sports City (aucune tour prioritaire fixée) ; pas de demande de rendus/BIM au promoteur de Time Place ; Pexels, Pixabay, YouTube avec autorisation comme sources
d'ambiance ; imagerie Esri et FABDEM acceptées en analyse privée (à vérifier : conditions Esri, FABDEM = CC BY-NC-SA).

## Ce qui sépare la scène actuelle du photoréalisme
1. Rendu EEVEE (peu de lumière indirecte, reflets approximatifs) -> Cycles GPU (`--engine cycles`, ajouté en 0.11.0).
2. Formes : 2 587 boîtes LoD1 -> parties (fait pour 14 bâtiments), toits et couronnes, modèles 3D pour les tours repères.
3. Façades procédurales -> textures tirées des photos Mapillary (171 836 photos rattachées à 1 642 bâtiments) redressées sur l'empreinte connue.
4. Sol : textures 4K + relief + marquages OSM, arbres, voitures, piétons.

## Ordre proposé
A. Cycles + limite de texture + mer lointaine (0.11.0). B. Textures de façade Mapillary sur 20 bâtiments pilotes. C. Lecture ML des étages/fenêtres (SAM 2, Segformer) -> grammaire de façade.
D. Toits : classifieur local entraîné sur les tags `roof:shape` Overture/OSM avec vues du dessus. E. Tours héros : photogrammétrie ou Gaussian Splatting (COLMAP/GLOMAP, VGGT, MASt3R) à partir de captures dédiées.
F. Unreal Engine 5 (Nanite, Lumen, World Partition) en parallèle, quand les assets sont mûrs.

## LOD « façon jeu vidéo » sous Blender
Aujourd'hui la scène fait ~136 000 triangles : la géométrie n'est pas le goulot, le shading l'est. Gains réels : Cycles avec échantillonnage adaptatif + débruitage OptiX, `--texture-limit 2048` (les 4K sont inutiles en 1080p),
brume qui simplifie le lointain. Le LOD géométrique par distance deviendra utile quand les façades/toits détaillés multiplieront les triangles : un maillage par palier de distance au trajet de caméra (proche / moyen / loin) choisi à l'export.

## Règle sur les sources
Ce qui n'est pas à toi, CC0 ou sous licence lue et compatible reste une référence pour l'œil, pas un ingrédient du produit publié (voir SOURCES.md).
