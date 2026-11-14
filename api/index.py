"""
Główna aplikacja FastAPI — kalk.antyramy.eu
Uruchamiana przez Phusion Passenger (passenger_wsgi.py) na mydevil.net
"""
from pathlib import Path
from typing import Optional

import re
import unicodedata
import uuid

from fastapi import FastAPI, File, Form, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .database import init_db, get_conn
from .calc import _num, calculate_all, front_spec, FRONT_TYPES, DEFAULT_FRONT
from .auth import (
    verify_password, verify_cookie, make_session_token, set_password,
    login_blocked, register_failed_login, clear_failed_logins,
)
from .archive import create_archive, list_archives
from .wc_sync import sync_profile

BASE_DIR = Path(__file__).parent.parent
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

# Schemat bazy tworzymy przy imporcie modułu, NIE w zdarzeniu startup.
# Passenger uruchamia aplikację przez a2wsgi (ASGI->WSGI), który nie obsługuje
# protokołu lifespan ASGI — zdarzenia @app.on_event("startup") nigdy się nie wykonują.
init_db()

app = FastAPI(docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@app.exception_handler(Exception)
async def global_error(request: Request, exc: Exception):
    print(f"[ERROR] {exc}")
    return HTMLResponse(
        "<div style='padding:20px;color:#b91c1c;font-family:sans-serif'>"
        "<h3>Błąd serwera.</h3><p>Spróbuj ponownie lub skontaktuj się z obsługą.</p>"
        "</div>",
        status_code=500,
    )


# ── helpers ───────────────────────────────────────────────────────────────────

def _settings() -> dict:
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    return {r["key"]: r["value"] for r in rows}


def _profiles(category: Optional[str] = None) -> list:
    with get_conn() as conn:
        if category:
            rows = conn.execute(
                "SELECT * FROM profiles WHERE active=1 AND category=? ORDER BY sort_order, code",
                (category,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM profiles WHERE active=1 ORDER BY category, sort_order, code"
            ).fetchall()
    return [dict(r) for r in rows]


def _margin_exceptions(profile_id: int) -> dict:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT mode, format, margin, labor FROM format_margins WHERE profile_id=?",
            (profile_id,)
        ).fetchall()
    return {f"{r['mode']}__{r['format']}": {"margin": r["margin"], "labor": r["labor"]} for r in rows}


def _is_admin(request: Request) -> bool:
    token = request.cookies.get("kalk_admin", "")
    return verify_cookie(token) if token else False


# nazwa pliku PDF przy wydruku wyceny (document.title) — jedno miejsce slugowania
ANTYRAMA_PRINT_NAMES = {
    "szklo":     "antyrama_szklo",
    "szklo_ar":  "antyrama_szklo_antyreflex",
    "pleksa":    "antyrama_pleksa",
    "pleksa_ar": "antyrama_pleksa_antyreflex",
    "sama_rama": "antyrama_sama_rama",
}


def slugify(text: str) -> str:
    """Małe litery, bez polskich znaków, wszystko poza [a-z0-9] → '_'."""
    text = str(text).lower().replace("ł", "l")  # ł nie rozkłada się w NFKD
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def print_name(category: str, front_type: str, profile: dict) -> str:
    if category == "antyrama":
        return ANTYRAMA_PRINT_NAMES.get(front_type, ANTYRAMA_PRINT_NAMES[DEFAULT_FRONT])
    return slugify(f"{category}_{profile.get('code', '')}")


# ── strona główna ─────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse(request, "index.html", {
        "profiles": _profiles(),
        "front_types": FRONT_TYPES,
        "is_admin": _is_admin(request),
    })


@app.post("/refresh")
async def refresh():
    return RedirectResponse("/", status_code=303)


# ── oblicz cenę ───────────────────────────────────────────────────────────────

