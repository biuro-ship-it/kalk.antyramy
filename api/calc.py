"""
Logika obliczania cen ramek.
Każdy element materiałowy ma własną marżę ustawianą globalnie.
Marża listwy pochodzi z profilu (margin_hurt).
Antyramy mają osobną, prostą formułę: jedna marża na wypełnienie (margin_ant_*).
"""
import math
from typing import Optional

FORMATS_CONFIG: dict = {
    "10x15":  (10, 15,   "small",  "small",  4, 0),
    "13x18":  (13, 18,   "small",  "small",  4, 0),
    "15x21":  (15, 21,   "medium", "medium", 4, 0),
    "18x24":  (18, 24,   "medium", "medium", 4, 0),
    "20x30":    (20,   30,   "large",  "medium", 4, 0),
    "21x29.7":  (21,   29.7, "large",  "medium", 4, 0),
    "24x30":    (24,   30,   "large",  "large",  4, 0),
    "25x38":    (25,   38,   "large",  "large",  6, 1),
    "30x40":    (30,   40,   "large",  "large",  6, 1),
    "29.7x42":  (29.7, 42,   "large",  "large",  6, 1),
    "30x45":    (30,   45,   None,     "large",  6, 1),
    "40x50":  (40, 50,   None,     "large",  12, 2),
    "40x60":  (40, 60,   None,     "large",  12, 2),
    "50x60":  (50, 60,   None,     "large",  14, 2),
    "50x70":  (50, 70,   None,     "large",  14, 2),
    "60x80":  (60, 80,   None,     "large",  14, 2),
    "70x100": (70, 100,  None,     "large",  14, 3),
}

LABOR_KEY = {"small": "labor_small", "medium": "labor_medium", "large": "labor_large"}

# Jedno źródło prawdy o rodzajach wypełnienia: klucze cen zakupu i marż w settings,
# etykieta dla formularza, kod wirtualnego profilu antyramy oraz marża antyramy (ant_margin_key).
FRONT_TYPES: dict = {
    "szklo":     {"label": "Szkło",             "price_key": "glass_price_m2",
                  "margin_key": "margin_glass",     "margin_default": 30,
                  "antyrama_code": "ANTYRAMA_GLASS",    "ant_margin_key": "margin_ant_szklo"},
    "szklo_ar":  {"label": "Szkło antyrefleks", "price_key": "glass_ar_price_m2",
                  "margin_key": "margin_glass_ar",  "margin_default": 30,
                  "antyrama_code": "ANTYRAMA_GLASS_AR", "ant_margin_key": "margin_ant_szklo_ar"},
    "pleksa":    {"label": "Pleksa",            "price_key": "plexsa_price_m2",
                  "margin_key": "margin_plexsa",    "margin_default": 45,
                  "antyrama_code": "ANTYRAMA_PLEXA",    "ant_margin_key": "margin_ant_pleksa"},
    "pleksa_ar": {"label": "Plexi antyrefleks", "price_key": "plexsa_ar_price_m2",
                  "margin_key": "margin_plexsa_ar", "margin_default": 45,
                  "antyrama_code": "ANTYRAMA_PLEXA_AR", "ant_margin_key": "margin_ant_pleksa_ar"},
    "sama_rama": {"label": "Sama rama",         "price_key": None,
                  "margin_key": None,               "margin_default": 0,
                  "antyrama_code": "ANTYRAMA_GLASS",    "ant_margin_key": None},
}

ANT_MARGIN_DEFAULT = 50

DEFAULT_FRONT = "szklo"


def front_spec(front_type: str) -> dict:
    """Opis wypełnienia — nieznana wartość zachowuje się jak zwykłe szkło."""
    return FRONT_TYPES.get(front_type, FRONT_TYPES[DEFAULT_FRONT])


def _to_finite(value) -> Optional[float]:
    """Liczba skończona albo None (pusty, tekst, NaN, inf). Przecinek dziesiętny OK."""
    if value is None or value == "":
        return None
    try:
        f = float(str(value).replace(",", ".")) if isinstance(value, str) else float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return f if math.isfinite(f) else None


def _num(settings: dict, key: str, default: float) -> float:
    """Bezpieczna konwersja ustawienia na float — pusty/niepoprawny/NaN/inf → default."""
    f = _to_finite(settings.get(key, default))
    return float(default) if f is None else f


def _pnum(profile: dict, key: str, default: float) -> float:
    """Pole profilu jako liczba; brak, 0, tekst, NaN → default (zachowuje dawne `or default`)."""
    f = _to_finite(profile.get(key))
    return float(default) if not f else f


def _apply_margin(cost: float, margin_pct: float) -> float:
    """Przelicza koszt zakupu na cenę sprzedaży z marżą (ograniczoną do <100%)."""
    margin_pct = min(margin_pct, 99.0)  # marża >=100% zaniżyłaby cenę do kosztu
    div = 1 - margin_pct / 100
    return cost / div if div > 0 else cost


