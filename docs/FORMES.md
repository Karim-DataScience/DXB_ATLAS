# Formes des tours

    étage(z) = centre + échelle(z) x rotation(z) x (emprise - centre)
    échelle(z) = [1 + (fuselage - 1) z/H] x retraits(z)        rotation(z) = torsion x z/H

Toute tour de 60 m et plus reçoit un relief selon son style de façade (dalles de balcon, ailettes, édicule). `labels\formes.csv` affine tour par tour :

| Colonne | Valeurs | Exemple |
|---|---|---|
| fuselage | 0,3 à 1,6 (largeur en haut / en bas) | 0,85 |
| torsion_deg | rotation totale | 90 |
| retraits | hauteur relative:échelle, séparés par / | 0.7:0.85/0.88:0.65 |
| couronne | plat, edicule, biseau, pointe, dome, fleche, anneau | pointe |
| dalle_m, dalle_etages | saillie, une dalle tous les n étages | 0,9 ; 1 |
| ailettes_m | saillie des lames verticales | 0,6 |

L'emprise reste celle des données : la formule ne crée pas de plan courbe ou en trèfle qui n'y serait pas, et ne fait ni pont ni percement.
Pour cela il faut un modèle 3D (`models.json`).
