"""
Synchronizacja cen z WooCommerce (b2b.antyramy.eu).
Obsługuje dwa typy produktów:
- variable: aktualizuje warianty przez /variations/batch
- simple:   aktualizuje cenę bezpośrednio przez PATCH /products/{id}
"""
import math

import httpx
from .calc import calculate_price, FORMATS_CONFIG
from .database import get_conn

# Mapowanie atrybutu formatu z WooCommerce → klucz formatu w kalk
# WC używa polskich przecinków w liczbach dziesiętnych (21x29,7), kalk ma klucz "21x29.7".
# Sklep nie ma formatów 20x30 i 40x50+ (decyzja A, #010) — ich brak tu nie jest błędem;
# warianty bez mapowania trafiają do „skipped” i panel je pokazuje.
WC_FORMAT_MAP: dict[str, str] = {
    "10x15":    "10x15",
    "13x18":    "13x18",
    "15x21":    "15x21",
    "18x24":    "18x24",
    "21x29,7":  "21x29.7",
    "24x30":    "24x30",
    "25x38":    "25x38",
    "29,7x42":  "29.7x42",
    "30x40":    "30x40",
    "30x45":    "30x45",
}

# Mapowanie wartości atrybutu materiału z WooCommerce → front_type w kalk.
# Klucze małymi literami — porównanie idzie przez _map_material().
WC_MATERIAL_MAP: dict[str, str] = {
    "szkło":  "szklo",
    "plexa":  "pleksa",
    "pleksa": "pleksa",
    "szklo":  "szklo",
    # antyrefleks — warianty pisowni spotykane w sklepie
    "szkło antyrefleks":  "szklo_ar",
    "szklo antyrefleks":  "szklo_ar",
    "antyrefleks":        "szklo_ar",
    "szkło ar":           "szklo_ar",
    "plexa antyrefleks":  "pleksa_ar",
    "pleksa antyrefleks": "pleksa_ar",
    "plexi antyrefleks":  "pleksa_ar",
    "plexa ar":           "pleksa_ar",
}


def _map_material(mat_val: str | None) -> tuple[str, bool]:
    """Wartość atrybutu z WC → (front_type, czy_rozpoznano).

    Brak atrybutu traktujemy jako szkło (tak było od zawsze). Atrybut ustawiony,
    ale nieznany, też wycenia się jak szkło — zwracamy jednak False, żeby wynik
    synchronizacji mógł o tym ostrzec zamiast po cichu zaniżyć cenę.
    """
    if not mat_val:
        return "szklo", True
    key = mat_val.strip().lower()
    if key in WC_MATERIAL_MAP:
        return WC_MATERIAL_MAP[key], True
    return "szklo", False


def _price_to_send(price_data: dict, price_key: str) -> tuple[str | None, str]:
    """Cena do WooCommerce albo (None, powód). Wysyłamy tylko liczby skończone > 0
    (audyt 2026-11-14, punkt 1.3) — nigdy 0, ujemnej, NaN ani inf."""
    if not price_data:
        return None, "brak wyceny"
    value = price_data.get(price_key)
    if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        return None, f"niepoprawna cena {value!r}"
    return str(round(value, 2)), ""


def _get_wc_links(profile_id: int) -> list[int]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT wc_product_id FROM wc_links WHERE profile_id=? ORDER BY wc_product_id",
            (profile_id,)
        ).fetchall()
    return [r["wc_product_id"] for r in rows]


def _get_margin_exceptions(profile_id: int) -> dict:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT mode, format, margin, labor FROM format_margins WHERE profile_id=? AND mode='wholesale'",
            (profile_id,)
        ).fetchall()
    return {f"wholesale__{r['format']}": {"margin": r["margin"], "labor": r["labor"]} for r in rows}


def _read_attrs(attrs: list, attr_fmt: str, attr_mat: str) -> tuple[str | None, str | None]:
    """Wyciąga wartości formatu i materiału z listy atrybutów WooCommerce."""
    fmt_val = mat_val = None
    for attr in attrs:
        name = attr.get("name", "").lower()
        if name == attr_fmt:
            options = attr.get("options") or attr.get("option")
            if isinstance(options, list):
                fmt_val = options[0].strip() if options else None
            elif isinstance(options, str):
                fmt_val = options.strip()
        elif name == attr_mat:
            options = attr.get("options") or attr.get("option")
            if isinstance(options, list):
                mat_val = options[0].strip() if options else None
            elif isinstance(options, str):
                mat_val = options.strip()
    return fmt_val, mat_val


