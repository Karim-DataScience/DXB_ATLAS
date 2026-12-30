# Textures de façade avec ComfyUI

1. Lancer ComfyUI (interface ouverte sur http://127.0.0.1:8188 ; l'application de bureau utilise souvent le port 8000 : `--url http://127.0.0.1:8000`).
2. Il faut un modèle d'image. Sinon, télécharger (6,9 Go, licence CreativeML Open RAIL++-M) dans `ComfyUI\models\checkpoints` :
   https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors puis relancer ComfyUI.
3. `python src\comfy_textures.py gen --max 3` (prend Z-Image Turbo s'il est installé, sinon SDXL ; `--model` pour en imposer un ; `--redo` remplace les textures existantes).
4. Ouvrir `labels\photo_facades\`, puis étape 14 et `render.ps1`.

`--redo` retire un autre tirage. `--name "Il Primo"` vise une tour. Flux, SD3 ou autre graphe : exporter le workflow au format API
(menu Export (API)), écrire `%PROMPT%` dans le texte positif, puis `--workflow fichier.json`.
La licence des images générées est celle du modèle choisi : la vérifier avant publication.