@app.post("/calculate", response_class=HTMLResponse)
async def calculate(
    request: Request,
    profile_id: Optional[str] = Form(None),
    category: str = Form("drewno"),
    front_type: str = Form("szklo"),
    with_pp: Optional[str] = Form(None),
    mode: str = Form("wholesale"),
):
    s = _settings()
    is_admin = _is_admin(request)

    # nieznane wypełnienie (stary link, ręcznie spreparowany POST) → domyślne szkło
    if front_type not in FRONT_TYPES:
        front_type = DEFAULT_FRONT

    if category == "antyrama":
        # Osobny wirtualny wiersz (active=0) dla szkła i pleksy — niezerowe id
        # potrzebne do zapisu marż per format (FK format_margins.profile_id),
        # a różne id daje niezależne marże dla każdego wypełnienia. Marżę bazową
        # bierzemy z ustawień, nie z kolumny margin_hurt profilu.
        antyrama_code = front_spec(front_type)["antyrama_code"]
        with get_conn() as conn:
            row = conn.execute("SELECT * FROM profiles WHERE code=?", (antyrama_code,)).fetchone()
        profile = dict(row)
        # (margin_hurt działa już tylko przy „sama rama" — z wypełnieniem liczą się margin_ant_*)
        profile["margin_hurt"] = _num(s, "margin_antyrama", 35)
        profile["code"] = "ANTYRAMA"  # czytelny nagłówek karty zamiast ANTYRAMA_GLASS/PLEXA
    else:
        pid = int(profile_id) if profile_id and str(profile_id).strip() else None
        if not pid:
            return RedirectResponse("/", status_code=303)
        with get_conn() as conn:
            row = conn.execute("SELECT * FROM profiles WHERE id=? AND active=1", (pid,)).fetchone()
        if not row:
            return RedirectResponse("/", status_code=303)
        profile = dict(row)

    exc = _margin_exceptions(profile["id"])
    results = calculate_all(
        profile=profile, settings=s, category=category,
        front_type=front_type, with_pp=bool(with_pp),
        margin_exceptions=exc, mode=mode,
    )

    return templates.TemplateResponse(request, "index.html", {
        "results": results,
        "profile": profile,
        "profiles": _profiles(),
        "front_types": FRONT_TYPES,
        "category": category,
        "front_type": front_type,
        "with_pp": with_pp,
        "mode": mode,
        "is_admin": is_admin,
        "vat": s.get("vat", 23),
        "print_name": print_name(category, front_type, profile),
    })


# ── API admin — marże ─────────────────────────────────────────────────────────

@app.post("/api/save-margins")
async def save_margins(request: Request):
    if not _is_admin(request):
        return JSONResponse({"ok": False, "error": "Brak autoryzacji"}, status_code=403)
    data = await request.json()
    with get_conn() as conn:
        # antyramy liczą się z 4 marż per wypełnienie — marż per format dla nich nie zapisujemy
        antyrama_ids = {r["id"] for r in conn.execute(
            "SELECT id FROM profiles WHERE category='antyrama'").fetchall()}
        for u in data.get("updates", []):
            if int(u["profile_id"]) in antyrama_ids:
                continue
            conn.execute("""
                INSERT INTO format_margins (mode, profile_id, format, margin, labor)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(mode, profile_id, format) DO UPDATE SET
                    margin=excluded.margin, labor=excluded.labor
            """, (u["mode"], u["profile_id"], u["format"], u["margin"], u["labor"]))
        if data.get("profile_id"):
            conn.execute(
                "UPDATE profiles SET img_url=?, description=?, shop_url=? WHERE id=?",
                (data.get("img_url", ""), data.get("description", ""), data.get("shop_url", ""), data["profile_id"])
            )
    return JSONResponse({"ok": True})


# ── API admin — profile ───────────────────────────────────────────────────────