def calculate_price(
    *,
    format_name: str,
    profile: dict,
    settings: dict,
    category: str,
    front_type: str,
    with_pp: bool,
    labor_override: Optional[float],
    margin_override: Optional[float] = None,
    mode: str = "wholesale",
) -> dict:
    if format_name not in FORMATS_CONFIG:
        return {}

    w, h, s_cat, p_cat, clip_count, hook_count = FORMATS_CONFIG[format_name]

    # wyjątki per format z bazy: tekst / NaN / inf → brak wyjątku (zamiast 500)
    margin_override = _to_finite(margin_override)
    labor_override  = _to_finite(labor_override)

    s_width      = _pnum(profile, "width_mm", 0)
    odpad        = 8  # stałe 8 cm odpadu na narożniki

    # długość listwy w metrach: 2*(wys+dł) + 8*szer_listwy_cm
    len_m   = (2 * (w + h) + odpad * s_width / 10) / 100
    area_m2 = (w * h) / 10000

    is_antyrama  = category == "antyrama"
    is_alu       = category == "alu"
    is_sama_rama = front_type == "sama_rama"
    front        = front_spec(front_type)

    # Antyrama bez wypełnienia nie ma wyceny (dawała 0,00 zł) — decyzja B (#010):
    # brak ceny, więc ani strona, ani sync do WooCommerce jej nie pokażą/wyślą.
    if is_antyrama and is_sama_rama:
        return {}

    # ── ceny zakupu ──────────────────────────────────────────────────
    front_cost  = _num(settings, front["price_key"], 0) if front["price_key"] else 0.0
    back_cost   = _num(settings, "back_price_m2", 0)
    clip_cost   = _num(settings, "clip_price", 0)
    hook_cost   = _num(settings, "hook_price", 0)
    alu_kit_c   = _num(settings, "alu_kit_price", 0)
    pp_cost     = _num(settings, "pp_price_m2", 0)
    mb_cost     = _pnum(profile, "price_mb", 0)
    vat         = _num(settings, "vat", 23)

    # ── antyrama z wypełnieniem: prosta formuła, jedna marża na wypełnienie ──
    # koszt = pole·(wypełnienie + tył) + spinki + zaczepy; bez PP, bez robocizny.
    # Marże per format (margin_override, labor_override) i margin_hurt nie działają.
    if is_antyrama and not is_sama_rama:
        material_cost = (area_m2 * (front_cost + back_cost)
                         + clip_count * clip_cost + hook_count * hook_cost)
        margin = _num(settings, front["ant_margin_key"], ANT_MARGIN_DEFAULT)
        net = _apply_margin(material_cost, margin)
        gross = net * (1 + vat / 100)
        effective_margin = (1 - material_cost / net) * 100 if net > 0 else 0.0
        return {
            "format":   format_name,
            "net":      round(net, 2),
            "gross":    round(gross, 2),
            "material": round(material_cost, 2),
            "labor":    0.0,
            "profit":   round(net - material_cost, 2),
            "margin":   round(effective_margin, 1),
            "vat":      vat,
        }

    # ── marże per element ────────────────────────────────────────────
    margin_front  = (_num(settings, front["margin_key"], front["margin_default"])
                     if front["margin_key"] else 0.0)
    margin_back   = _num(settings, "margin_back", 20)
    margin_pp     = _num(settings, "margin_pp", 30)
    margin_frame  = _pnum(profile, "margin_hurt", 40)   # marża listwy z profilu (0/brak → 40, jak dotąd)
    margin_alu    = _num(settings, "margin_alu_kit", 20)
    margin_clips  = _num(settings, "margin_clips", 20)

    # ── składniki materiałowe: (koszt_zakupu, marża_domyślna_elementu) ──
    components = []
    if not is_sama_rama:
        components.append((area_m2 * front_cost, margin_front))
        components.append((area_m2 * back_cost,  margin_back))
    if is_antyrama:
        if not is_sama_rama:
            components.append((clip_count * clip_cost + hook_count * hook_cost, margin_clips))
    elif is_alu:
        components.append((len_m * mb_cost, margin_frame))
        components.append((alu_kit_c, margin_alu))
    else:
        components.append((len_m * mb_cost, margin_frame))
    if with_pp and not is_sama_rama:
        components.append((area_m2 * pp_cost, margin_pp))

    material_cost = sum(cost for cost, _ in components)

    # ── narzut ───────────────────────────────────────────────────────
    # 1) marża per format (override) = JEDEN narzut na całą pozycję
    # 2) antyrama bez override = pojedyncza marża antyramy (margin_frame)
    # 3) pozostałe = marże per element
    if margin_override is not None:
        net_materials = _apply_margin(material_cost, margin_override)
    elif is_antyrama:
        net_materials = _apply_margin(material_cost, margin_frame)
    else:
        net_materials = sum(_apply_margin(cost, m) for cost, m in components)

    # ── robocizna (bez marży — to koszt usługi) ──────────────────────
    base_labor_key = LABOR_KEY.get(p_cat) if p_cat else None
    base_labor = 0.0 if is_antyrama else _num(settings, base_labor_key or "", 0)
    labor = labor_override if labor_override is not None else base_labor

    net = net_materials + labor
    gross = net * (1 + vat / 100)

    # realny narzut na materiały (do wyświetlenia)
    effective_margin = (1 - material_cost / net_materials) * 100 if net_materials > 0 else 0.0

    return {
        "format":   format_name,
        "net":      round(net, 2),
        "gross":    round(gross, 2),
        "material": round(material_cost, 2),
        "labor":    round(labor, 2),
        "profit":   round(net - material_cost - labor, 2),
        "margin":   round(effective_margin, 1),
        "vat":      vat,
    }


def calculate_all(
    *,
    profile: dict,
    settings: dict,
    category: str,
    front_type: str,
    with_pp: bool,
    margin_exceptions: dict,
    mode: str = "wholesale",
) -> list:
    results = []
    for fmt in FORMATS_CONFIG:
        key = f"{mode}__{fmt}"
        exc = margin_exceptions.get(key, {})
        r = calculate_price(
            format_name=fmt,
            profile=profile,
            settings=settings,
            category=category,
            front_type=front_type,
            with_pp=with_pp,
            labor_override=exc.get("labor"),
            margin_override=exc.get("margin"),
            mode=mode,
        )
        if r:  # pusty wynik = brak wyceny (np. antyrama „sama rama”) — nie pokazujemy karty
            results.append(r)
    return results
