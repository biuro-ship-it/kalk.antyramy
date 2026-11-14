"""
Testy punktów 1.2–1.4 planu naprawy (audyt 2026-11-14):
- 1.2 walidacja zapisów admina, /calculate nigdy 500,
- 1.4 antyrama „sama rama” bez wyceny 0,00 zł.
"""
import re
import uuid

import pytest
from fastapi.testclient import TestClient

from api.auth import set_password
from api.calc import calculate_price
from api.database import get_conn
from api.index import app

PASSWORD = "tajne123"


@pytest.fixture(scope="module")
def admin() -> TestClient:
    with get_conn() as conn:
        conn.execute("DELETE FROM login_attempts")
    c = TestClient(app)
    set_password(PASSWORD)
    c.post("/admin/login", data={"password": PASSWORD})
    return c


def _profil(category="drewno", **kw) -> int:
    code = kw.pop("code", "T-" + uuid.uuid4().hex[:8])
    vals = {"width_mm": 30, "price_mb": 10, "margin_hurt": 40, **kw}
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO profiles (code,name,category,width_mm,price_mb,margin_hurt) VALUES (?,?,?,?,?,?)",
            (code, code, category, vals["width_mm"], vals["price_mb"], vals["margin_hurt"]),
        )
        return cur.lastrowid


def _wyjatki(pid):
    with get_conn() as conn:
        return conn.execute("SELECT format, margin, labor FROM format_margins WHERE profile_id=?", (pid,)).fetchall()


def _margin_upd(pid, **kw):
    u = {"mode": "wholesale", "profile_id": pid, "format": "30x40", "margin": 50, "labor": 2}
    u.update(kw)
    return {"updates": [u]}


# ── 1.2 save-margins ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("pole,wartosc", [
    ("margin", ""), ("margin", "abc"), ("margin", "nan"), ("margin", "inf"),
    ("margin", -5), ("margin", 96), ("margin", 150), ("margin", None),
    ("labor", "abc"), ("labor", -1), ("labor", "nan"),
    ("format", "99x99"), ("format", "21x29,7"), ("mode", "detal"),
])
def test_save_margins_odrzuca_zle_wartosci(admin, pole, wartosc):
    pid = _profil()
    res = admin.post("/api/save-margins", json=_margin_upd(pid, **{pole: wartosc}))
    assert res.status_code == 422, res.text
    assert res.json()["ok"] is False and res.json()["error"]
    assert _wyjatki(pid) == []


def test_save_margins_poprawne_i_przecinek_jako_liczba(admin):
    pid = _profil()
    res = admin.post("/api/save-margins", json=_margin_upd(pid, margin="55.5", labor=0))
    assert res.status_code == 200
    assert [tuple(r) for r in _wyjatki(pid)] == [("30x40", 55.5, 0.0)]


def test_save_margins_nieistniejacy_profil_404(admin):
    res = admin.post("/api/save-margins", json=_margin_upd(999_999))
    assert res.status_code == 404


def test_save_margins_zly_json_400(admin):
    res = admin.post("/api/save-margins", content=b"{zly", headers={"Content-Type": "application/json"})
    assert res.status_code == 400


@pytest.mark.parametrize("url,ok", [
    ("javascript:alert(1)", False), ('x" onerror="alert(1)', False), ("data:text/html,<b>", False),
    ("/static/images/abc.png", True), ("https://antyramy.eu/a.jpg", True), ("", True),
])
def test_save_margins_adres_zdjecia(admin, url, ok):
    pid = _profil()
    res = admin.post("/api/save-margins", json={"profile_id": pid, "img_url": url, "description": "", "shop_url": ""})
    assert (res.status_code == 200) is ok, res.text


def test_bez_logowania_403_przed_walidacja():
    res = TestClient(app).post("/api/save-margins", json={"updates": [{"margin": "abc"}]})
    assert res.status_code == 403


# ── 1.2 profile ───────────────────────────────────────────────────────────────

def _profil_body(**kw):
    b = {"code": "N-" + uuid.uuid4().hex[:8], "name": "Nowy", "category": "drewno", "width_mm": 20,
         "price_mb": 12.5, "margin_hurt": 40, "img_url": "", "description": "", "shop_url": "",
         "sort_order": 0, "active": 1}
    b.update(kw)
    return b


