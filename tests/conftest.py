"""
Konfiguracja testów — izolacja bazy danych.

Każde uruchomienie testów używa własnej, tymczasowej bazy SQLite.
Ścieżkę podmieniamy PRZED importem api.index, który tworzy schemat
przy imporcie modułu (init_db()).
"""
import os
import tempfile
from pathlib import Path

# Konfiguracja logowania dla testów – ustawiona PRZED importem api.*, więc lokalny .env jej nie nadpisze
# (api/config.py nie nadpisuje istniejących zmiennych).
os.environ["ADMIN_PASSWORD_LOGIN"] = "1"          # istniejące testy logują się hasłem
os.environ["ADMIN_EMAILS"] = "admin@test.pl,drugi@test.pl"
os.environ["FIREBASE_PROJECT_ID"] = "test-proj"
os.environ["FIREBASE_API_KEY"] = "test-key"
os.environ["FIREBASE_AUTH_DOMAIN"] = "test-proj.firebaseapp.com"
os.environ["COOKIE_SECURE"] = "0"                  # TestClient chodzi po http://testserver

import api.database as database

_TEST_DB_DIR = Path(tempfile.mkdtemp(prefix="kalk_test_"))
database.DB_PATH = _TEST_DB_DIR / "test.db"
