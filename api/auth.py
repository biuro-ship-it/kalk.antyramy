"""
Autoryzacja admina (decyzja #014):
- logowanie kontem Google (Firebase) – konta z ADMIN_EMAILS (.env),
- awaryjnie hasło, tylko przy ADMIN_PASSWORD_LOGIN=1,
- sesja = losowy token w ciasteczku httponly; w bazie tylko jego hash, z datą wygaśnięcia.
  Wylogowanie i zmiana hasła naprawdę unieważniają sesję (audyt W2).
- limit nieudanych prób logowania (tabela login_attempts) – audyt W3.
"""
import hashlib
import secrets
import time

from . import config
from .database import get_conn, LOGIN_ATTEMPTS_DDL, ADMIN_SESSIONS_DDL

SALT = "antyramy_kalk_2026"
COOKIE_NAME = "kalk_admin"
SESSION_TTL_S = 7 * 24 * 3600          # 7 dni
PASSWORD_LOGIN_EMAIL = "(hasło)"       # „konto” sesji z logowania awaryjnego hasłem

# Limit nieudanych logowań w oknie czasu. Trzymamy go w SQLite, bo Passenger
# może uruchomić kilka procesów — licznik w pamięci byłby osobny dla każdego.
LOGIN_WINDOW_S = 15 * 60
LOGIN_MAX_PER_IP = 5      # nieudane próby z jednego adresu w oknie
LOGIN_MAX_GLOBAL = 30     # nieudane próby łącznie (na wypadek wielu adresów albo proxy)


# ── hasło awaryjne ────────────────────────────────────────────────────────────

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
    delete_all_sessions()  # zmiana hasła wylogowuje wszystkich


# ── sesje ─────────────────────────────────────────────────────────────────────

def _token_hash(token: str) -> str:
    return hashlib.sha256(str(token).encode("utf-8", "replace")).hexdigest()


def create_session(email: str) -> str:
    """Nowa sesja dla konta; zwraca token do ciasteczka (w bazie zostaje tylko jego hash)."""
    token = secrets.token_urlsafe(32)
    now = time.time()
    with get_conn() as conn:
        conn.execute(ADMIN_SESSIONS_DDL)
        conn.execute("DELETE FROM admin_sessions WHERE expires < ?", (now,))
        conn.execute(
            "INSERT INTO admin_sessions (token_hash, email, created, expires) VALUES (?, ?, ?, ?)",
            (_token_hash(token), email, now, now + SESSION_TTL_S),
        )
    return token


def session_email(token: str | None) -> str | None:
    """Konto zalogowane tym tokenem albo None (brak, wygasła, konto zdjęte z listy, hasło wyłączone)."""
    if not token or len(token) > 200:
        return None
    with get_conn() as conn:
        conn.execute(ADMIN_SESSIONS_DDL)
        row = conn.execute(
            "SELECT email, expires FROM admin_sessions WHERE token_hash = ?", (_token_hash(token),)
        ).fetchone()
    if not row or row["expires"] < time.time():
        return None
    email = row["email"]
    if email == PASSWORD_LOGIN_EMAIL:
        return email if config.password_login_enabled() else None
    # lista kont w .env zmieniona → sesja przestaje działać od razu
    return email if email in config.admin_emails() else None


def verify_cookie(token: str | None) -> bool:
    return session_email(token) is not None


def delete_session(token: str | None) -> None:
    if not token:
        return
    with get_conn() as conn:
        conn.execute(ADMIN_SESSIONS_DDL)
        conn.execute("DELETE FROM admin_sessions WHERE token_hash = ?", (_token_hash(token),))


def delete_all_sessions() -> None:
    with get_conn() as conn:
        conn.execute(ADMIN_SESSIONS_DDL)
        conn.execute("DELETE FROM admin_sessions")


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
