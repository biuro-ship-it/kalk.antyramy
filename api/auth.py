"""
Prosta autoryzacja admina — hash SHA-256 hasła w settings.
Cookie httponly z tokenem sesji.
Limit nieudanych prób logowania (tabela login_attempts) — audyt 2026-11-14, punkt 1.0.
"""
import hashlib
import secrets
import time

from .database import get_conn, LOGIN_ATTEMPTS_DDL

SALT = "antyramy_kalk_2026"
COOKIE_NAME = "kalk_admin"

# Limit nieudanych logowań w oknie czasu. Trzymamy go w SQLite, bo Passenger
# może uruchomić kilka procesów — licznik w pamięci byłby osobny dla każdego.
LOGIN_WINDOW_S = 15 * 60
LOGIN_MAX_PER_IP = 5      # nieudane próby z jednego adresu w oknie
LOGIN_MAX_GLOBAL = 30     # nieudane próby łącznie (na wypadek wielu adresów albo proxy)


def hash_password(password: str) -> str:
    return hashlib.sha256(f"{password}{SALT}".encode()).hexdigest()


def verify_password(password: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = 'admin_password_hash'"
        ).fetchone()
    stored = row["value"] if row else ""
    if not stored:
        return False
    return secrets.compare_digest(stored, hash_password(password))


def set_password(new_password: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE settings SET value = ? WHERE key = 'admin_password_hash'",
            (hash_password(new_password),),
        )


def make_session_token(password: str) -> str:
    return hashlib.sha256(f"{hash_password(password)}_session_{SALT}".encode()).hexdigest()


def verify_cookie(token: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = 'admin_password_hash'"
        ).fetchone()
    stored = row["value"] if row else ""
    if not stored:
        return False
    expected = hashlib.sha256(f"{stored}_session_{SALT}".encode()).hexdigest()
    # porównanie bajtów: ciasteczko ze znakami spoza ASCII nie może dawać 500
    return secrets.compare_digest(str(token).encode("utf-8"), expected.encode("utf-8"))


# ── limit prób logowania ──────────────────────────────────────────────────────

def login_blocked(ip: str) -> bool:
    """True, gdy z tego adresu (albo łącznie) było za dużo nieudanych prób w oknie."""
    since = time.time() - LOGIN_WINDOW_S
    with get_conn() as conn:
        conn.execute(LOGIN_ATTEMPTS_DDL)
        conn.execute("DELETE FROM login_attempts WHERE ts < ?", (since,))
        per_ip = conn.execute(
            "SELECT COUNT(*) FROM login_attempts WHERE ip = ? AND ts >= ?", (ip, since)
        ).fetchone()[0]
        total = conn.execute(
            "SELECT COUNT(*) FROM login_attempts WHERE ts >= ?", (since,)
        ).fetchone()[0]
    return per_ip >= LOGIN_MAX_PER_IP or total >= LOGIN_MAX_GLOBAL


def register_failed_login(ip: str) -> None:
    with get_conn() as conn:
        conn.execute(LOGIN_ATTEMPTS_DDL)
        conn.execute("INSERT INTO login_attempts (ip, ts) VALUES (?, ?)", (ip, time.time()))


def clear_failed_logins(ip: str) -> None:
    with get_conn() as conn:
        conn.execute(LOGIN_ATTEMPTS_DDL)
        conn.execute("DELETE FROM login_attempts WHERE ip = ?", (ip,))
