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
from pydantic import ValidationError
import sqlite3

from .database import init_db, get_conn
from .calc import _num, calculate_all, front_spec, FRONT_TYPES, DEFAULT_FRONT
from . import config
from .auth import (
    COOKIE_NAME, PASSWORD_LOGIN_EMAIL, SESSION_TTL_S,
    verify_password, verify_cookie, set_password,
    create_session, session_email, delete_session,
    login_blocked, register_failed_login, clear_failed_logins,
)
from .firebase_token import NotConfigured, TokenError, verify_token
from .archive import create_archive, list_archives
from .wc_sync import sync_profile
from .validation import (
    SaveMarginsBody, ProfileBody, WcLinksBody, clean_settings, format_validation_error,
)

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


def _err(message: str, status: int) -> JSONResponse:
    return JSONResponse({"ok": False, "error": message}, status_code=status)


async def _json_body(request: Request, model):
    """Ciało żądania → model Pydantic. Zwraca (obiekt, None) albo (None, odpowiedź błędu)."""
    try:
        raw = await request.json()
    except Exception:
        return None, _err("Niepoprawny JSON", 400)
    try:
        return model.model_validate(raw), None
    except ValidationError as e:
        return None, _err(format_validation_error(e), 422)


MAX_DB_ID = 2**63 - 1  # większe liczby SQLite odrzuca wyjątkiem (było 500)


def _profile_exists(conn, profile_id: int) -> bool:
    if not 0 < profile_id <= MAX_DB_ID:
        return False
    return conn.execute("SELECT 1 FROM profiles WHERE id=?", (profile_id,)).fetchone() is not None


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
    # antyrama „sama rama” nie ma wyceny (decyzja B) — kafelek jest ukryty, a ręczny POST
    # dostaje domyślne szkło zamiast cen 0,00 zł
    if category == "antyrama" and front_type == "sama_rama":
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
        try:
            pid = int(str(profile_id).strip()) if profile_id and str(profile_id).strip() else None
        except (ValueError, OverflowError):
            pid = None  # 'abc', '1.5', 'NaN' … → jak brak profilu
        if not pid or pid < 0 or pid > 2**63 - 1:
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
    body, error = await _json_body(request, SaveMarginsBody)
    if error:
        return error
    with get_conn() as conn:
        for pid in {u.profile_id for u in body.updates} | ({body.profile_id} if body.profile_id else set()):
            if not _profile_exists(conn, pid):
                return _err(f"Profil {pid} nie istnieje", 404)
        # antyramy liczą się z 4 marż per wypełnienie — marż per format dla nich nie zapisujemy
        antyrama_ids = {r["id"] for r in conn.execute(
            "SELECT id FROM profiles WHERE category='antyrama'").fetchall()}
        for u in body.updates:
            if u.profile_id in antyrama_ids:
                continue
            conn.execute("""
                INSERT INTO format_margins (mode, profile_id, format, margin, labor)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(mode, profile_id, format) DO UPDATE SET
                    margin=excluded.margin, labor=excluded.labor
            """, (u.mode, u.profile_id, u.format, u.margin, u.labor))
        if body.profile_id:
            conn.execute(
                "UPDATE profiles SET img_url=?, description=?, shop_url=? WHERE id=?",
                (body.img_url, body.description, body.shop_url, body.profile_id)
            )
    return JSONResponse({"ok": True})


# ── API admin — profile ───────────────────────────────────────────────────────

@app.post("/api/profiles")
async def add_profile(request: Request):
    if not _is_admin(request):
        return JSONResponse({"ok": False}, status_code=403)
    body, error = await _json_body(request, ProfileBody)
    if error:
        return error
    data = body.model_dump()
    data.pop("active", None)
    try:
        with get_conn() as conn:
            cur = conn.execute("""
                INSERT INTO profiles (code, name, category, width_mm, price_mb, margin_hurt, img_url, description, shop_url, sort_order)
                VALUES (:code, :name, :category, :width_mm, :price_mb, :margin_hurt, :img_url, :description, :shop_url, :sort_order)
            """, data)
    except sqlite3.IntegrityError:
        return _err(f"Profil o kodzie '{body.code}' już istnieje", 409)
    return JSONResponse({"ok": True, "id": cur.lastrowid})


@app.put("/api/profiles/{profile_id}")
async def update_profile(profile_id: int, request: Request):
    if not _is_admin(request):
        return JSONResponse({"ok": False}, status_code=403)
    body, error = await _json_body(request, ProfileBody)
    if error:
        return error
    data = body.model_dump()
    data.pop("sort_order", None)
    data["id"] = profile_id
    try:
        with get_conn() as conn:
            if not _profile_exists(conn, profile_id):
                return _err(f"Profil {profile_id} nie istnieje", 404)
            conn.execute("""
                UPDATE profiles SET
                    code=:code, name=:name, category=:category,
                    width_mm=:width_mm, price_mb=:price_mb, margin_hurt=:margin_hurt,
                    img_url=:img_url, description=:description, shop_url=:shop_url, active=:active
                WHERE id=:id
            """, data)
    except sqlite3.IntegrityError:
        return _err(f"Profil o kodzie '{body.code}' już istnieje", 409)
    return JSONResponse({"ok": True})


@app.delete("/api/profiles/{profile_id}")
async def delete_profile(profile_id: int, request: Request):
    if not _is_admin(request):
        return JSONResponse({"ok": False}, status_code=403)
    with get_conn() as conn:
        if not _profile_exists(conn, profile_id):
            return _err(f"Profil {profile_id} nie istnieje", 404)
        conn.execute("UPDATE profiles SET active=0 WHERE id=?", (profile_id,))
    return JSONResponse({"ok": True})


