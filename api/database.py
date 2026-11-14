"""
Warstwa bazy danych — SQLite przez wbudowany sqlite3.
Brak zewnętrznych ORM, zero dodatkowych zależności.
"""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "cennik.db"

# Tworzona w init_db() i — na wypadek bazy przywróconej z kopii przy działającej
# aplikacji — także przez funkcje logowania (api/auth.py), żeby logowanie nie dało 500.
LOGIN_ATTEMPTS_DDL = """
    CREATE TABLE IF NOT EXISTS login_attempts (
        id  INTEGER PRIMARY KEY AUTOINCREMENT,
        ip  TEXT NOT NULL,
        ts  REAL NOT NULL
    )
"""

# Sesje admina (api/auth.py): w bazie tylko hash tokenu z ciasteczka.
ADMIN_SESSIONS_DDL = """
    CREATE TABLE IF NOT EXISTS admin_sessions (
        token_hash TEXT PRIMARY KEY,
        email      TEXT NOT NULL,
        created    REAL NOT NULL,
        expires    REAL NOT NULL
    )
"""


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db() -> None:
    """Tworzy schemat bazy przy pierwszym uruchomieniu."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS settings (
            key   TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS profiles (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            code        TEXT NOT NULL UNIQUE,
            name        TEXT NOT NULL,
            category    TEXT NOT NULL CHECK(category IN ('drewno','plastik','alu','antyrama')),
            width_mm    REAL NOT NULL DEFAULT 0,
            price_mb    REAL NOT NULL DEFAULT 0,
            margin_hurt REAL NOT NULL DEFAULT 40,
            img_url     TEXT DEFAULT '',
            description TEXT DEFAULT '',
            active      INTEGER NOT NULL DEFAULT 1,
            sort_order  INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS format_margins (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            mode       TEXT NOT NULL DEFAULT 'wholesale',
            profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
            format     TEXT NOT NULL,
            margin     REAL,
            labor      REAL,
            UNIQUE(mode, profile_id, format)
        );

        CREATE TABLE IF NOT EXISTS price_history (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            changed_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            changed_by TEXT NOT NULL DEFAULT 'admin',
            note       TEXT DEFAULT '',
            snapshot   TEXT NOT NULL
        );

        INSERT OR IGNORE INTO settings VALUES ('vat', '23');
        INSERT OR IGNORE INTO settings VALUES ('glass_price_m2', '28.00');
        INSERT OR IGNORE INTO settings VALUES ('plexsa_price_m2', '55.00');
        INSERT OR IGNORE INTO settings VALUES ('glass_ar_price_m2', '95.00');
        INSERT OR IGNORE INTO settings VALUES ('plexsa_ar_price_m2', '150.00');
        INSERT OR IGNORE INTO settings VALUES ('back_price_m2', '12.00');
        INSERT OR IGNORE INTO settings VALUES ('pp_price_m2', '18.00');
        INSERT OR IGNORE INTO settings VALUES ('hook_price', '0.40');
        INSERT OR IGNORE INTO settings VALUES ('clip_price', '0.60');
        INSERT OR IGNORE INTO settings VALUES ('alu_kit_price', '3.50');
        INSERT OR IGNORE INTO settings VALUES ('labor_small', '2.50');
        INSERT OR IGNORE INTO settings VALUES ('labor_medium', '4.00');
        INSERT OR IGNORE INTO settings VALUES ('labor_large', '6.50');
        INSERT OR IGNORE INTO settings VALUES ('margin_glass', '30');
        INSERT OR IGNORE INTO settings VALUES ('margin_plexsa', '45');
        INSERT OR IGNORE INTO settings VALUES ('margin_glass_ar', '30');
        INSERT OR IGNORE INTO settings VALUES ('margin_plexsa_ar', '45');
        INSERT OR IGNORE INTO settings VALUES ('margin_back', '20');
        INSERT OR IGNORE INTO settings VALUES ('margin_pp', '30');
        INSERT OR IGNORE INTO settings VALUES ('margin_alu_kit', '20');
        INSERT OR IGNORE INTO settings VALUES ('margin_clips', '20');
        -- marże antyram: jedna na wypełnienie (formuła antyram w calc.py)
        INSERT OR IGNORE INTO settings VALUES ('margin_ant_szklo', '50');
        INSERT OR IGNORE INTO settings VALUES ('margin_ant_szklo_ar', '50');
        INSERT OR IGNORE INTO settings VALUES ('margin_ant_pleksa', '50');
        INSERT OR IGNORE INTO settings VALUES ('margin_ant_pleksa_ar', '50');
        INSERT OR IGNORE INTO settings VALUES ('admin_password_hash', '');

        -- Wirtualne profile antyramy: dają realne, niezerowe id wymagane przez
        -- klucz obcy format_margins.profile_id. Osobny wiersz dla szkła i pleksy
        -- pozwala trzymać niezależne marże per format dla każdego wypełnienia.
        -- active=0 — nie pojawiają się w liście profili (WHERE active=1)
        -- ani w dropdownie wyboru listwy.
        INSERT OR IGNORE INTO profiles (code, name, category, active)
            VALUES ('ANTYRAMA_GLASS', 'Antyrama (szkło)', 'antyrama', 0);
        INSERT OR IGNORE INTO profiles (code, name, category, active)
            VALUES ('ANTYRAMA_PLEXA', 'Antyrama (pleksa)', 'antyrama', 0);
        INSERT OR IGNORE INTO profiles (code, name, category, active)
            VALUES ('ANTYRAMA_GLASS_AR', 'Antyrama (szkło antyrefleks)', 'antyrama', 0);
        INSERT OR IGNORE INTO profiles (code, name, category, active)
            VALUES ('ANTYRAMA_PLEXA_AR', 'Antyrama (plexi antyrefleks)', 'antyrama', 0);
        """)
        # Migracje: dodaj kolumny jeśli nie istnieją
        for migration in [
            "ALTER TABLE profiles ADD COLUMN shop_url TEXT DEFAULT ''",
        ]:
            try:
                conn.execute(migration)
            except Exception:
                pass

        # Nieudane próby logowania (limit prób – api/auth.py)
        conn.execute(LOGIN_ATTEMPTS_DDL)
        conn.execute(ADMIN_SESSIONS_DDL)

        # Tabela powiązań profil ↔ produkty WooCommerce (wiele ID per profil)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS wc_links (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                profile_id     INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                wc_product_id  INTEGER NOT NULL,
                UNIQUE(profile_id, wc_product_id)
            )
        """)
