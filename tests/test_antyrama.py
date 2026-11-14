"""
Testy formuły antyram (api/calc.py): koszt = pole·(wypełnienie + tył) + spinki + zaczepy,
jedna marża na wypełnienie (margin_ant_*), bez PP, bez robocizny, bez marż per format.
"""
import pytest

from api.calc import FORMATS_CONFIG, calculate_all, calculate_price

FRONTS = ("szklo", "szklo_ar", "pleksa", "pleksa_ar")

# ceny z przykładu kontrolnego
SETTINGS = {
    "glass_price_m2": 24, "plexsa_price_m2": 13,
    "glass_ar_price_m2": 46, "plexsa_ar_price_m2": 24,
    "back_price_m2": 13, "pp_price_m2": 18,
    "clip_price": 0.12, "hook_price": 0.07,
    "alu_kit_price": 3.5,
    "labor_small": 2.5, "labor_medium": 4, "labor_large": 6.5,
    "vat": 23,
    "margin_ant_szklo": 50, "margin_ant_szklo_ar": 50,
    "margin_ant_pleksa": 50, "margin_ant_pleksa_ar": 50,
}

PROFILE = {"width_mm": 30, "price_mb": 10, "margin_hurt": 40}


def _anty(fmt, front, settings=SETTINGS, **kw):
    return calculate_price(
        format_name=fmt, profile=PROFILE, settings=settings, category="antyrama",
        front_type=front, with_pp=kw.pop("with_pp", False),
        labor_override=kw.pop("labor_override", None), **kw,
    )


def test_control_example_50x60_szklo():
    # 50x60: pole 0.30 m², 14 spinek, 2 zaczepy
    #   szkło 0.30·24 = 7.20, tył 0.30·13 = 3.90, spinki 14·0.12 = 1.68, zaczepy 2·0.07 = 0.14
    #   koszt = 12.92 → netto = 12.92 / 0.5 = 25.84 → brutto = 25.84·1.23 = 31.78
    # (w zleceniu podano 12.32 / 24.64 / 30.31 — to o 0.60 zł mniej niż wynika z formuły
    #  i podanych ilości spinek/zaczepów; test pilnuje formuły)
    assert FORMATS_CONFIG["50x60"][4:] == (14, 2)
    r = _anty("50x60", "szklo")
    assert r["material"] == pytest.approx(12.92)
    assert r["net"] == pytest.approx(25.84)
    assert r["gross"] == pytest.approx(31.78)
    assert r["labor"] == 0
    assert r["margin"] == pytest.approx(50.0)


def test_ar_more_expensive_than_plain_for_every_format():
    for fmt in FORMATS_CONFIG:
        assert _anty(fmt, "szklo_ar")["gross"] > _anty(fmt, "szklo")["gross"], fmt
        assert _anty(fmt, "pleksa_ar")["gross"] > _anty(fmt, "pleksa")["gross"], fmt


@pytest.mark.parametrize("changed", FRONTS)
def test_margin_change_affects_only_its_front(changed):
    key = {"szklo": "margin_ant_szklo", "szklo_ar": "margin_ant_szklo_ar",
           "pleksa": "margin_ant_pleksa", "pleksa_ar": "margin_ant_pleksa_ar"}[changed]
    changed_settings = {**SETTINGS, key: 30}
    for front in FRONTS:
        before = _anty("30x40", front)["net"]
        after = _anty("30x40", front, settings=changed_settings)["net"]
        if front == changed:
            assert after < before
        else:
            assert after == before


def test_per_format_override_does_not_affect_antyrama():
    plain = calculate_all(profile=PROFILE, settings=SETTINGS, category="antyrama",
                          front_type="szklo", with_pp=False, margin_exceptions={})
    overridden = calculate_all(
        profile=PROFILE, settings=SETTINGS, category="antyrama", front_type="szklo",
        with_pp=False,
        margin_exceptions={"wholesale__30x40": {"margin": 80, "labor": 5},
                           "wholesale__50x60": {"margin": 10}},
    )
    assert plain == overridden
    # bezpośrednie wywołanie (ścieżka wc_sync) też ignoruje override
    assert _anty("30x40", "szklo", margin_override=80, labor_override=5) == _anty("30x40", "szklo")


def test_antyrama_ignores_profile_margin_and_pp():
    base = _anty("40x50", "pleksa")
    assert calculate_price(
        format_name="40x50", profile={**PROFILE, "margin_hurt": 90}, settings=SETTINGS,
        category="antyrama", front_type="pleksa", with_pp=True, labor_override=None,
    ) == base


def test_antyrama_missing_margin_setting_defaults_to_50():
    settings = {k: v for k, v in SETTINGS.items() if not k.startswith("margin_ant_")}
    assert _anty("30x40", "szklo", settings=settings) == _anty("30x40", "szklo")


# Wartości policzone kodem sprzed zmiany (commit be30232) — inne kategorie bez zmian.
@pytest.mark.parametrize("category,front,pp,fmt,net,gross", [
    ("drewno",  "szklo",     False, "30x40",   39.90,  49.07),
    ("drewno",  "pleksa_ar", True,  "10x15",   16.12,  19.82),
    ("plastik", "szklo_ar",  False, "50x70",   79.19,  97.40),
    ("alu",     "pleksa",    True,  "70x100", 117.46, 144.48),
    ("alu",     "sama_rama", False, "21x29.7", 29.27,  36.01),
])
def test_other_categories_unchanged(category, front, pp, fmt, net, gross):
    r = calculate_price(format_name=fmt, profile=PROFILE, settings=SETTINGS,
                        category=category, front_type=front, with_pp=pp, labor_override=None)
    assert r["net"] == pytest.approx(net)
    assert r["gross"] == pytest.approx(gross)