# ── API admin — ustawienia ────────────────────────────────────────────────────

@app.post("/api/settings")
async def update_settings(request: Request):
    if not _is_admin(request):
        return JSONResponse({"ok": False}, status_code=403)
    try:
        data = await request.json()
    except Exception:
        return _err("Niepoprawny JSON", 400)
    try:
        cleaned = clean_settings(data)
    except ValueError as e:
        return _err(f"Niepoprawne ustawienia – {e}", 422)
    with get_conn() as conn:
        for key, value in cleaned.items():
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (key, value)
            )
    return JSONResponse({"ok": True})


MIN_PASSWORD_LEN = 10


@app.post("/api/set-password")
async def change_password(request: Request, new_password: str = Form(...)):
    """Hasło awaryjne (używane tylko przy ADMIN_PASSWORD_LOGIN=1). Zmiana wylogowuje wszystkie sesje."""
    email = session_email(request.cookies.get(COOKIE_NAME))
    if not email:
        return JSONResponse({"ok": False}, status_code=403)
    if len(new_password.strip()) < MIN_PASSWORD_LEN:
        return _err(f"Hasło musi mieć co najmniej {MIN_PASSWORD_LEN} znaków.", 422)
    set_password(new_password)
    response = RedirectResponse("/admin", status_code=303)
    _set_session_cookie(response, request, create_session(email))  # bieżący admin zostaje zalogowany
    return response


# ── API admin — WooCommerce ────────────────────────────────────────────────────

@app.get("/api/profiles/{profile_id}/wc-links")
async def get_wc_links(profile_id: int, request: Request):
    if not _is_admin(request):
        return JSONResponse({"ok": False}, status_code=403)
    with get_conn() as conn:
        if not _profile_exists(conn, profile_id):
            return _err(f"Profil {profile_id} nie istnieje", 404)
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
    body, error = await _json_body(request, WcLinksBody)
    if error:
        return error
    ids = body.ids
    with get_conn() as conn:
        if not _profile_exists(conn, profile_id):
            return _err(f"Profil {profile_id} nie istnieje", 404)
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
    if not 0 < profile_id <= MAX_DB_ID:
        return _err("Profil nie istnieje", 404)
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

LOGIN_BLOCKED_MSG = "Za dużo nieudanych prób. Spróbuj ponownie za 15 minut."
GOOGLE_DENIED_MSG = "To konto Google nie ma dostępu do panelu."


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _set_session_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(COOKIE_NAME, token, httponly=True, max_age=SESSION_TTL_S,
                        samesite="Lax", secure=config.cookie_secure(request), path="/")


def _login_page(request: Request, error: str = "", status_code: int = 200):
    return templates.TemplateResponse(request, "admin/login.html", {
        "error": error,
        "firebase_config": config.firebase_web_config(),
        "password_login": config.password_login_enabled(),
    }, status_code=status_code)


@app.get("/admin/login", response_class=HTMLResponse)
async def admin_login(request: Request):
    if _is_admin(request):
        return RedirectResponse("/admin", status_code=303)
    return _login_page(request)


@app.post("/admin/login")
async def admin_login_post(request: Request, password: str = Form(...)):
    """Awaryjne logowanie hasłem – działa tylko przy ADMIN_PASSWORD_LOGIN=1 (decyzja #014)."""
    if not config.password_login_enabled():
        return _login_page(request, "Logowanie hasłem jest wyłączone – zaloguj się kontem Google.", 403)
    ip = _client_ip(request)
    if login_blocked(ip):
        return _login_page(request, LOGIN_BLOCKED_MSG, 429)
    if not verify_password(password):
        register_failed_login(ip)
        return _login_page(request, "Nieprawidłowe hasło")
    clear_failed_logins(ip)
    response = RedirectResponse("/admin", status_code=303)
    _set_session_cookie(response, request, create_session(PASSWORD_LOGIN_EMAIL))
    return response


@app.post("/admin/session")
async def admin_google_session(request: Request):
    """ID token Firebase (Google) → sprawdzenie podpisu i listy kont → sesja w ciasteczku."""
    ip = _client_ip(request)
    if login_blocked(ip):
        return _err(LOGIN_BLOCKED_MSG, 429)
    try:
        data = await request.json()
        id_token = data.get("id_token") if isinstance(data, dict) else None
    except Exception:
        return _err("Niepoprawny JSON", 400)
    try:
        info = verify_token(id_token, config.firebase_project_id())
    except NotConfigured:
        return _err("Logowanie Google nie jest skonfigurowane na serwerze (.env).", 503)
    except TokenError as exc:
        register_failed_login(ip)
        print(f"[AUTH] token Google odrzucony: {exc}")  # powód do logu serwera (bez samego tokenu)
        return _err("Logowanie Google nie powiodło się – spróbuj ponownie.", 401)
    if info.sign_in_provider != "google.com" or not info.email_verified:
        register_failed_login(ip)
        return _err("Dozwolone jest tylko zweryfikowane konto Google.", 403)
    if info.email not in config.admin_emails():
        register_failed_login(ip)
        print(f"[AUTH] odmowa logowania Google: {info.email}")
        return _err(GOOGLE_DENIED_MSG, 403)
    clear_failed_logins(ip)
    response = JSONResponse({"ok": True, "redirect": "/admin"})
    _set_session_cookie(response, request, create_session(info.email))
    return response


@app.get("/admin/logout")
async def admin_logout(request: Request):
    delete_session(request.cookies.get(COOKIE_NAME))  # sesja unieważniona także na serwerze
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(COOKIE_NAME, path="/")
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
        "admin_email": session_email(request.cookies.get(COOKIE_NAME)),
        "password_login": config.password_login_enabled(),
    })