@pytest.mark.parametrize("zmiana", [
    {"margin_hurt": "abc"}, {"margin_hurt": 0}, {"margin_hurt": 99}, {"width_mm": "abc"},
    {"price_mb": "12,50"}, {"price_mb": -1}, {"price_mb": "nan"}, {"category": "zloto"},
    {"code": ""}, {"name": ""}, {"shop_url": "javascript:void(0)"},
])
def test_profil_odrzuca_zle_dane(admin, zmiana):
    res = admin.post("/api/profiles", json=_profil_body(**zmiana))
    assert res.status_code == 422, res.text


def test_profil_dodanie_i_duplikat_409(admin):
    body = _profil_body()
    assert admin.post("/api/profiles", json=body).status_code == 200
    dup = admin.post("/api/profiles", json=body)
    assert dup.status_code == 409 and "już istnieje" in dup.json()["error"]


def test_profil_lista_zamiast_obiektu_422(admin):
    assert admin.post("/api/profiles", json=[1, 2]).status_code == 422


def test_profil_edycja_nieistniejacego_404(admin):
    assert admin.put("/api/profiles/999999", json=_profil_body()).status_code == 404


def test_profil_edycja_ok(admin):
    pid = _profil()
    res = admin.put(f"/api/profiles/{pid}", json=_profil_body(price_mb=33))
    assert res.status_code == 200
    with get_conn() as conn:
        assert conn.execute("SELECT price_mb FROM profiles WHERE id=?", (pid,)).fetchone()[0] == 33


# ── 1.2 ustawienia ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("dane", [
    {"vat": "nan"}, {"vat": "inf"}, {"vat": 150}, {"glass_price_m2": "abc"}, {"glass_price_m2": -1},
    {"margin_ant_szklo": 100}, {"margin_glass": -1}, {"labor_small": "1e400"},
    {"nieznany_klucz": "1"}, {"admin_password_hash": "x"},
    {"wc_url": "http://b2b.antyramy.eu"}, {"wc_price_type": "brutto"}, {"wc_secret": "cs_ ma spacje"},
])
def test_ustawienia_odrzuca_zle(admin, dane):
    with get_conn() as conn:
        przed = dict(conn.execute("SELECT key, value FROM settings").fetchall())
    res = admin.post("/api/settings", json=dane)
    assert res.status_code == 422, res.text
    with get_conn() as conn:
        assert dict(conn.execute("SELECT key, value FROM settings").fetchall()) == przed


def test_ustawienia_przecinek_i_puste(admin):
    res = admin.post("/api/settings", json={"glass_price_m2": "28,50", "vat": "", "wc_price_type": "gross"})
    assert res.status_code == 200
    with get_conn() as conn:
        s = dict(conn.execute("SELECT key, value FROM settings").fetchall())
    assert s["glass_price_m2"] == "28.50"
    assert s["vat"] == "23"  # puste = bez zmiany


def test_ustawienia_zly_json_400(admin):
    res = admin.post("/api/settings", content=b"nie-json", headers={"Content-Type": "application/json"})
    assert res.status_code == 400


# ── 1.2 powiązania WC ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("ids", ["123", [-1], [0], ["abc"], [2**40]])
def test_wc_links_odrzuca(admin, ids):
    pid = _profil()
    assert admin.put(f"/api/profiles/{pid}/wc-links", json={"ids": ids}).status_code == 422


def test_wc_links_ok_i_nieistniejacy_profil(admin):
    pid = _profil()
    assert admin.put(f"/api/profiles/{pid}/wc-links", json={"ids": [12, 34]}).status_code == 200
    assert admin.get(f"/api/profiles/{pid}/wc-links").json()["ids"] == [12, 34]
    assert admin.put("/api/profiles/999999/wc-links", json={"ids": [1]}).status_code == 404


# ── 1.2 /calculate nigdy 500 ──────────────────────────────────────────────────

