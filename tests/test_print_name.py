"""
Nazwa pliku PDF wydruku wyceny (api/index.py: slugify, print_name).
"""
import pytest

from api.index import print_name, slugify


@pytest.mark.parametrize("text,expected", [
    ("A123", "a123"),
    ("Zażółć gęślą jaźń", "zazolc_gesla_jazn"),
    ("ŁĄCKA Ś-1/2", "lacka_s_1_2"),
    ("  dąb  (złoty)  ", "dab_zloty"),
    ("x__y--z", "x_y_z"),
])
def test_slugify(text, expected):
    assert slugify(text) == expected


@pytest.mark.parametrize("front,expected", [
    ("szklo", "antyrama_szklo"),
    ("szklo_ar", "antyrama_szklo_antyreflex"),
    ("pleksa", "antyrama_pleksa"),
    ("pleksa_ar", "antyrama_pleksa_antyreflex"),
    ("sama_rama", "antyrama_sama_rama"),
])
def test_print_name_antyrama(front, expected):
    assert print_name("antyrama", front, {"code": "ANTYRAMA"}) == expected


@pytest.mark.parametrize("category,code,expected", [
    ("drewno", "A123", "drewno_a123"),
    ("plastik", "PL 45/ł", "plastik_pl_45_l"),
    ("alu", "Ż-7", "alu_z_7"),
])
def test_print_name_listwa(category, code, expected):
    assert print_name(category, "szklo", {"code": code}) == expected
