"""
Logowanie Google (Firebase) do panelu admina – decyzja #014.
Tokeny w testach są prawdziwie podpisane własnym kluczem RSA (cryptography tylko w testach).
"""
import datetime
import time

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient
from google.auth import crypt, jwt

import api.index as index
from api import auth
from api.auth import set_password
from api.database import get_conn
from api.firebase_token import NotConfigured, TokenData, TokenError, verify_token
from api.index import app

PROJECT = "test-proj"


# ── klucz i certyfikat testowy ────────────────────────────────────────────────

@pytest.fixture(scope="module")
def signer_and_certs():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=1)).sign(key, hashes.SHA256()))
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    signer = crypt.RSASigner.from_string(pem, key_id="k1")
    return signer, {"k1": cert.public_bytes(serialization.Encoding.PEM).decode()}


def _token(signer, **over):
    t = int(time.time())
    claims = {"iss": f"https://securetoken.google.com/{PROJECT}", "aud": PROJECT, "sub": "uid-1",
              "iat": t, "exp": t + 600, "email": "Admin@Test.pl", "email_verified": True,
              "firebase": {"sign_in_provider": "google.com"}, "name": "Admin"}
    claims.update(over)
    return jwt.encode(signer, claims).decode()


# ── weryfikacja tokenu ────────────────────────────────────────────────────────

def test_verify_token_poprawny(signer_and_certs):
    signer, certs = signer_and_certs
    info = verify_token(_token(signer), PROJECT, certs=certs)
    assert info.email == "admin@test.pl" and info.email_verified and info.sign_in_provider == "google.com"


@pytest.mark.parametrize("over", [
    {"aud": "inny-projekt"},
    {"iss": "https://securetoken.google.com/inny"},
    {"exp": int(time.time()) - 3600, "iat": int(time.time()) - 7200},
    {"email": ""},
    {"sub": ""},
])
def test_verify_token_odrzuca(signer_and_certs, over):
    signer, certs = signer_and_certs
    with pytest.raises(TokenError):
        verify_token(_token(signer, **over), PROJECT, certs=certs)


def test_verify_token_zly_podpis(signer_and_certs):
    signer, certs = signer_and_certs
    tok = _token(signer)
    head, body, sig = tok.split(".")
    with pytest.raises(TokenError):
        verify_token(f"{head}.{body}.{sig[::-1]}", PROJECT, certs=certs)


def test_verify_token_bez_projektu():
    with pytest.raises(NotConfigured):
        verify_token("x", "")


# ── /admin/session ────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _czysto():
    with get_conn() as conn:
        conn.execute("DELETE FROM login_attempts")
        conn.execute("DELETE FROM admin_sessions")
    yield
    with get_conn() as conn:
        conn.execute("DELETE FROM login_attempts")


@pytest.fixture
def google(monkeypatch, signer_and_certs):
    """Podmienia pobieranie certyfikatów Google na testowe (prawdziwa weryfikacja podpisu)."""
    _, certs = signer_and_certs
    monkeypatch.setattr(index, "verify_token",
                        lambda token, project_id: verify_token(token, project_id, certs=certs))
    return signer_and_certs[0]


def _login(client, signer, **over):
    return client.post("/admin/session", json={"id_token": _token(signer, **over)})


def test_google_logowanie_ok(google):
    c = TestClient(app)
    r = _login(c, google)
    assert r.status_code == 200 and r.json()["redirect"] == "/admin"
    assert "httponly" in r.headers["set-cookie"].lower()
    panel = c.get("/admin", follow_redirects=False)
    assert panel.status_code == 200
    assert "admin@test.pl" in panel.text


def test_token_sesji_nie_jest_jawnie_w_bazie(google):
    c = TestClient(app)
    _login(c, google)
    token = c.cookies.get("kalk_admin")
    with get_conn() as conn:
        rows = [tuple(r) for r in conn.execute("SELECT token_hash, email FROM admin_sessions")]
    assert rows and all(token not in row for row in rows)


@pytest.mark.parametrize("over,kod", [
    ({"email": "obcy@gmail.com"}, 403),
    ({"email_verified": False}, 403),
    ({"firebase": {"sign_in_provider": "password"}}, 403),
    ({"aud": "inny"}, 401),
])
def test_google_odmowa(google, over, kod):
    c = TestClient(app)
    r = _login(c, google, **over)
    assert r.status_code == kod
    assert "kalk_admin" not in r.headers.get("set-cookie", "")
    assert c.get("/admin", follow_redirects=False).status_code == 303