@pytest.mark.parametrize("pid", ["abc", "1.5", "NaN", "inf", "ąę", str(10**30), "-5", "x" * 5000])
def test_calculate_zle_profile_id_przekierowuje(pid):
    res = TestClient(app).post("/calculate", data={"category": "drewno", "profile_id": pid}, follow_redirects=False)
    assert res.status_code == 303


def test_calculate_zle_dane_w_bazie_nie_daja_500():
    # dane zapisane przed walidacją (albo ręcznie w bazie) nie mogą wywalić strony
    pid = _profil()
    with get_conn() as conn:
        conn.execute("UPDATE profiles SET price_mb='abc', width_mm='12,5', margin_hurt='x' WHERE id=?", (pid,))
        conn.execute("INSERT INTO format_margins (mode,profile_id,format,margin,labor) VALUES "
                     "('wholesale',?,'30x40','abc','nan')", (pid,))
        conn.execute("INSERT OR REPLACE INTO settings (key,value) VALUES ('margin_back','nan')")
    try:
        res = TestClient(app).post("/calculate", data={"category": "drewno", "profile_id": str(pid), "front_type": "szklo"})
        assert res.status_code == 200
        assert "nan" not in re.findall(r"format-net-val\">([^<]*)", res.text)
    finally:
        with get_conn() as conn:
            conn.execute("UPDATE settings SET value='20' WHERE key='margin_back'")


def test_calc_nan_w_ustawieniach_bierze_domyslna():
    r = calculate_price(format_name="30x40", profile={"width_mm": 20, "price_mb": 10, "margin_hurt": 40},
                        settings={"vat": "nan", "glass_price_m2": "inf", "margin_glass": "nan"},
                        category="drewno", front_type="szklo", with_pp=False, labor_override="abc",
                        margin_override="nan")
    assert r["vat"] == 23
    assert r["net"] > 0 and r["gross"] > r["net"]


# ── 1.4 antyrama „sama rama” ──────────────────────────────────────────────────

def test_calc_antyrama_sama_rama_bez_wyceny():
    r = calculate_price(format_name="30x40", profile={}, settings={}, category="antyrama",
                        front_type="sama_rama", with_pp=False, labor_override=None)
    assert r == {}


def test_calculate_antyrama_sama_rama_dostaje_szklo_nie_zero():
    res = TestClient(app).post("/calculate", data={"category": "antyrama", "front_type": "sama_rama"})
    assert res.status_code == 200
    ceny = re.findall(r'format-net-val">([\d.]+) zł', res.text)
    assert len(ceny) == 17
    assert all(float(c) > 0 for c in ceny)
    assert '"antyrama_szklo"' in res.text  # nazwa PDF = szkło, nie sama rama


def test_strona_chowa_kafelek_sama_rama_dla_antyramy():
    res = TestClient(app).post("/calculate", data={"category": "antyrama", "front_type": "szklo"})
    tile = re.search(r'<label([^>]*)>\s*<input type="radio" name="front_type" value="sama_rama"', res.text)
    assert tile and "display:none" in tile.group(1)
    assert "toggleSamaRama" in res.text


def test_rama_drewniana_sama_rama_nadal_dziala():
    r = calculate_price(format_name="30x40", profile={"width_mm": 20, "price_mb": 10, "margin_hurt": 40},
                        settings={}, category="drewno", front_type="sama_rama", with_pp=False, labor_override=None)
    assert r["net"] > 0


@pytest.mark.parametrize("metoda,sciezka", [
    ("put", "/api/profiles/{id}"), ("delete", "/api/profiles/{id}"),
    ("get", "/api/profiles/{id}/wc-links"), ("put", "/api/profiles/{id}/wc-links"),
    ("post", "/api/profiles/{id}/sync-wc"),
])
@pytest.mark.parametrize("pid", [999_999, 10**30])
def test_nieistniejacy_lub_za_duzy_id_profilu_404(admin, metoda, sciezka, pid):
    kw = {}
    if metoda == "put":
        kw["json"] = {"ids": [1]} if "wc-links" in sciezka else _profil_body()
    res = getattr(admin, metoda)(sciezka.format(id=pid), **kw)
    assert res.status_code == 404, res.text
