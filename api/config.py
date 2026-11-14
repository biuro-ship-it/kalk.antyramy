"""
Konfiguracja z pliku .env (poza repo) i zmiennych środowiskowych.

Czytamy przy każdym wywołaniu (os.environ), żeby testy mogły ją podmieniać.
Plik .env wczytujemy raz przy imporcie, bez nadpisywania zmiennych już ustawionych.
Wzór: .env.example. Wartości (lista kont, konfiguracja Firebase) NIE trafiają do repo – repo jest publiczne.
"""
import os
from pathlib import Path

from fastapi import Request

BASE_DIR = Path(__file__).parent.parent
ENV_FILE = BASE_DIR / ".env"


def _load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_env_file(ENV_FILE)


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def firebase_project_id() -> str:
    return _env("FIREBASE_PROJECT_ID")


def firebase_web_config() -> dict | None:
    """Konfiguracja Firebase dla przeglądarki (publiczna z natury) albo None, gdy niekompletna."""
    cfg = {
        "apiKey": _env("FIREBASE_API_KEY"),
        "authDomain": _env("FIREBASE_AUTH_DOMAIN"),
        "projectId": firebase_project_id(),
        "appId": _env("FIREBASE_APP_ID"),
    }
    if not (cfg["apiKey"] and cfg["authDomain"] and cfg["projectId"]):
        return None
    if not cfg["appId"]:
        cfg.pop("appId")
    return cfg


def admin_emails() -> set[str]:
    """Konta Google z dostępem do panelu (ADMIN_EMAILS, po przecinku)."""
    return {e.strip().lower() for e in _env("ADMIN_EMAILS").split(",") if e.strip()}


def password_login_enabled() -> bool:
    """Awaryjne logowanie hasłem – tylko przy ADMIN_PASSWORD_LOGIN=1 (decyzja #014)."""
    return _env("ADMIN_PASSWORD_LOGIN") == "1"


def cookie_secure(request: Request) -> bool:
    """COOKIE_SECURE=1/0 wprost; bez ustawienia – Secure, gdy żądanie przyszło po HTTPS (także za proxy)."""
    value = _env("COOKIE_SECURE")
    if value in ("0", "1"):
        return value == "1"
    proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return request.url.scheme == "https" or proto == "https"
