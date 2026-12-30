# Textures de façade avec ComfyUI

1. Lancer ComfyUI (interface ouverte sur http://127.0.0.1:8188 ; l'application de bureau utilise souvent le port 8000 : `--url http://127.0.0.1:8000`).
2. `python src\comfy_textures.py models` puis choisir un modèle photoréaliste (SDXL de préférence).
3. `python src\comfy_textures.py gen --model NOM --max 3`
4. Ouvrir `labels\photo_facades\`, puis étape 14 et `render.ps1`.

`--redo` retire un autre tirage. `--name "Il Primo"` vise une tour. Flux, SD3 ou autre graphe : exporter le workflow au format API
(menu Export (API)), écrire `%PROMPT%` dans le texte positif, puis `--workflow fichier.json`.
La licence des images générées est celle du modèle choisi : la vérifier avant publication.
