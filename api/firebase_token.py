"""Weryfikacja ID tokenu Firebase bez klucza konta serwisowego.

Na podstawie C:\\Claude\\szablony\\firebase-google-login i AUTO_MANAGER (app/firebase_token.py).
Serwer zna tylko FIREBASE_PROJECT_ID i publiczne certyfikaty Google – nie ma żadnych uprawnień
w projekcie Firebase. google-auth==2.38.0 działa na czystym Pythonie (pakiet rsa), więc na FreeBSD
(mydevil) nie trzeba kompilować cryptography.
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass

import httpx
from google.auth import exceptions as google_exceptions
from google.auth import jwt

CERTS_URL = "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com"
CLOCK_SKEW_S = 10


def _tls_verify():
    """Na Windows z antywirusem (AVG/Avast podmienia certyfikaty HTTPS) Python nie ufa jego CA –
    wtedy truststore (magazyn certyfikatów systemu). Pakiet jest tylko w requirements-dev; na serwerze
    (FreeBSD) go nie ma i zostaje zwykła weryfikacja certifi. Tylko dla pobierania certyfikatów Google."""
    try:
        import ssl
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        return True


class TokenError(Exception):
    """Token nieprawidłowy, wygasły albo wystawiony dla innego projektu → 401."""


class NotConfigured(Exception):
    """Serwer nie ma FIREBASE_PROJECT_ID → 503 (błąd wdrożenia, nie użytkownika)."""


@dataclass(frozen=True)
class TokenData:
    uid: str
    email: str
    email_verified: bool
    sign_in_provider: str | None
    name: str


class _CertCache:
    """Certyfikaty Google zmieniają się rzadko; trzymamy je tyle, ile każe Cache-Control."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._certs: dict[str, str] = {}
        self._valid_until = 0.0

    def get(self) -> dict[str, str]:
        with self._lock:
            if self._certs and time.monotonic() < self._valid_until:
                return self._certs
            response = httpx.get(CERTS_URL, timeout=10, verify=_tls_verify())
            response.raise_for_status()
            match = re.search(r"max-age=(\d+)", response.headers.get("Cache-Control", ""))
            self._certs = response.json()
            self._valid_until = time.monotonic() + (int(match.group(1)) if match else 3600)
            return self._certs


_cert_cache = _CertCache()


def verify_token(token: str, project_id: str, certs: dict[str, str] | None = None) -> TokenData:
    if not project_id:
        raise NotConfigured("Brak FIREBASE_PROJECT_ID w konfiguracji serwera")
    if not isinstance(token, str) or not token or len(token) > 8192:
        raise TokenError("Brak tokenu")
    if certs is None:
        try:
            certs = _cert_cache.get()
        except httpx.HTTPError as exc:
            raise TokenError(f"Nie udało się pobrać certyfikatów Google: {type(exc).__name__}: {str(exc)[:150]}") from exc
    try:
        # Sprawdza podpis (po kid), exp, iat i aud == project_id.
        data = jwt.decode(token, certs=certs, audience=project_id, clock_skew_in_seconds=CLOCK_SKEW_S)
    except (ValueError, google_exceptions.GoogleAuthError) as exc:
        raise TokenError(f"Nieprawidłowy token: {str(exc)[:120]}") from exc

    if data.get("iss") != f"https://securetoken.google.com/{project_id}":
        raise TokenError("Token wystawiony przez inny projekt")
    uid = data.get("sub")
    if not isinstance(uid, str) or not uid:
        raise TokenError("Token bez identyfikatora użytkownika")
    email = data.get("email")
    if not isinstance(email, str) or not email:
        raise TokenError("Token bez adresu e-mail")
    name = data.get("name")
    return TokenData(
        uid=uid,
        email=email.strip().lower(),
        email_verified=data.get("email_verified") is True,
        sign_in_provider=(data.get("firebase") or {}).get("sign_in_provider"),
        name=name.strip()[:100] if isinstance(name, str) else "",
    )
