# Plan de développement dxb-atlas (de la 0.7.0 à la 1.0)

Réécrit le 8 décembre 2026 autour de l'objectif réel : **des plans de drone qui descendent de la cime des tours de Dubaï jusqu'au sol**, avec bâtiments,
végétation, routes, eau, puis circulation et foule. Les durées sont des ordres de grandeur (une « session » = une livraison versionnée + tes commandes).

## 1. Ce que doit permettre le produit final
Une scène 3D par zone (2 à 4 km), assemblée automatiquement à partir de données ouvertes, que Blender anime : trajectoire du haut d'une tour jusqu'à la rue, en passant
par les façades. Chaque donnée garde sa source et sa qualité mesurée ; une donnée dont la qualité n'est pas mesurée n'est pas présentée comme fiable.

## 2. Distance à parcourir : 4 niveaux de détail, selon l'altitude de la caméra
| Niveau | Vu à | Contenu | État |
|---|---|---|---|
| Ville | > 300 m | volumes LoD1 colorés, sol, eau, routes à plat | **livré en 0.7.0** (à valider visuellement) |
| Quartier | 50 à 300 m | + arbres, façades procédurales (fenêtres, verre), ciel/soleil | façades : 0.7.1 ; arbres : livrés (low-poly) |
| Tours repères | 0 à 100 m des façades | couronnements, hélipads, formes réelles (~30 tours) | à faire, tour par tour |
| Rue | < 50 m | mobilier urbain, circulation, piétons | prototype 0.7.2 |

## 3. Examen des deux textes de stack que tu m'as donnés
| Point | Verdict | Pourquoi |
|---|---|---|
| Entonnoir en 4 niveaux (socle géospatial, tri, hero assets, textures procédurales) | **solide** | c'est exactement la logique de ce plan ; Image-to-3D sur toute une ville n'est pas réaliste |
| Overture, OSM, DEWA, DuckDB, Blender | **déjà en place** | mesurés : DEWA 66 % dans la tolérance (max(5 m ; 15 %)), récents absents |
| « Global Building Atlas comble les vides » | **contredit par nos mesures** | ici GBA sous-estime les tours de ~99 m (> 100 m) ; de plus CC BY-NC (non commercial) |
| Sat3DGen, UT-GLOBUS | **non vérifié** | je ne peux pas confirmer leur existence ni leur licence ; je ne m'appuie pas dessus |
| VGGT, MASt3R, Fast3R | **réels, à tester** | modèles de géométrie « feed-forward » ; l'affirmation « fonctionne sur le verre » est exagérée ; à essayer sur une séquence, sans promesse |
| Vidéos YouTube (yt-dlp), annonces Bayut/Property Finder/Stake, modèles 3D Warehouse | **risque juridique** | œuvres et conditions d'usage de tiers : ne pas en faire la base d'un produit publié ; préférer tes propres prises de vue, Mapillary (CC BY-SA), modèles dont la licence est lue |
| « RTX 3090/4090 24 Go recommandés » | **à adapter** | tu as 12 Go : Blender (EEVEE/Cycles) et SDXL passent ; Flux et Hunyuan3D complets demandent quantification ou version réduite ; à tester |
| Dé-réflexion des façades vitrées | **utile seulement si on projette des photos** | notre voie (façades procédurales) évite le problème : le verre est un matériau, pas une photo |
| Échangeurs, métro aérien, palmiers, lumières nocturnes | **bonnes idées, plus tard** | routes à plat aujourd'hui ; ponts via `bridge`/`layer` ; palmiers via arbres OSM ; VIIRS pour les fenêtres allumées de nuit |

## 4. Phases et points de contrôle (chaque point de contrôle est un PLAN DE DRONE, pas une métrique abstraite)
**S0 : plan test (0.7.0, RÉALISÉ le 8 décembre : descente de Marina 101, 20 s, rendu en ~4 min ; défauts : couleurs délavées, pas de mer, bord du sol visible, corrigés ou diagnostiqués en 0.7.1).** Descente en spirale du sommet de Marina 101 au sol : 20 s, 1080p, 30 i/s, avec sol, eau, routes, arbres, volumes colorés.
*Critères* : pas de trous, pas de scintillement, scène chargée en < 1 min, rendu EEVEE < 30 min sur ta machine. *Si échec* : on corrige la scène avant d'ajouter du détail.

