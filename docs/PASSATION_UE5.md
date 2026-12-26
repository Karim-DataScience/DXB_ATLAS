# Passation — dxb-atlas 0.21.0 (26 décembre 2026)

## Message à coller au début de la prochaine discussion
> Lis docs/PASSATION_UE5.md. Résume en 10 lignes l'état et la priorité, puis étudie le portage sous Unreal Engine 5.8. Réponses en français, directes et chiffrées.

À joindre : le zip du projet (sans data/, exports/, assets lourds), ce fichier, une image récente de `exports\videos\`, et la sortie des derniers tests.

## Où en est le module
- Zone `downtown_bay` (Downtown + Business Bay) validée sous Blender 5.1, Cycles, RTX 5070 Ti Laptop. Zone pilote Marina validée auparavant.
- Une commande : `.\render.ps1 -Shot burj_khalifa` (images de contrôle) ou `-Mode video` (MP4 1080p, 30 i/s, 20 s). Plans décrits dans `shots.json`.
- Couronne de contexte de 2,5 km, façades et toitures variées, soleil aligné sur le HDRI, modèle 3D du Burj Khalifa.
- Version 0.21.0 (relief des toits, variation du sol) : livrée, **pas encore rendue ni validée**.

## Ce qui n'est pas photoréaliste
Sol et végétation simples, façades procédurales sans relief, vues près du sol pauvres, 76 % des bâtiments classés « inconnu », hauteurs partiellement estimées.
Dubai Mall : modèle à l'échelle 27 %, retiré du manifeste. Modèle Address Boulevard non apparié.

## Étude Unreal Engine 5.8 (à approfondir)
- Licence : depuis UE 5.9 (10/12/2026), aucune licence payante pour produire uniquement images et vidéos (https://www.unrealengine.com/news/whats-changing-in-the-unreal-engine-eula-with-5-9). Vérifier quels termes s'appliquent à la 5.8.
- Cesium for Unreal prend en charge la 5.8 depuis sa version 2.31 (https://github.com/CesiumGS/cesium-unreal/releases/tag/v2.31.0). Prise en charge de la 5.9 non confirmée.
- Google Photorealistic 3D Tiles : export de vidéos non permis hors vidéos promotionnelles de l'application, 30 s au plus
  (https://developers.google.com/maps/documentation/tile/policies et .../usage-and-billing). Ne pas compter dessus.
- Mêmes données, donc même géométrie. Gain probable : lumière, nuages, végétation. Coût : reconstruire les matériaux (nœuds Blender non transférables)
  et exporter la trajectoire de caméra (`src/dronepath.py`).
- Essai proposé : importer la scène, reproduire le plan de l'image 560, comparer côte à côte, décider.

## Avant toute publication
Licence des modèles 3D inconnue ; hauteurs GBA sous CC BY-NC (usage non commercial). Voir `DATA_LICENSES.md`.

## Règles de travail
Chaque livraison : zip + version + CHANGELOG + commandes PowerShell et git. Dire ce qui n'est pas testé.
