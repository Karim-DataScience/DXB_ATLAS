# Contribuer
- Branches : `main` protégée ; travail sur `feat/...`, `fix/...`, `data/...` ; PR obligatoire, CI verte.
- Commits : style conventionnel (`feat:`, `fix:`, `docs:`, `chore:`).
- Jamais de token, de `.env`, de données brutes ou de `.duckdb` dans Git (DVC pour les données).
- Toute règle de classification ou liaison modifiée = un test dans `tests/test_logic.py`.
- Un nouveau service externe = une étape isolée qui dégrade sans arrêter le pipeline + une ligne dans `docs/RUNBOOK.md`.
