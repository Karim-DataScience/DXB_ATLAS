# Plan de développement dxb-atlas (de la 0.6.9 à la 1.0)

Écrit le 7 décembre 2026. Les durées sont des ordres de grandeur (une « session » = une livraison versionnée + tes commandes), pas des engagements.

## 1. Où l'on va
Un atlas 3D ouvert de Dubaï, reproductible zone par zone : empreinte, hauteur, classe, photos de rue liées, export 3D (GLB / OBJ, plus tard tuiles), chaque valeur avec sa **source** et sa **qualité mesurée**. Premier usage : scènes 3D autour des biens de Stake Immo Invest (vidéos immobilières). Règle de conduite inchangée : aucune valeur n'est écrite si sa qualité n'est pas mesurée contre une référence de confiance (classes : borne basse de l'IC 95 % >= 0,70 ; hauteurs : part dans max(5 m ; 15 %)).

## 2. Où l'on en est (pilote Dubai Marina, 2 658 bâtiments)
| Axe | État mesuré | Limite |
|---|---|---|
| Empreintes + OSM | 2 658 bâtiments, 4 686 routes, 0 géométrie invalide | une seule zone |
| Hauteurs | 444 connues, 1 780 DEWA, 272 GBA, 162 sans (6 % par défaut) ; DEWA : 66 % dans la tolérance, erreur médiane 8 m | DEWA ~2019 : récents absents (22 tours >= 100 m) ; GBA inutilisable >50 m |
| Classes | 40 % attribuées, **60 % `inconnu`** | vision 0,37 sur échantillon difficile ; ML 0,17 à l'audit |
| Étiquettes de référence | 60 anciennes (auteur à confirmer) ; 2 annotateurs IA à 55 % d'accord | **aucune vérité terrain humaine vérifiée au-delà des 60** |
| 3D | export LoD1 validé visuellement dans Blender, 2 587 bâtiments, 1,6 s | sol plat, pas de toits inclinés, pas de textures |
| Qualité logicielle | 93 tests, runs reproductibles (empreinte des hauteurs connues) | |

## 3. Phases et points de contrôle
**P0. Intégrité (v0.6.9, livrée avec ce plan).** Séparer étiquettes humaines et étiquettes IA (`labels/ai_labels.csv`, `labels_tool.py`). *Contrôle C0* : `labels_tool.py status` : 60 humaines ; 81 + 100 lignes chez deux annotateurs IA ; `run` : `human_labels_applied` = 60. *Si échec* : on ne passe pas à P1.

**P1. Référence de confiance et définitions (1 à 2 sessions, ~45 min de ton temps).** (a) Une page de définitions des classes avec règles de décision (ex. « tour » : >= 100 m ou >= 30 étages ; « annexe » : dépendance sans façade d'habitation ; « chantier » : grue/échafaudage visibles ou tag OSM ; « autre » : pas un bâtiment lisible). (b) Taxonomie grossière pour la première version publiable (villa, immeuble, tour, commercial/public, chantier, autre) : l'accord entre annotateurs y est plus élevé qu'à 9 classes. (c) **Arbitrage humain des seuls désaccords** : une page affiche les photos et les 2 ou 3 classes en concurrence, un clic par bâtiment (~50 cartes, ~15 min). *Contrôle C1* : >= 150 bâtiments avec étiquette humaine ou arbitrée, accord humain / consensus IA >= 80 % en taxonomie grossière. *Si échec* : on réécrit les définitions, pas le modèle.

**P2. Classer les inconnus (3 à 4 sessions).** Empiler des signaux, chacun mesuré seul puis ensemble : règles hauteur + surface + tags OSM (`dewa_in_classes`) ; CLIP (déjà là) ; **modèle de vision local** via LM Studio ou Ollama (voir §4) ; portes **par classe** (une classe n'est appliquée que si la borne basse de sa précision >= 0,70 sur la référence, mesurée en tirage aléatoire `--strategy random --pred CLASSE`). *Contrôle C2* : `inconnu` de 60 % à <= 30 % sur le pilote, avec précision par classe publiée. Première victoire attendue : `villa_maison` (8/8 à l'audit, borne 0,68 : il manque un audit ciblé de 30). *Décision* : un modèle local n'est adopté que s'il bat CLIP sur la même référence (McNemar apparié).

**P3. Qualité 3D et fraîcheur (2 à 3 sessions, en parallèle de P2).** Export hybride : prismes DEWA là où ils existent (podium + tour séparés), emprises Overture extrudées à la hauteur OSM pour le récent ; politique `chantier` (hauteur prévue ou construite) ; terrain FABDEM ; drapeau de qualité par bâtiment. *Contrôle C3* : test automatique sur ~30 repères nommés (hauteur publiée connue) : erreur < 10 % pour >= 80 % d'entre eux, et revue visuelle d'une scène de 20 s dans Blender. *Si échec* : on garde l'extrusion actuelle.

**P4. Passage à l'échelle (3 à 5 sessions).** Une 2e zone (Downtown ou JLT) sans changer le code, seulement la config ; découpage par quartier ; export par tuiles. *Contrôle C4* : 2e zone de bout en bout < 15 min de calcul, mêmes métriques, étalonnage DEWA refait zone par zone avec sa propre porte. *Si échec* : on corrige l'architecture avant d'ajouter des zones.

**P5. Livrables (1 à 2 sessions).** Scène Blender modèle (caméras, matériaux) pour tes vidéos ; jeu de données publié (GeoParquet + GLB) avec licences et provenance. *Contrôle C5* : une vidéo de démonstration de 30 s autour d'un bien, et un dossier `DATA_LICENSES.md` validé.

## 4. LM Studio et Ollama (modèles locaux)
- **Rôle** : (1) annotateur supplémentaire pour le consensus (3e voix, gratuite, relançable) ; (2) classifieur candidat dans P2. Pas de promesse de performance : on mesure sur la même référence que CLIP.
- **Interface** : les deux exposent une API locale compatible OpenAI (LM Studio `http://localhost:1234/v1`, Ollama `http://localhost:11434`). Un script `vlm_label.py` enverra 1 à 3 photos par bâtiment avec les définitions de P1 et une sortie JSON imposée (classe parmi la liste + « je_ne_sais_pas » + confiance).
- **Candidats à essayer** (RTX 5070 Ti 12 Go, quantifiés Q4 ~5 à 9 Go) : Qwen2.5-VL 7B, Gemma 3 12B, Llama 3.2 Vision 11B, MiniCPM-V 8B. À télécharger et tester ; je ne connais pas leur score sur ces photos.
- **Règle** : une étiquette produite par un modèle (Claude, ChatGPT, local) est une étiquette **faible**. Elle sert à apprendre et à prioriser l'arbitrage, jamais à franchir une porte à elle seule.

## 5. Risques et décisions à ta charge
1. **Licences avant toute publication** : OSM / Overture (ODbL, attribution et partage à l'identique), Mapillary (CC BY-SA), **GBA (CC BY-NC : non commercial)**, DEWA (conditions non vérifiées). Des vidéos promotionnelles sont plus proches d'un usage commercial que de la recherche. *Décision* : retirer GBA (272 hauteurs) ou obtenir une licence ; clarifier DEWA.
2. **Millésime DEWA (~2019)** : les bâtiments récents viennent d'OSM/Overture ; le résultat est correct pour le passé, pas pour l'actuel.
3. **Référence** : tant que P1 n'est pas faite, toute exactitude mesurée est un accord avec un annotateur, pas une exactitude.
4. **Données amont qui bougent** : l'empreinte `known_heights_digest` signale un changement entre runs ; à surveiller.

## 6. Tableau de bord des objectifs
| Indicateur | Aujourd'hui | Cible 1.0 (pilote) |
|---|---|---|
| Classes `inconnu` | 60 % | <= 30 % |
| Précision par classe appliquée (borne basse) | aucune appliquée | >= 0,70 pour chaque classe appliquée |
| Étiquettes de référence | 60 (auteur à confirmer) | >= 150, arbitrées |
| Hauteurs dans la tolérance (connues) | 66 % (DEWA) | >= 66 % + repères nommés < 10 % d'erreur |
| Hauteur par défaut | 6 % | <= 6 %, signalée |
| 2e zone sans modif de code | non | oui, < 15 min |
| Licences validées | non | oui |

## 7. Prochaines livraisons prévues
0.6.9 intégrité des étiquettes + ce plan -> 0.7.0 page d'arbitrage + définitions + audit ciblé villa -> 0.7.1 `vlm_label.py` (LM Studio / Ollama) -> 0.7.2 portes par classe -> 0.8.0 export hybride -> 0.9.0 2e zone -> 1.0.0 livrables.