**S1 : façades et ciel (0.7.2, livré, à valider visuellement par toi).** Matériau procédural par bâtiment : grille de fenêtres pilotée par la hauteur (étages de ~3,5 m), verre réfléchissant pour les tours, crépi pour les villas ;
style choisi par la classe quand elle est connue, par la hauteur sinon. *Critère* : sur la même descente, fenêtres lisibles à 30 m, sans répétition visible à 100 m.

**S2 : rue, circulation, foule (0.7.2).** Prototype : voitures et piétons simulés avec SUMO à partir des routes OSM, importés dans Blender en instances ; 200 piétons et 50 véhicules sur 1 km².
*Critère* : passage au ras du sol de 10 s sans interpénétration visible, scène < 12 Go de VRAM. *Si échec* : foule en cartes animées (billboards), voitures en défilé simple.

**S3 : tour d'un bien Stake Immo Invest (0.8).** Première cible choisie : « Time Place » (Dubai Marina) ; couronnement et abords soignés à la main (tour repère). *Critère* : une vidéo de 30 s validée par toi.

**Parallèle : qualité des données.** (a) Étiquettes humaines et arbitrage (0.7.3) : la classe pilote le style de façade, donc `inconnu` 60 % se traduit par « façade générique par hauteur » ;
(b) fraîcheur : les tours récentes viennent d'OSM/Overture (Ciel Tower, Six Senses… chantier) ; (c) licences à valider avant toute publication.

**Passage à l'échelle (0.9).** Des zones à la demande (on change le rectangle, pas le code) plutôt que « toute la ville d'un coup » : un plan de drone autour de quelques tours n'exige pas 300 000 bâtiments.
*Critère* : 2e zone de bout en bout < 15 min de calcul.

## 5. Modèles locaux (LM Studio, Ollama)
Utiles pour : étiqueter des bâtiments (3e voix du consensus), décrire des façades à partir de photos pour choisir un style, écrire des scripts. Pas utiles pour la géométrie.
Candidats en 12 Go (Q4) : Qwen2.5-VL 7B, Gemma 3 12B, Llama 3.2 Vision 11B, MiniCPM-V 8B ; à mesurer, pas à croire. Une étiquette de modèle (Claude, ChatGPT, local) reste **faible**.

## 6. Risques et décisions à ta charge
1. **Licences** avant toute publication : OSM / Overture (ODbL), Mapillary (CC BY-SA), **GBA (CC BY-NC)**, DEWA (non vérifié), modèles et vidéos de tiers. Des vidéos promotionnelles sont plus proches du commercial que de la recherche.
2. **Millésime DEWA (~2019)** : les bâtiments récents n'ont que leur emprise et la hauteur d'OSM.
3. **Référence humaine** : à 55 % d'accord entre Claude et ChatGPT, aucune classe n'est une vérité terrain tant que tu n'as pas arbitré.
4. **Données amont qui bougent** : `known_heights_digest`, `export_digest`, `hidden_digest` tracent les changements entre runs.

## 7. Tableau de bord
| Indicateur | Aujourd'hui | Cible |
|---|---|---|
| Plan de drone S0 rendu | non | oui |
| Couches de scène | bâtiments, sol, routes, arbres ; eau si le téléchargement Overture a réussi | + ponts, palmiers |
| Façades procédurales | non | 0.7.1 |
| Circulation + foule | non | prototype 0.7.2 |
| `inconnu` | 60 % | <= 30 % (0.7.3+) |
| Étiquettes humaines arbitrées | 60 (auteur à confirmer) | >= 150 |
| Licences validées | non | oui |

## 8. Prochaines livraisons prévues
0.7.0 scène complète + script Blender (cette livraison) -> 0.7.1 façades procédurales -> 0.7.2 circulation/foule (SUMO) -> 0.7.3 arbitrage des étiquettes -> 0.8.0 tour Stake Immo Invest -> 0.9.0 2e zone -> 1.0.0.
