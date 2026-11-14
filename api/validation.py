"""
Walidacja zapisów admina (audyt 2026-11-14, K3 / punkt 1.2 planu naprawy).

Zasada: do bazy trafiają tylko liczby skończone z sensownego zakresu, bo jedna zła
wartość (tekst, pusty, NaN, inf, ujemna) potrafiła trwale wywalić /calculate (500)
albo wysłać do WooCommerce cenę ujemną / 'nan'.

- save-margins, profile, wc-links: modele Pydantic (stały kształt ciała żądania),
- /api/settings: tabela reguł klucz → (min, max), bo to słownik o mieszanych typach.
Walidację wołamy w handlerze PO sprawdzeniu uprawnień (403 przed 422).
"""
import math
import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .calc import FORMATS_CONFIG

MARGIN_MIN, MARGIN_MAX = 0.0, 95.0

# ── URL-e wpisywane przez admina (zdjęcie, link do sklepu) ────────────────────
# Odrzucamy schematy inne niż http(s) (np. javascript:, data:) i znaki, którymi
# da się wyjść z atrybutu HTML / stringu JS. Ścieżki względne (/static/images/…) OK.
_BAD_URL_CHARS = re.compile(r"[\"'<>`\s]")
_SCHEME = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.\-]*):")


def check_url(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if _BAD_URL_CHARS.search(value):
        raise ValueError("adres zawiera niedozwolone znaki (cudzysłów, <, >, spacja)")
    m = _SCHEME.match(value)
    if m and m.group(1).lower() not in ("http", "https"):
        raise ValueError("dozwolone tylko adresy http(s) albo /static/images/…")
    return value


def _strict_float(**kw):
    return Field(allow_inf_nan=False, **kw)


class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class MarginUpdate(_Base):
    mode: Literal["wholesale"] = "wholesale"
    profile_id: int = Field(gt=0)
    format: str
    margin: float = _strict_float(ge=MARGIN_MIN, le=MARGIN_MAX)
    labor: float = _strict_float(ge=0, le=10_000)

    @field_validator("format")
    @classmethod
    def _known_format(cls, v: str) -> str:
        if v not in FORMATS_CONFIG:
            raise ValueError(f"nieznany format '{v}'")
        return v


class SaveMarginsBody(_Base):
    updates: list[MarginUpdate] = []
    profile_id: Optional[int] = Field(default=None, gt=0)
    img_url: str = Field(default="", max_length=500)
    description: str = Field(default="", max_length=5000)
    shop_url: str = Field(default="", max_length=500)

    @field_validator("img_url", "shop_url")
    @classmethod
    def check_urls(cls, v: str) -> str:
        return check_url(v)


class ProfileBody(_Base):
    code: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=200)
    category: Literal["drewno", "plastik", "alu", "antyrama"]
    width_mm: float = _strict_float(ge=0, le=500)
    price_mb: float = _strict_float(ge=0, le=100_000)
    margin_hurt: float = _strict_float(ge=1, le=MARGIN_MAX)
    img_url: str = Field(default="", max_length=500)
    description: str = Field(default="", max_length=5000)
    shop_url: str = Field(default="", max_length=500)
    sort_order: int = Field(default=0, ge=0, le=100_000)
    active: int = Field(default=1, ge=0, le=1)

    @field_validator("img_url", "shop_url")
    @classmethod
    def check_urls(cls, v: str) -> str:
        return check_url(v)


class WcLinksBody(_Base):
    ids: list[int] = Field(default_factory=list, max_length=200)

    @field_validator("ids")
    @classmethod
    def _positive(cls, v: list[int]) -> list[int]:
        if any(i <= 0 or i > 2**31 for i in v):
            raise ValueError("ID produktu WooCommerce musi być dodatnią liczbą całkowitą")
        return v


# ── /api/settings: tabela reguł ───────────────────────────────────────────────

_PRICE = (0.0, 100_000.0)
_MARGIN = (MARGIN_MIN, MARGIN_MAX)
_LABOR = (0.0, 10_000.0)

NUMERIC_SETTINGS: dict[str, tuple[float, float]] = {
    "vat": (0.0, 100.0),
    "glass_price_m2": _PRICE, "plexsa_price_m2": _PRICE,
    "glass_ar_price_m2": _PRICE, "plexsa_ar_price_m2": _PRICE,
    "back_price_m2": _PRICE, "pp_price_m2": _PRICE,
    "hook_price": _PRICE, "clip_price": _PRICE, "alu_kit_price": _PRICE,
    "labor_small": _LABOR, "labor_medium": _LABOR, "labor_large": _LABOR,
    "margin_glass": _MARGIN, "margin_plexsa": _MARGIN,
    "margin_glass_ar": _MARGIN, "margin_plexsa_ar": _MARGIN,
    "margin_back": _MARGIN, "margin_pp": _MARGIN,
    "margin_alu_kit": _MARGIN, "margin_clips": _MARGIN, "margin_antyrama": _MARGIN,
    "margin_ant_szklo": _MARGIN, "margin_ant_szklo_ar": _MARGIN,
    "margin_ant_pleksa": _MARGIN, "margin_ant_pleksa_ar": _MARGIN,
}

TEXT_SETTINGS = ("wc_url", "wc_key", "wc_secret", "wc_attr_format", "wc_attr_material", "wc_price_type")


def clean_settings(data) -> dict[str, str]:
    """Zwraca {klucz: wartość do zapisu}. Puste wartości pomija (zostaje poprzednia).
    Rzuca ValueError z polskim opisem wszystkich błędów naraz."""
    if not isinstance(data, dict):
        raise ValueError("oczekiwano obiektu klucz → wartość")
    out: dict[str, str] = {}
    errors: list[str] = []
    for key, value in data.items():
        if value is None or str(value).strip() == "":
            continue  # pustych pól nie zapisujemy — zostaje poprzednia wartość
        raw = str(value).strip()
        if key in NUMERIC_SETTINGS:
            lo, hi = NUMERIC_SETTINGS[key]
            try:
                num = float(raw.replace(",", "."))
            except ValueError:
                errors.append(f"{key}: '{raw}' to nie liczba")
                continue
            if not math.isfinite(num) or not (lo <= num <= hi):
                errors.append(f"{key}: wartość spoza zakresu {lo:g}–{hi:g}")
                continue
            out[key] = raw.replace(",", ".")
        elif key in TEXT_SETTINGS:
            if len(raw) > 500:
                errors.append(f"{key}: za długie")
            elif key == "wc_url" and not raw.lower().startswith("https://"):
                errors.append("wc_url: adres sklepu musi zaczynać się od https://")
            elif key == "wc_price_type" and raw not in ("net", "gross"):
                errors.append("wc_price_type: dozwolone 'net' albo 'gross'")
            elif key in ("wc_key", "wc_secret") and re.search(r"\s", raw):
                errors.append(f"{key}: klucz nie może zawierać spacji")
            else:
                out[key] = raw
        else:
            errors.append(f"{key}: nieznane ustawienie")
    if errors:
        raise ValueError("; ".join(errors))
    return out


def format_validation_error(e: ValidationError) -> str:
    """Krótki, czytelny opis błędów Pydantic (pole: problem)."""
    parts = []
    for err in e.errors():
        loc = ".".join(str(x) for x in err.get("loc", ()))
        msg = err.get("msg", "niepoprawna wartość")
        if msg.startswith("Value error, "):
            msg = msg[len("Value error, "):]
        parts.append(f"{loc}: {msg}" if loc else msg)
    return "Niepoprawne dane – " + "; ".join(parts)