async def sync_profile(profile_id: int, profile: dict, settings: dict) -> dict:
    """
    Wysyła ceny do wszystkich powiązanych produktów WooCommerce.
    Zwraca {"ok": bool, "results": [...], "error": str?}
    """
    wc_url    = settings.get("wc_url", "").rstrip("/")
    wc_key    = settings.get("wc_key", "")
    wc_secret = settings.get("wc_secret", "")
    attr_fmt  = settings.get("wc_attr_format", "format").lower()
    attr_mat  = settings.get("wc_attr_material", "materiał").lower()
    price_key = "net" if settings.get("wc_price_type") == "net" else "gross"

    if not wc_url or not wc_key or not wc_secret:
        return {"ok": False, "error": "Uzupełnij dane WooCommerce API w ustawieniach"}

    wc_ids = _get_wc_links(profile_id)
    if not wc_ids:
        return {"ok": False, "error": "Profil nie ma przypisanych produktów WooCommerce"}

    margin_exc = _get_margin_exceptions(profile_id)
    category   = profile.get("category", "drewno")
    results    = []

    async with httpx.AsyncClient(timeout=30, auth=(wc_key, wc_secret)) as client:
        for wc_id in wc_ids:
            # ── pobierz produkt ───────────────────────────────────────────
            try:
                prod_resp = await client.get(f"{wc_url}/wp-json/wc/v3/products/{wc_id}")
            except Exception as e:
                results.append({"wc_id": wc_id, "ok": False, "error": str(e)})
                continue

            if prod_resp.status_code != 200:
                results.append({"wc_id": wc_id, "ok": False, "error": f"HTTP {prod_resp.status_code}"})
                continue

            product    = prod_resp.json()
            prod_type  = product.get("type", "simple")

            # ── VARIABLE: aktualizuj warianty ─────────────────────────────
            if prod_type == "variable":
                try:
                    var_resp = await client.get(
                        f"{wc_url}/wp-json/wc/v3/products/{wc_id}/variations",
                        params={"per_page": 100},
                    )
                except Exception as e:
                    results.append({"wc_id": wc_id, "ok": False, "error": str(e)})
                    continue

                if var_resp.status_code != 200:
                    results.append({"wc_id": wc_id, "ok": False, "error": f"Variations HTTP {var_resp.status_code}"})
                    continue

                updates = []
                skipped = []
                invalid = []
                unknown_materials = []
                for var in var_resp.json():
                    fmt_val, mat_val = _read_attrs(var.get("attributes", []), attr_fmt, attr_mat)

                    kalk_fmt = WC_FORMAT_MAP.get(fmt_val)
                    if not kalk_fmt:
                        skipped.append(fmt_val)
                        continue

                    front_type, mat_ok = _map_material(mat_val)
                    if not mat_ok and mat_val not in unknown_materials:
                        unknown_materials.append(mat_val)
                    exc        = margin_exc.get(f"wholesale__{kalk_fmt}", {})
                    price_data = calculate_price(
                        format_name=kalk_fmt, profile=profile, settings=settings,
                        category=category, front_type=front_type, with_pp=False,
                        labor_override=exc.get("labor"), margin_override=exc.get("margin"),
                        mode="wholesale",
                    )
                    new_price, why = _price_to_send(price_data, price_key)
                    if new_price is None:
                        invalid.append(f"{fmt_val} / {mat_val or 'szkło'}: {why}")
                        continue
                    updates.append({"id": var["id"], "regular_price": new_price})

                if not updates:
                    parts = []
                    if skipped:
                        parts.append(f"formaty bez mapowania: {', '.join(map(str, skipped))}")
                    if invalid:
                        parts.append(f"nie wysłano (zła cena): {'; '.join(invalid)}")
                    results.append({"wc_id": wc_id, "ok": False,
                                     "error": "Brak wariantów do wysłania – " + (" | ".join(parts) or "brak wariantów"),
                                     "skipped": skipped, "invalid": invalid})
                    continue

                try:
                    batch = await client.post(
                        f"{wc_url}/wp-json/wc/v3/products/{wc_id}/variations/batch",
                        json={"update": updates},
                    )
                    if batch.status_code == 200:
                        entry = {"wc_id": wc_id, "ok": True, "updated": len(updates),
                                 "skipped": skipped, "invalid": invalid, "type": "variable"}
                        if unknown_materials:
                            entry["warning"] = (
                                "Nieznany materiał (wycenione jak zwykłe szkło): "
                                + ", ".join(f"'{m}'" for m in unknown_materials)
                            )
                        results.append(entry)
                    else:
                        results.append({"wc_id": wc_id, "ok": False, "error": f"Batch HTTP {batch.status_code}"})
                except Exception as e:
                    results.append({"wc_id": wc_id, "ok": False, "error": str(e)})

            # ── SIMPLE: pobierz atrybuty z produktu, zaktualizuj cenę ─────
            else:
                fmt_val, mat_val = _read_attrs(product.get("attributes", []), attr_fmt, attr_mat)

                kalk_fmt = WC_FORMAT_MAP.get(fmt_val)
                if not kalk_fmt:
                    results.append({"wc_id": wc_id, "ok": False,
                                     "error": f"Nieznany format: '{fmt_val}'"})
                    continue

                front_type, mat_ok = _map_material(mat_val)
                exc        = margin_exc.get(f"wholesale__{kalk_fmt}", {})
                price_data = calculate_price(
                    format_name=kalk_fmt, profile=profile, settings=settings,
                    category=category, front_type=front_type, with_pp=False,
                    labor_override=exc.get("labor"), margin_override=exc.get("margin"),
                    mode="wholesale",
                )
                new_price, why = _price_to_send(price_data, price_key)
                if new_price is None:
                    results.append({"wc_id": wc_id, "ok": False,
                                     "error": f"Nie wysłano ceny ({kalk_fmt}): {why}"})
                    continue
                try:
                    patch = await client.put(
                        f"{wc_url}/wp-json/wc/v3/products/{wc_id}",
                        json={"regular_price": new_price},
                    )
                    if patch.status_code == 200:
                        entry = {"wc_id": wc_id, "ok": True, "updated": 1,
                                 "format": kalk_fmt, "price": new_price, "type": "simple"}
                        if not mat_ok:
                            entry["warning"] = (
                                f"Nieznany materiał '{mat_val}' — wycenione jak zwykłe szkło"
                            )
                        results.append(entry)
                    else:
                        results.append({"wc_id": wc_id, "ok": False, "error": f"PATCH HTTP {patch.status_code}"})
                except Exception as e:
                    results.append({"wc_id": wc_id, "ok": False, "error": str(e)})

    all_ok = bool(results) and all(r["ok"] for r in results)
    return {"ok": all_ok, "results": results}