@app.post("/api/profiles")
async def add_profile(request: Request):
    if not _is_admin(request):
        return JSONResponse({"ok": False}, status_code=403)
    data = await request.json()
    with get_conn() as conn:
        cur = conn.execute("""
            INSERT INTO profiles (code, name, category, width_mm, price_mb, margin_hurt, img_url, description, shop_url, sort_order)
            VALUES (:code, :name, :category, :width_mm, :price_mb, :margin_hurt, :img_url, :description, :shop_url, :sort_order)
        """, data)
    return JSONResponse({"ok": True, "id": cur.lastrowid})


@app.put("/api/profiles/{profile_id}")
async def update_profile(profile_id: int, request: Request):
    if not _is_admin(request):
        return JSONResponse({"ok": False}, status_code=403)
    data = await request.json()
    data["id"] = profile_id
    with get_conn() as conn:
        conn.execute("""
            UPDATE profiles SET
                code=:code, name=:name, category=:category,
                width_mm=:width_mm, price_mb=:price_mb, margin_hurt=:margin_hurt,
                img_url=:img_url, description=:description, shop_url=:shop_url, active=:active
            WHERE id=:id
        """, data)
    return JSONResponse({"ok": True})


@app.delete("/api/profiles/{profile_id}")
async def delete_profile(profile_id: int, request: Request):
    if not _is_admin(request):
        return JSONResponse({"ok": False}, status_code=403)
    with get_conn() as conn:
        conn.execute("UPDATE profiles SET active=0 WHERE id=?", (profile_id,))
    return JSONResponse({"ok": True})


# ── API admin — ustawienia ────────────────────────────────────────────────────

@app.post("/api/settings")
async def update_settings(request: Request):
    if not _is_admin(request):
        return JSONResponse({"ok": False}, status_code=403)
    data = await request.json()
    with get_conn() as conn:
        for key, value in data.items():
            if key == "admin_password_hash":
                continue
            if value is None or str(value).strip() == "":
                continue  # pustych pól nie zapisujemy — zostaje poprzednia wartość
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (key, str(value))
            )
    return JSONResponse({"ok": True})


@app.post("/api/set-password")
async def change_password(request: Request, new_password: str = Form(...)):
    if not _is_admin(request):
        return JSONResponse({"ok": False}, status_code=403)
    set_password(new_password)
    return RedirectResponse("/admin", status_code=303)


# ── API admin — WooCommerce ────────────────────────────────────────────────────

@app.get("/api/profiles/{profile_id}/wc-links")
async def get_wc_links(profile_id: int, request: Request):
    if not _is_admin(request):
        return JSONResponse({"ok": False}, status_code=403)
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT wc_product_id FROM wc_links WHERE profile_id=? ORDER BY wc_product_id",
            (profile_id,)
        ).fetchall()
    return JSONResponse({"ok": True, "ids": [r["wc_product_id"] for r in rows]})


@app.put("/api/profiles/{profile_id}/wc-links")
async def set_wc_links(profile_id: int, request: Request):
    """Zastępuje całą listę powiązanych produktów WC dla profilu."""
    if not _is_admin(request):
        return JSONResponse({"ok": False}, status_code=403)
    data = await request.json()
    ids = [int(i) for i in data.get("ids", []) if str(i).strip().isdigit()]
    with get_conn() as conn:
        conn.execute("DELETE FROM wc_links WHERE profile_id=?", (profile_id,))
        for wc_id in ids:
            conn.execute(
                "INSERT OR IGNORE INTO wc_links (profile_id, wc_product_id) VALUES (?,?)",
                (profile_id, wc_id)
            )
    return JSONResponse({"ok": True})


@app.post("/api/profiles/{profile_id}/sync-wc")
async def sync_wc(profile_id: int, request: Request):
    if not _is_admin(request):
        return JSONResponse({"ok": False}, status_code=403)
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
    if not row:
        return JSONResponse({"ok": False, "error": "Profil nie istnieje"}, status_code=404)
    result = await sync_profile(profile_id, dict(row), _settings())
    return JSONResponse(result)


# ── upload zdjęcia ────────────────────────────────────────────────────────────

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
MAX_UPLOAD_BYTES = 1 * 1024 * 1024  # 1 MB
IMAGES_DIR = BASE_DIR / "static" / "images"