def test_google_limit_prob(google):
    c = TestClient(app)
    for _ in range(auth.LOGIN_MAX_PER_IP):
        assert _login(c, google, email="obcy@gmail.com").status_code == 403
    assert _login(c, google).status_code == 429  # nawet dobre konto czeka 15 min


def test_google_niekonfigurowane_503(google, monkeypatch):
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "")
    r = _login(TestClient(app), google)
    assert r.status_code == 503


def test_google_zly_json_400():
    r = TestClient(app).post("/admin/session", content=b"{", headers={"Content-Type": "application/json"})
    assert r.status_code == 400


def test_wylogowanie_uniewaznia_sesje_na_serwerze(google):
    c = TestClient(app)
    _login(c, google)
    token = c.cookies.get("kalk_admin")
    c.get("/admin/logout")
    stary = TestClient(app, cookies={"kalk_admin": token})
    assert stary.get("/admin", follow_redirects=False).status_code == 303


def test_konto_zdjete_z_listy_traci_dostep(google, monkeypatch):
    c = TestClient(app)
    _login(c, google)
    monkeypatch.setenv("ADMIN_EMAILS", "drugi@test.pl")
    assert c.get("/admin", follow_redirects=False).status_code == 303


def test_sesja_wygasa(google):
    c = TestClient(app)
    _login(c, google)
    with get_conn() as conn:
        conn.execute("UPDATE admin_sessions SET expires = ?", (time.time() - 1,))
    assert c.get("/admin", follow_redirects=False).status_code == 303


def test_ciasteczko_secure(google, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "1")
    assert "secure" in _login(TestClient(app), google).headers["set-cookie"].lower()
    monkeypatch.setenv("COOKIE_SECURE", "")
    r = TestClient(app).post("/admin/session", json={"id_token": _token(google)},
                             headers={"X-Forwarded-Proto": "https"})
    assert "secure" in r.headers["set-cookie"].lower()


# ── strona logowania i hasło awaryjne ─────────────────────────────────────────

def test_strona_logowania_pokazuje_google():
    r = TestClient(app).get("/admin/login")
    assert "data-google-login" in r.text and "firebase-auth.js" in r.text
    assert '"projectId": "test-proj"' in r.text


def test_strona_logowania_bez_konfiguracji(monkeypatch):
    monkeypatch.setenv("FIREBASE_API_KEY", "")
    r = TestClient(app).get("/admin/login")
    assert "data-google-login" not in r.text and "nie jest skonfigurowane" in r.text


def test_haslo_wylaczone(monkeypatch):
    set_password("haslo-awaryjne-123")
    monkeypatch.setenv("ADMIN_PASSWORD_LOGIN", "0")
    c = TestClient(app)
    assert 'name="password"' not in c.get("/admin/login").text
    r = c.post("/admin/login", data={"password": "haslo-awaryjne-123"}, follow_redirects=False)
    assert r.status_code == 403 and "kalk_admin" not in r.headers.get("set-cookie", "")


def test_sesja_z_hasla_przestaje_dzialac_po_wylaczeniu(monkeypatch):
    set_password("haslo-awaryjne-123")
    c = TestClient(app)
    c.post("/admin/login", data={"password": "haslo-awaryjne-123"})
    assert c.get("/admin", follow_redirects=False).status_code == 200
    monkeypatch.setenv("ADMIN_PASSWORD_LOGIN", "0")
    assert c.get("/admin", follow_redirects=False).status_code == 303


def test_zmiana_hasla_min_10_i_wylogowanie_innych(google):
    admin = TestClient(app)
    _login(admin, google)
    inny = TestClient(app)
    _login(inny, google, email="drugi@test.pl")
    assert admin.post("/api/set-password", data={"new_password": "krotkie"}).status_code == 422
    r = admin.post("/api/set-password", data={"new_password": "dlugie-haslo-123"}, follow_redirects=False)
    assert r.status_code == 303
    assert admin.get("/admin", follow_redirects=False).status_code == 200   # bieżący zostaje
    assert inny.get("/admin", follow_redirects=False).status_code == 303    # pozostali wylogowani
