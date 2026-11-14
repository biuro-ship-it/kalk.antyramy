"""
Testy integracyjne tras HTTP (api/index.py) przez FastAPI TestClient.
Baza jest tymczasowa (patrz conftest.py) i pusta — bez profili.
"""
from fastapi.testclient import TestClient

from api.auth import set_password
from api.database import get_conn
from api.index import BASE_DIR, app

client = TestClient(app)


def test_home_returns_200_not_500():
    # Regresja: wcześniej 500 ("no such table: profiles"), bo init_db był
    # w @app.on_event("startup"), którego a2wsgi (ASGI->WSGI) nie uruchamia.
    response = client.get("/")
    assert response.status_code == 200
    assert "<html" in response.text.lower()


def test_manifest_is_served_with_correct_type():
    response = client.get("/manifest.json")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/manifest+json")


def test_calculate_antyrama_renders_without_profile():
    response = client.post(
        "/calculate",
        data={"category": "antyrama", "front_type": "szklo", "mode": "wholesale"},
    )
    assert response.status_code == 200


def test_calculate_without_profile_redirects_home():
    response = client.post(
        "/calculate", data={"category": "drewno"}, follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_admin_panel_requires_auth():
    response = client.get("/admin", follow_redirects=False)
    assert response.status_code == 303
    assert "/admin/login" in response.headers["location"]


def test_api_profiles_forbidden_without_admin():
    response = client.post("/api/profiles", json={})
    assert response.status_code == 403


def test_admin_login_flow():
    fresh = TestClient(app)  # własny klient, żeby cookie nie wyciekło do innych testów

    bad = fresh.post("/admin/login", data={"password": "zle"}, follow_redirects=False)
    assert bad.status_code == 200
    assert "Nieprawidłowe hasło" in bad.text

    set_password("tajne123")
    ok = fresh.post("/admin/login", data={"password": "tajne123"}, follow_redirects=False)
    assert ok.status_code == 303
    assert "kalk_admin" in ok.headers.get("set-cookie", "")


def _admin_client() -> TestClient:
    c = TestClient(app)
    set_password("tajne123")
    c.post("/admin/login", data={"password": "tajne123"})
    return c


def test_save_margins_single_update_persists():
    # Frontend wysyła marże pojedynczo (omija WAF) — backend musi przyjąć
    # żądanie z jednym wpisem i bez metadanych profilu na górze.
    c = _admin_client()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO profiles (code,name,category,width_mm,price_mb,margin_hurt) "
            "VALUES ('SM','SM','drewno',30,10,40)"
        )
        pid = conn.execute("SELECT id FROM profiles WHERE code='SM'").fetchone()["id"]

    res = c.post("/api/save-margins", json={
        "updates": [{"mode": "wholesale", "profile_id": pid, "format": "30x40", "margin": 55, "labor": 3}]
    })
    assert res.status_code == 200
    assert res.json()["ok"] is True

    with get_conn() as conn:
        row = conn.execute(
            "SELECT margin, labor FROM format_margins WHERE profile_id=? AND format='30x40'", (pid,)
        ).fetchone()
    assert row["margin"] == 55
    assert row["labor"] == 3


def test_save_margins_forbidden_without_admin():
    res = TestClient(app).post("/api/save-margins", json={"updates": []})
    assert res.status_code == 403


def _antyrama_pid(code: str) -> int:
    with get_conn() as conn:
        return conn.execute("SELECT id FROM profiles WHERE code=?", (code,)).fetchone()["id"]


def test_calculate_antyrama_renders_real_profile_id():
    # Regresja: antyrama miała syntetyczne id=0, więc zapis marży per format
    # leciał z profile_id=0 i łamał FK (500). Teraz front dostaje realne id.
    res = client.post(
        "/calculate",
        data={"category": "antyrama", "front_type": "szklo", "mode": "wholesale"},
    )
    assert res.status_code == 200
    pid = _antyrama_pid("ANTYRAMA_GLASS")
    assert pid > 0
    assert f"const PROFILE_ID = {pid};" in res.text


def test_calculate_antyrama_glass_and_plexa_use_distinct_profiles():
    # Szkło i pleksa muszą trafiać na różne profile, żeby marże były niezależne.
    glass = client.post(
        "/calculate", data={"category": "antyrama", "front_type": "szklo"}
    )
    plexa = client.post(
        "/calculate", data={"category": "antyrama", "front_type": "pleksa"}
    )
    glass_pid = _antyrama_pid("ANTYRAMA_GLASS")
    plexa_pid = _antyrama_pid("ANTYRAMA_PLEXA")
    assert glass_pid != plexa_pid
    assert f"const PROFILE_ID = {glass_pid};" in glass.text
    assert f"const PROFILE_ID = {plexa_pid};" in plexa.text


