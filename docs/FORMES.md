# Fidélité des formes des tours (étude, rien n'est codé)

Mesuré sur les 58 tours nommées des fiches : 10 ont au moins 2 parties OSM ; 28 montrent au moins 2 niveaux de toit dans les données DEWA
(non vérifiés, DEWA sous-estime les tours de 41 m en moyenne).

| Voie | Fidélité attendue | Travail | Réserve |
|---|---|---|---|
| Modèle 3D existant (`models.json`, déjà géré) | la meilleure | trouver le modèle, vérifier la licence | tour par tour |
| Image -> 3D dans ComfyUI (TRELLIS.2, licence MIT) | inconnue, à essayer sur 1 tour | une photo détourée de la tour entière | Hunyuan3D exclu : sa licence ne couvre pas l'UE |
| Profil paramétrique (retraits, fuselage, torsion, couronne) | silhouette reconnaissable | une ligne de fiche par tour | approximation saisie à la main |
| Niveaux DEWA | retraits réels grossiers | code d'export | données bruitées |

Proposition : essayer TRELLIS.2 sur une tour (échelle calée sur l'emprise et la hauteur par `model_fit.py`). Si le maillage est propre,
l'étendre aux 10 tours les plus visibles ; sinon, profils paramétriques.
