# KALK_ANTYRAMY

Kalkulator cen hurtowych ramek, antyram i ram aluminiowych (formaty 10x15 … 70x100) z panelem admina i synchronizacją cen do WooCommerce (b2b.antyramy.eu).
Produkcja: https://kalk.antyramy.eu (s61.mydevil.net).

Stack: Python / FastAPI + Jinja2, SQLite (`data/cennik.db`), PWA. Szczegóły: `SPEC.md`, instrukcja dla Claude: `CLAUDE.md`, stan prac: `HANDOVER.md`.

## Uruchomienie lokalne
```bash
pip install -r requirements.txt -r requirements-dev.txt
uvicorn api.index:app --reload
pytest temp
```
Hasło admina na serwerze: `python manage.py set-password NOWE_HASLO` (po SSH, w venv `~/.virtualenvs/kalk`).

## Deploy
Obecnie push na `main` (GitHub `biuro-ship-it/kalk.antyramy`) uruchamia GitHub Actions. Docelowo ręczny `deploy.ps1` (migracja – patrz `HANDOVER.md`).
Baza `data/` i zdjęcia `static/images/` nie są nadpisywane deployem.
