# Sources de données futures et niveau de réalisme atteignable

Écrit le 9 décembre 2026. Les mentions « à vérifier » signalent des conditions d'usage que je ne peux pas confirmer d'ici : lis la licence en vigueur avant de t'en servir pour une vidéo publiée.

## 1. Trois niveaux de réalisme (ce qui est atteignable, avec quoi)
| Niveau | Aspect | Faisable pour | Coût / contrainte |
|---|---|---|---|
| **1. Volumes + façades procédurales** (aujourd'hui) | boîtes extrudées, fenêtres par étage, verre, sol/eau/routes/arbres | toute la zone, automatiquement | acquis ; limite : toits plats, formes simplifiées |
| **2. Formes crédibles** (visé pour la 1.0) | podium + tour séparés (parties), toits et couronnements des tours repères, matériaux PBR par type, ciel HDRI, végétation variée | quelques centaines de bâtiments automatiquement ; 10 à 30 tours repères à la main | heures à jours de modélisation par tour repère ; données de parties (Overture `building_part`, tags OSM) |
| **3. Photoréalisme fidèle** (formes et textures comme dans la réalité) | géométrie et textures capturées | **quelques bâtiments** précis (photogrammétrie, Gaussian Splatting, modèles fournis par le promoteur) | prises de vue dédiées ou fichiers du promoteur ; **pas faisable pour toute une ville** avec des données ouvertes et 12 Go de VRAM |

Réponse franche : on peut atteindre un rendu **convaincant** de toute la zone (niveau 2) et un rendu **fidèle** de quelques tours choisies (niveau 3). Une ville entière fidèle exige des jeux de données
photogrammétriques commerciaux (type Google Photorealistic 3D Tiles, Esri, Maxar) dont les conditions interdisent en général l'extraction hors ligne ou la redistribution (à vérifier) ; ce n'est pas notre voie.
Pour **Time Place** (récent, probablement absent d'une couche de 2019) : la meilleure source est le **promoteur ou Stake Immo Invest** (rendus, plans, maquette BIM), avec autorisation écrite.

## 2. Géométrie et attributs des bâtiments
| Source | Apporte | Licence | Statut |
|---|---|---|---|
| Overture `building` | emprises, hauteurs, étages | ODbL majoritairement (par source) | **utilisée** |
| Overture `building_part` | parties de bâtiment avec hauteur propre (podium, tour) | idem | **à intégrer** (priorité niveau 2) |
| OSM (Overpass, Geofabrik) | tags `height`, `building:levels`, `roof:shape`, `roof:height`, `building:part`, noms | ODbL (attribution, partage à l'identique) | utilisée (bâtiments, routes, arbres) |
| DEWA / Esri `Rooftops3_WM` | prismes ~2019, 66 % dans la tolérance | conditions non vérifiées | utilisée ; récents absents |
| Wikidata / Wikipedia | hauteurs publiées de tours (P2048) | CC0 / CC BY-SA | monuments liés ; hauteurs à croiser |
| CTBUH Skyscraper Center | hauteurs et formes des grandes tours | consultation, pas open data | contrôle manuel des ~30 tours repères |
| Promoteurs (Emaar, Damac, Time Properties...), Stake Immo Invest | rendus, plans, brochures, parfois BIM | droits d'auteur : **autorisation à demander** | **meilleure source pour Time Place** |
| GBA (GlobalBuildingAtlas) | hauteurs estimées | CC BY-NC | inutilisable pour les tours ; non commercial |
| Google/Microsoft Open Buildings | emprises | selon jeu (à vérifier) | déjà partiellement dans Overture |

## 3. Terrain, eau, végétation, ciel, matériaux
| Source | Apporte | Licence | Remarque |
|---|---|---|---|
| Copernicus DEM GLO-30 | terrain 30 m | licence Copernicus, usage libre avec mention (à vérifier) | à préférer pour un usage promotionnel |
| FABDEM | terrain sans bâtiments | **CC BY-NC-SA** | non commercial : à éviter ici |
| Overture `water`, OSM `natural=water` | mer, canaux, plans d'eau | ODbL | **utilisée** (151 polygones) ; vagues et réflexions à faire dans Blender |
| OSM arbres, `landuse` | positions d'arbres, zones herbeuses | ODbL | arbres utilisés ; palmiers à instancier |
| Poly Haven (HDRI, textures PBR, modèles) | ciel, sable, asphalte, béton | **CC0** | à intégrer au niveau 2 |
| ambientCG | textures PBR | **CC0** | idem |
| Sketchfab (modèles CC) | palmiers, véhicules, mobilier | licence par modèle (CC BY, etc.) | lire chaque licence |
| NASA VIIRS (lumières nocturnes) | densité lumineuse | libre | fenêtres allumées de nuit, plus tard |

## 4. Images et vidéos : ce qu'on peut en tirer, et à quelles conditions
| Source | Utilité réaliste | Limites techniques | Droit |
|---|---|---|---|
| **Mapillary** (déjà utilisé) | photos de rue géolocalisées : texture de rez-de-chaussée, vérification de classe | résolution et angles variables | CC BY-SA : mention + partage à l'identique des œuvres dérivées |
| **KartaView** | idem, couverture à vérifier | idem | CC BY-SA (à vérifier) |
| **Panoramax** | idem | aucune couverture à Dubaï | CC BY-SA / ODbL |
| **Pexels, Pixabay** | **plans d'ambiance** (B-roll), fonds, références visuelles ; pas une source de géométrie | prises de vue isolées, pas de métadonnées de position, rarement exploitables en photogrammétrie | licences gratuites, usage commercial permis, restrictions (revente à l'identique, personnes identifiables, marques) ; moissonnage automatisé et entraînement de modèles : conditions à vérifier |
| **Vidéos de drone FPV** (les tiennes) | ambiance, rythme, références de trajectoire | grand angle, flou de bougé, volet roulant, compression : mauvais pour la photogrammétrie | tes droits ; **vol de drone aux Émirats : enregistrement et autorisation obligatoires (DCAA/GCAA), à vérifier avant tout vol** |
| **Drone photo dédié** (DJI, 70 % de recouvrement) | photogrammétrie ou Gaussian Splatting d'UNE tour ou d'un quartier | météo, autorisations | tes droits |
| **Vidéos 360°** (les tiennes, Insta360/GoPro Max) | captation de rue complète ; images en vues perspectives pour reconstruire une rue | raccord des objectifs, résolution | tes droits ; flouter visages et plaques |
| **Vlogs « sans visage » (YouTube/TikTok)** | références | passants, plaques, voix ; qualité variable | **œuvres de tiers** ; le téléchargement (yt-dlp) est en général contraire aux conditions de YouTube |
| **YouTube filtre « Creative Commons »** | vidéos réutilisables avec attribution (licence CC BY) | la licence n'est valable que si l'auteur détenait les droits (réupload fréquent) ; conditions de la plateforme sur le téléchargement ; qualité hétérogène | à vérifier cas par cas ; garder la preuve de la licence et créditer |
| Wikimedia Commons | photos de monuments et de tours | licence par fichier | mentions requises |
| Internet Archive, Flickr (CC) | archives, photos | licence par fichier | idem |

Règle de prudence : tout ce qui n'est pas **à toi**, **CC0** ou **sous licence lue et compatible** reste une référence pour l'œil, pas un ingrédient du produit publié.

## 5. Quoi faire de ces sources, dans l'ordre
1. Overture `building_part` + tags OSM de toit : formes du niveau 2, automatiques.
2. Poly Haven et ambientCG : ciel, sable, asphalte, béton ; palmiers CC.
3. Tours repères : références (promoteur, CTBUH, Commons) puis modélisation dans Blender ; Time Place d'abord.
4. Photogrammétrie ou Gaussian Splatting d'une tour : seulement avec des prises dédiées (drone photo ou 360°), via COLMAP/GLOMAP, ou MASt3R/VGGT à tester ; rendu dans Blender par maillage, ou avec un visualiseur de splats puis incrustation.
5. Pexels/Pixabay/FPV/vlogs : habillage de la vidéo finale (transitions, ambiances), pas la 3D.