@app.post("/api/upload-image")
async def upload_image(request: Request, file: UploadFile = File(...)):
    if not _is_admin(request):
        return JSONResponse({"ok": False, "error": "Brak autoryzacji"}, status_code=403)

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return JSONResponse({"ok": False, "error": f"Niedozwolony typ pliku. Dozwolone: {', '.join(ALLOWED_EXTENSIONS)}"})

    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        return JSONResponse({"ok": False, "error": "Plik za duży (max 1 MB)"})

    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    dest = IMAGES_DIR / filename
    dest.write_bytes(content)

    url = f"/static/images/{filename}"
    return JSONResponse({"ok": True, "url": url})


# ── manifest PWA ──────────────────────────────────────────────────────────────

@app.get("/manifest.json")
async def manifest():
    return JSONResponse({
        "short_name": "Antyramy",
        "name": "Antyramy.eu — Kalkulator Ramek",
        "description": "Wycena ramek fotograficznych i obrazowych",
        "icons": [
            {"src": "https://godek.eu/upload/elogo6.jpg", "sizes": "192x192", "type": "image/jpeg", "purpose": "any maskable"},
            {"src": "https://godek.eu/upload/elogo6.jpg", "sizes": "512x512", "type": "image/jpeg", "purpose": "any maskable"},
        ],
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait",
        "theme_color": "#0f172a",
        "background_color": "#ffffff",
        "categories": ["business", "productivity"],
        "lang": "pl",
    }, headers={"Content-Type": "application/manifest+json"})


# ── archiwum ──────────────────────────────────────────────────────────────────

@app.post("/admin/archive")
async def make_archive(request: Request, note: str = Form("")):
    if not _is_admin(request):
        return RedirectResponse("/admin/login", status_code=303)
    from datetime import datetime
    zip_bytes = create_archive(note=note)
    filename = f"cennik_{datetime.now().strftime('%Y-%m-%d')}.zip"
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ── panel admina ──────────────────────────────────────────────────────────────

HIDDEN_SETTINGS = ("admin_password_hash", "wc_secret")

@app.get("/admin/login", response_class=HTMLResponse)
async def admin_login(request: Request):
    return templates.TemplateResponse(request, "admin/login.html", {"error": ""})


@app.post("/admin/login")
async def admin_login_post(request: Request, password: str = Form(...)):
    ip = request.client.host if request.client else "unknown"
    if login_blocked(ip):
        return templates.TemplateResponse(request, "admin/login.html", {
            "error": "Za dużo nieudanych prób. Spróbuj ponownie za 15 minut."
        }, status_code=429)
    if not verify_password(password):
        register_failed_login(ip)
        return templates.TemplateResponse(request, "admin/login.html", {
            "error": "Nieprawidłowe hasło"
        })
    clear_failed_logins(ip)
    token = make_session_token(password)
    response = RedirectResponse("/admin", status_code=303)
    response.set_cookie("kalk_admin", token, httponly=True, max_age=604800, samesite="Lax")  # 7 dni
    return response


@app.get("/admin/logout")
async def admin_logout():
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("kalk_admin")
    return response


@app.get("/admin", response_class=HTMLResponse)
async def admin_panel(request: Request):
    if not _is_admin(request):
        return RedirectResponse("/admin/login", status_code=303)
    s = _settings()
    # sekrety nie trafiają do HTML panelu (źródło strony, cache przeglądarki);
    # pole wc_secret jest tylko do zapisu — puste = zostaje zapisany klucz
    wc_secret_set = bool(s.get("wc_secret"))
    for key in HIDDEN_SETTINGS:
        s.pop(key, None)
    return templates.TemplateResponse(request, "admin/panel.html", {
        "profiles": _profiles(),
        "settings": s,
        "wc_secret_set": wc_secret_set,
        "archives": list_archives(),
    })
