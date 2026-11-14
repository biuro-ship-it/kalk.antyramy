"""
Testy synchronizacji z WooCommerce na atrapie HTTP (bez sieci) — punkt 1.3 planu naprawy:
wysyłamy tylko ceny skończone > 0, pominięte formaty i złe ceny są w wyniku,
a wysłana cena = cena z kalkulatora (niezmiennik).
"""
import asyncio
import json
import uuid

import httpx
import pytest

from api import wc_sync
from api.calc import calculate_price
from api.database import get_conn

SETTINGS = {
    "wc_url": "https://sklep.test", "wc_key": "ck_test", "wc_secret": "cs_test",
    "wc_attr_format": "format", "wc_attr_material": "materiał", "wc_price_type": "gross",
    "vat": "23", "glass_price_m2": "28", "plexsa_price_m2": "55", "back_price_m2": "12",
    "margin_glass": "30", "margin_plexsa": "45", "margin_back": "20",
    "labor_small": "2.5", "labor_medium": "4", "labor_large": "6.5",
}


def _var(vid, fmt, mat="Szkło"):
    return {"id": vid, "attributes": [{"name": "Format", "option": fmt}, {"name": "Materiał", "option": mat}]}


class FakeWC:
    """Atrapa REST API WooCommerce: zapamiętuje, co zostało wysłane."""

    def __init__(self, products):
        self.products = products          # wc_id → dict (type, attributes, variations)
        self.sent = []                    # (metoda, ścieżka, json)

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "GET":
            for wc_id, p in self.products.items():
                if path.endswith(f"/products/{wc_id}"):
                    return httpx.Response(200, json={"id": wc_id, "type": p["type"],
                                                     "attributes": p.get("attributes", [])})
                if path.endswith(f"/products/{wc_id}/variations"):
                    return httpx.Response(200, json=p["variations"])
            return httpx.Response(404, json={})
        body = json.loads(request.content or b"{}")
        self.sent.append((request.method, path, body))
        return httpx.Response(200, json={})


@pytest.fixture
def fake_wc(monkeypatch):
    holder = {}

    def factory(products):
        fake = FakeWC(products)
        real = httpx.AsyncClient

        def client(*a, **kw):
            kw["transport"] = httpx.MockTransport(fake.handler)
            return real(*a, **kw)

        monkeypatch.setattr(wc_sync.httpx, "AsyncClient", client)
        holder["fake"] = fake
        return fake

    return factory


def _profil_z_linkiem(wc_ids, **pola):
    code = "WC-" + uuid.uuid4().hex[:8]
    p = {"width_mm": 20, "price_mb": 10, "margin_hurt": 40, **pola}
    with get_conn() as conn:
        pid = conn.execute(
            "INSERT INTO profiles (code,name,category,width_mm,price_mb,margin_hurt) VALUES (?,?,?,?,?,?)",
            (code, code, "drewno", p["width_mm"], p["price_mb"], p["margin_hurt"]),
        ).lastrowid
        for w in wc_ids:
            conn.execute("INSERT INTO wc_links (profile_id, wc_product_id) VALUES (?,?)", (pid, w))
        row = dict(conn.execute("SELECT * FROM profiles WHERE id=?", (pid,)).fetchone())
    return pid, row


def _sync(pid, profile, settings=SETTINGS):
    return asyncio.run(wc_sync.sync_profile(pid, profile, settings))


def _cena_strony(profile, fmt, front="szklo", settings=SETTINGS, exc=None):
    exc = exc or {}
    r = calculate_price(format_name=fmt, profile=profile, settings=settings, category="drewno",
                        front_type=front, with_pp=False, labor_override=exc.get("labor"),
                        margin_override=exc.get("margin"))
    return str(round(r["gross"], 2))


def test_variable_wysyla_tylko_dobre_ceny_i_pokazuje_pominiete(fake_wc):
    pid, profile = _profil_z_linkiem([101])
    # zła robocizna zapisana w bazie przed walidacją → ujemna cena dla 30x40
    with get_conn() as conn:
        conn.execute("INSERT INTO format_margins (mode,profile_id,format,margin,labor) "
                     "VALUES ('wholesale',?,'30x40',NULL,-1000)", (pid,))
    fake = fake_wc({101: {"type": "variable", "variations": [
        _var(1, "10x15"), _var(2, "30x40"), _var(3, "50x60"), _var(4, "21x29,7", "Plexa"),
    ]}})
    out = _sync(pid, profile)

    [(method, path, body)] = fake.sent
    assert path.endswith("/products/101/variations/batch")
    wyslane = {u["id"]: u["regular_price"] for u in body["update"]}
    assert set(wyslane) == {1, 4}                       # 30x40 (zła cena) i 50x60 (brak mapy) nie poszły
    assert all(float(v) > 0 for v in wyslane.values())
    # niezmiennik: cena w sklepie = cena z kalkulatora
    assert wyslane[1] == _cena_strony(profile, "10x15")
    assert wyslane[4] == _cena_strony(profile, "21x29.7", front="pleksa")

    [r] = out["results"]
    assert r["ok"] is True and r["updated"] == 2
    assert r["skipped"] == ["50x60"]
    assert len(r["invalid"]) == 1 and "30x40" in r["invalid"][0]


def test_nan_w_ustawieniach_nie_trafia_do_sklepu(fake_wc):
    pid, profile = _profil_z_linkiem([102])
    fake = fake_wc({102: {"type": "variable", "variations": [_var(1, "30x40")]}})
    zle = {**SETTINGS, "vat": "nan", "margin_glass": "inf"}
    _sync(pid, profile, zle)
    [(_, _, body)] = fake.sent
    cena = body["update"][0]["regular_price"]
    assert cena not in ("nan", "inf") and float(cena) > 0
    assert cena == _cena_strony(profile, "30x40", settings=zle)


def test_wszystkie_ceny_zle_nic_nie_wysyla(fake_wc):
    pid, profile = _profil_z_linkiem([103], price_mb=0)
    zero = {**SETTINGS, "glass_price_m2": "0", "back_price_m2": "0",
            "labor_small": "0", "labor_medium": "0", "labor_large": "0"}
    fake = fake_wc({103: {"type": "variable", "variations": [_var(1, "10x15"), _var(2, "30x40")]}})
    out = _sync(pid, profile, zero)
    assert fake.sent == []
    [r] = out["results"]
    assert r["ok"] is False and "zła cena" in r["error"]
    assert out["ok"] is False


def test_simple_zla_cena_bez_wysylki(fake_wc):
    pid, profile = _profil_z_linkiem([104])
    with get_conn() as conn:
        conn.execute("INSERT INTO format_margins (mode,profile_id,format,margin,labor) "
                     "VALUES ('wholesale',?,'30x40',NULL,-500)", (pid,))
    fake = fake_wc({104: {"type": "simple", "attributes": [
        {"name": "Format", "options": ["30x40"]}, {"name": "Materiał", "options": ["Szkło"]}]}})
    out = _sync(pid, profile)
    assert fake.sent == []
    assert out["results"][0]["ok"] is False and "Nie wysłano" in out["results"][0]["error"]


def test_simple_dobra_cena_rowna_stronie(fake_wc):
    pid, profile = _profil_z_linkiem([105])
    fake = fake_wc({105: {"type": "simple", "attributes": [
        {"name": "Format", "options": ["29,7x42"]}, {"name": "Materiał", "options": ["Szkło"]}]}})
    out = _sync(pid, profile)
    [(method, _, body)] = fake.sent
    assert method == "PUT"
    assert body["regular_price"] == _cena_strony(profile, "29.7x42")
    assert out["ok"] is True
