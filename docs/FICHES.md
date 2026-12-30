# Fiches des tours

```powershell
.\.venv\Scripts\python.exe src\run_pipeline.py --area downtown_bay --steps 14_export_3d
.\run.ps1 fiches --area downtown_bay                 # crée labels\fiches_tours.csv
.\run.ps1 fiches --area downtown_bay --check         # après saisie
.\.venv\Scripts\python.exe src\run_pipeline.py --area downtown_bay --steps 14_export_3d
.\render.ps1 -Shot burj_khalifa
```

Options : `--radius 1000`, `--min-height 60`, `--center "Burj Khalifa"`.

| Colonne à remplir | Valeurs |
|---|---|
| hauteur_verifiee_m | 3 à 850, virgule ou point |
| style | mur_rideau, bandeaux, lames, grille, balcons, pierre, socle |
| couleur_facade, couleur_vitrage | blanc, creme, beige, sable, brun, gris_clair, gris, anthracite, noir, bleu, bleu_fonce, vert, turquoise, bronze, dore, argent, ou #RRGGBB |
| note | libre (source de la hauteur, par exemple) |

![Les 6 styles](fiches_styles.png)

- Un champ vide garde le rendu actuel. Une couleur sans style prend `mur_rideau` pour une tour, `grille` sinon.
- Relancer `fiches` conserve la saisie (copie de l'ancien fichier en `.bak`). Fermer Excel avant.
- Ne pas trier les colonnes séparément : chaque ligne est liée à son `id`.
- `lien_photo` : photo Mapillary reliée au bâtiment, sinon la carte Mapillary à cet endroit. La photo reliée peut montrer autre chose que la tour.