def test_save_margins_antyrama_is_ignored():
    # Antyramy liczą się z 4 marż per wypełnienie (settings) — zapis marży
    # per format dla wirtualnych profili antyram jest pomijany (bez błędu).
    c = _admin_client()
    glass_pid = _antyrama_pid("ANTYRAMA_GLASS")
    plexa_pid = _antyrama_pid("ANTYRAMA_PLEXA")

    res = c.post("/api/save-margins", json={"updates": [
        {"mode": "wholesale", "profile_id": glass_pid, "format": "30x40", "margin": 60, "labor": 0},
        {"mode": "wholesale", "profile_id": plexa_pid, "format": "30x40", "margin": 45, "labor": 0},
    ]})
    assert res.status_code == 200
    assert res.json()["ok"] is True

    with get_conn() as conn:
        rows = conn.execute(
            "SELECT 1 FROM format_margins WHERE profile_id IN (?,?)", (glass_pid, plexa_pid)
        ).fetchall()
    assert rows == []


def test_calculate_antyrama_all_four_fronts_use_distinct_profiles():
    # Cztery wypełnienia antyramy = cztery osobne profile → niezależne marże per format.
    codes = {
        "szklo":     "ANTYRAMA_GLASS",
        "szklo_ar":  "ANTYRAMA_GLASS_AR",
        "pleksa":    "ANTYRAMA_PLEXA",
        "pleksa_ar": "ANTYRAMA_PLEXA_AR",
    }
    pids = {}
    for front_type, code in codes.items():
        res = client.post(
            "/calculate", data={"category": "antyrama", "front_type": front_type}
        )
        assert res.status_code == 200
        pid = _antyrama_pid(code)
        assert f"const PROFILE_ID = {pid};" in res.text
        pids[front_type] = pid

    assert len(set(pids.values())) == 4


def test_calculate_antyrama_hides_per_format_margin_inputs():
    # Admin nie widzi pól marży/pracy per format dla antyram (nie działają na cenę).
    c = _admin_client()
    anty = c.post("/calculate", data={"category": "antyrama", "front_type": "szklo"})
    assert anty.status_code == 200
    assert 'title="Marża %"' not in anty.text


def test_antyrama_margin_settings_have_defaults():
    with get_conn() as conn:
        rows = dict(conn.execute(
            "SELECT key, value FROM settings WHERE key LIKE 'margin_ant_%'"
        ).fetchall())
    assert rows == {
        "margin_ant_szklo": "50", "margin_ant_szklo_ar": "50",
        "margin_ant_pleksa": "50", "margin_ant_pleksa_ar": "50",
    }


def test_admin_panel_shows_antyrama_margins():
    c = _admin_client()
    res = c.get("/admin")
    assert res.status_code == 200
    assert "Marże antyram" in res.text
    for key in ("margin_ant_szklo", "margin_ant_szklo_ar", "margin_ant_pleksa", "margin_ant_pleksa_ar"):
        assert f'data-key="{key}"' in res.text


def test_calculate_unknown_front_type_does_not_crash():
    res = client.post(
        "/calculate", data={"category": "antyrama", "front_type": "hakuna_matata"}
    )
    assert res.status_code == 200
    assert f"const PROFILE_ID = {_antyrama_pid('ANTYRAMA_GLASS')};" in res.text


def test_upload_image_rejects_over_1mb():
    c = _admin_client()
    big = b"x" * (1024 * 1024 + 1)  # 1 MB + 1 bajt
    res = c.post("/api/upload-image", files={"file": ("duzy.png", big, "image/png")})
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is False
    assert "1 MB" in body["error"]


def test_upload_image_accepts_small_png():
    c = _admin_client()
    small = b"x" * 1024  # 1 KB
    res = c.post("/api/upload-image", files={"file": ("maly.png", small, "image/png")})
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["url"].startswith("/static/images/")

    # sprzątanie: usuń realnie zapisany plik
    saved = BASE_DIR / body["url"].lstrip("/")
    if saved.exists():
        saved.unlink()


def test_logo_lokalne_nie_z_godek_eu():
    # Regresja 2026-11-14: logo z https://godek.eu/upload/elogo6.jpg zniknęło (404) – trzymamy je w static/
    for path in ("/", "/admin/login"):
        assert "godek.eu/upload" not in client.get(path).text
    assert "/static/logo.jpg" in client.get("/").text
    logo = client.get("/static/logo.jpg")
    assert logo.status_code == 200 and logo.headers["content-type"] == "image/jpeg"
    icons = client.get("/manifest.json").json()["icons"]
    assert all(i["src"] == "/static/logo.jpg" for i in icons)
