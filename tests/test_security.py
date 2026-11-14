"""
Testy poprawek bezpieczeństwa z audytu 2026-11-14 (punkt 1.0 planu naprawy):
limit prób logowania, brak sekretów w HTML panelu i w backupie ZIP.
"""
import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from api import auth
from api.auth import set_password
from api.database import get_conn
from api.index import app

PASSWORD = "tajne123"
WC_SECRET = "cs_TESTOWY_SEKRET_123"
WC_KEY = "ck_TESTOWY_KLUCZ_456"


@pytest.fixture(autouse=True)
def _czysty_licznik_logowan():
    with get_conn() as conn:
        conn.execute("DELETE FROM login_attempts")
    yield
    with get_conn() as conn:
        conn.execute("DELETE FROM login_attempts")


def _admin() -> TestClient:
    c = TestClient(app)
    set_password(PASSWORD)
    c.post("/admin/login", data={"password": PASSWORD})
    return c


def _ustaw_klucze_wc():
    with get_conn() as conn:
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('wc_secret', ?)", (WC_SECRET,))
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('wc_key', ?)", (WC_KEY,))


# ── limit prób logowania ──────────────────────────────────────────────────────

def test_login_blokada_po_5_nieudanych_probach_nawet_dla_dobrego_hasla():
    set_password(PASSWORD)
    c = TestClient(app)
    for _ in range(auth.LOGIN_MAX_PER_IP):
        r = c.post("/admin/login", data={"password": "zle"}, follow_redirects=False)
        assert r.status_code == 200
    r = c.post("/admin/login", data={"password": PASSWORD}, follow_redirects=False)
    assert r.status_code == 429
    assert "kalk_admin" not in r.headers.get("set-cookie", "")


def test_login_300_prob_nie_przechodzi():
    set_password(PASSWORD)
    c = TestClient(app)
    zablokowane = 0
    for _ in range(300):
        r = c.post("/admin/login", data={"password": "zle"}, follow_redirects=False)
        zablokowane += r.status_code == 429
    assert zablokowane >= 300 - auth.LOGIN_MAX_PER_IP


def test_udane_logowanie_czysci_licznik():
    set_password(PASSWORD)
    c = TestClient(app)
    for _ in range(auth.LOGIN_MAX_PER_IP - 1):
        c.post("/admin/login", data={"password": "zle"})
    ok = c.post("/admin/login", data={"password": PASSWORD}, follow_redirects=False)
    assert ok.status_code == 303
    # po udanym logowaniu licznik od zera — kolejna pomyłka nie blokuje
    r = c.post("/admin/login", data={"password": "zle"}, follow_redirects=False)
    assert r.status_code == 200


def test_globalny_limit_logowan():
    since_now = __import__("time").time()
    with get_conn() as conn:
        for i in range(auth.LOGIN_MAX_GLOBAL):
            conn.execute("INSERT INTO login_attempts (ip, ts) VALUES (?, ?)", (f"10.0.0.{i}", since_now))
    assert auth.login_blocked("192.168.1.1") is True


def test_stare_proby_wygasaja():
    stare = __import__("time").time() - auth.LOGIN_WINDOW_S - 1
    with get_conn() as conn:
        for _ in range(auth.LOGIN_MAX_PER_IP):
            conn.execute("INSERT INTO login_attempts (ip, ts) VALUES ('1.2.3.4', ?)", (stare,))
    assert auth.login_blocked("1.2.3.4") is False


def test_ciasteczko_spoza_ascii_nie_daje_500():
    # klient httpx nie wyśle takiego nagłówka, więc sprawdzamy funkcję wprost
    # (wcześniej compare_digest rzucał TypeError → 500 na każdej stronie)
    set_password(PASSWORD)
    assert auth.verify_cookie("été") is False
    assert auth.verify_cookie("ąę" * 40) is False


# ── sekrety poza HTML i backupem ──────────────────────────────────────────────

def test_panel_nie_pokazuje_sekretu_wc():
    _ustaw_klucze_wc()
    c = _admin()
    res = c.get("/admin")
    assert res.status_code == 200
    assert WC_SECRET not in res.text
    assert "zapisany" in res.text            # placeholder: sekret jest ustawiony
    assert 'data-key="wc_secret"' in res.text
    with get_conn() as conn:
        h = conn.execute("SELECT value FROM settings WHERE key='admin_password_hash'").fetchone()[0]
    assert h not in res.text


def test_zapis_ustawien_z_pustym_sekretem_nie_kasuje_go():
    _ustaw_klucze_wc()
    c = _admin()
    res = c.post("/api/settings", json={"wc_secret": "", "vat": "23"})
    assert res.status_code == 200
    with get_conn() as conn:
        v = conn.execute("SELECT value FROM settings WHERE key='wc_secret'").fetchone()[0]
    assert v == WC_SECRET


def test_backup_bez_sekretow():
    _ustaw_klucze_wc()
    c = _admin()
    with get_conn() as conn:
        h = conn.execute("SELECT value FROM settings WHERE key='admin_password_hash'").fetchone()[0]
    res = c.post("/admin/archive", data={"note": "test"})
    assert res.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(res.content))
    caly = "".join(zf.read(n).decode("utf-8", "ignore") for n in zf.namelist() if not n.endswith((".png", ".jpg")))
    assert WC_SECRET not in caly
    assert WC_KEY not in caly
    assert h not in caly
    # dump nadal kompletny: tabele i zwykłe ustawienia są
    dump = next(zf.read(n).decode() for n in zf.namelist() if n.endswith("dump.sql"))
    assert "CREATE TABLE" in dump and "glass_price_m2" in dump
    # baza produkcyjna nietknięta — sekrety zostają
    with get_conn() as conn:
        assert conn.execute("SELECT value FROM settings WHERE key='wc_secret'").fetchone()[0] == WC_SECRET


def test_logowanie_dziala_gdy_brak_tabeli_prob():
    # baza przywrócona z kopii przy działającej aplikacji (bez login_attempts) → nie 500
    with get_conn() as conn:
        conn.execute("DROP TABLE login_attempts")
    set_password(PASSWORD)
    c = TestClient(app)
    zle = c.post("/admin/login", data={"password": "zle"}, follow_redirects=False)
    assert zle.status_code == 200
    ok = c.post("/admin/login", data={"password": PASSWORD}, follow_redirects=False)
    assert ok.status_code == 303
