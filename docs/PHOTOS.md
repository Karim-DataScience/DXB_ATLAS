# Façades à partir de photos Mapillary

```powershell
.\.venv\Scripts\python.exe src\photo_textures.py fetch --area downtown_bay --max 10
start .\exports\photo_tool\index.html
.\.venv\Scripts\python.exe src\photo_textures.py build "$env:USERPROFILE\Downloads\clicks.json"
```
Puis étape 14 et `render.ps1`. `--name "Il Primo"` vise une tour ; `--views 10` propose plus de photos.

Pour chaque tour : choisir la photo la plus nette, cliquer haut-gauche, haut-droit, bas-droit, bas-gauche d'un pan sans obstacle,
compter les étages couverts et estimer la largeur (une fenêtre courante fait 1,5 à 3 m). Passer une tour sans vue correcte.

Limites : le même pan est répété sur toutes les faces ; pas de relief (balcons à plat) ; les reflets de la photo sont figés ;
un étage est compté 3,5 m. Licence : CC BY-SA 4.0, auteurs dans `labels/photo_facades/ATTRIBUTION.csv`, à citer dans toute publication.
