# KALK_ANTYRAMY – handover

**Ostatnia aktualizacja:** 2026-12-07
**Wersja produkcyjna:** v2 – https://kalk.antyramy.eu (s61, wdrażana przez GitHub Actions po pushu na `main`; najpierw job `test`, potem `deploy`)
**Ostatnie wdrożenie:** 2026-11-14, commit `7c9938e` (testy ✓, deploy ✓) – Etap 1 sesja 1 + logowanie Google + logo lokalnie.

## Stan obecny
### ✅ Działa (produkcja)
- Kalkulator 17 formatów, 5 wypełnień, 4 kategorie, passe-partout; antyramy wg formuły z 4 marżami per wypełnienie (#008).
- Wydruk wyceny (1 strona A4, nazwa PDF wg wyceny).
- **Logowanie do panelu kontem Google** (#014): Firebase `crm-antyramy`, konta z `ADMIN_EMAILS` w `.env` na serwerze
  (`biuro@antyramy.eu`, `krzysiekgodek@gmail.com`), sesje w tabeli `admin_sessions` (7 dni, wylogowanie unieważnia),
  hasło tylko awaryjnie (`ADMIN_PASSWORD_LOGIN=1`). Domena dodana w Firebase, `.env` wgrany (`secret/env-serwer`).
- Bezpieczeństwo (Etap 1.0): limit prób logowania (5 na adres / 30 łącznie / 15 min), sekrety poza HTML panelu i poza backupem ZIP.
- Walidacja zapisów admina (1.2, `api/validation.py`, #013), `/calculate` bez 500 przy złych danych.
- Sync do WooCommerce wysyła tylko ceny > 0; panel pokazuje pominięte formaty i złe ceny (1.3).
- Antyrama „Sama rama” ukryta i bez wyceny 0 zł (1.4, decyzja B).
- Testy w repo (`tests/`, 186) i bramka testów w CI przed deployem (1.1).
- Logo w `static/logo.jpg` (stary adres `godek.eu/upload/elogo6.jpg` zwraca 404).
- Panel: ustawienia, profile, marże per format, backup ZIP, hasło awaryjne, upload zdjęć. PWA.

### ⚠️ Do czasu sesji 2 – NIE używać
- **„Zapisz zmiany” w wycenie** (K1: zamraża marże wszystkich 17 formatów profilu).
- **Synchronizacji z WooCommerce** – dopiero po podglądzie sync (1.8) i czyszczeniu wyjątków (1.5a).

### 🔧 W trakcie
- **Formularze zamówień na b2b – WDROŻONE 2026-12-07 (#016):** https://b2b.antyramy.eu/zamowienia/plastik/ i `/zamowienia/drewno/`
  (statyczne, ceny = zrzut z kalkulatora, przełącznik „Plastik | Drewno”), strona WP „Zamówienia” `/zamow/` (ID 8184) z dwoma przyciskami,
  pozycja w `menu-desktop` i `menu-mobile` przed „Kontakt”; `/zamowienia/` przekierowuje na `/zamow/`. Wgrywanie: `zamowienia/WDROZENIE.md`
  (SSH `Pluszek@s61`, klucz `~/.ssh/id_rsa_pluszek`, katalog `~/domains/b2b.antyramy.eu/public_html/`, wp-cli jest).
  Kody producenta uzupełnione 2026-12-07 (plastik 15–18: AU BRZ, G001, AU BR, AU SR; w drewnie kodem jest nazwa, np. `7214 A`, `915 MKD`);
  wiersze 17–18 plastiku to Aura (ceny Aura poprawne – Krzysiek).
- Plan naprawy po audycie (`PLAN-NAPRAWY.md`, `AUDYT-2026-11-14.md`): Etap 1 sesja 1 ✅, logowanie Google ✅ (zamiast 2.1–2.2).
  Następna: Etap 1 sesja 2.
- Marże antyram na produkcji: szkło 55, szkło AR 55, pleksa 50, pleksa AR 55 (pleksa – do potwierdzenia, czy to nie domyślna).
  Sklep ma stare ceny antyram; żaden profil antyram nie ma powiązań z WC.
- Migracja wg `C:\Claude\STAN-MIGRACJI.md` – zrobione tylko pliki schematu.

### 🐛 Znane problemy
- **Repo `biuro-ship-it/kalk.antyramy` jest PUBLICZNE** – kod i stare hasło v1 w historii (`info.txt`, commit `5743997`) widoczne dla każdego.
  Decyzja F (NEEDS OWNER): zalecane ustawienie repo jako prywatne. Hasło v1 nie działa już do panelu (logowanie Google).
- Wyjątki marż na produkcji (odczyt 2026-11-14, tylko SELECT) – do sesji 2 (1.5a, decyzja #011):
  - 93 wiersze w 6 profilach, sprzed formatów A4/A3; sieroty pod kluczem `21x30` w każdym; brak wyjątków dla `21x29.7`, `29.7x42`
    (a w 060, 201, als także dla 50x60).
  - K1 (przypadkowe zamrożenie): `aura - 15 mm` (id 22, **powiązana z WC**) 53,9→51,6 i `201` (id 2) 45,5→47,9 → usunąć.
  - Celowe: `060` (id 1) 45%, `als` (id 29) 50% → zostają, `21x30` → `21x29.7`.
  - Antyramy (id 12, 13): martwe wyjątki → usunąć.
  - Powiązania z WC tylko profile plastikowe: 10, 11, 16, 22, 23, 1565, 2007, 2008.
- Crash test z audytu: 20 pozostałych błędów = sesja 2 (K1, profile `ANTYRAMA_*`) i Etapy 2–3 (upload, CSRF, niezamykane połączenia SQLite).
- Deploy nie zatrzymuje się po błędzie `pip install` (brak `set -e`) – Etap 3 / `deploy.ps1`.
- W bazie produkcyjnej martwy klucz `frame_margin_mm` (kod go nie używa).
- Kółka wyboru (radio) nad kafelkami kategorii są widoczne – **zostają celowo** (decyzja Krzyśka 2026-11-14, #015).
- Stara kopia testów w `temp/` (poza repo) – można usunąć za zgodą.
- Z schematu brakuje: `deploy.ps1`, `wypchnij.ps1`, `hooks/` (razem z migracją).

## Następne kroki (kolejność = priorytet)
1. Decyzja F: repo prywatne (GitHub → Settings → Change visibility albo zgoda dla Code na `gh repo edit`).
2. Etap 1, sesja 2 (`PLAN-NAPRAWY.md`): 1.5 K1 „Zapisz zmiany”, 1.5a czyszczenie wyjątków wg #011 (kopia bazy, raport, dry-run,
   uruchamia Krzysiek lub za zgodą), 1.6 mapowanie materiałów („Sama rama”/nieznany = pominięty), 1.7 wyścig `wc_links`
   + blokada profili `ANTYRAMA_*`, 1.8 podgląd sync.
3. Po Etapie 1: pierwszy sync dopiero po podglądzie; antyramy – sync wymaga sekcji w panelu.
4. Etap 2 (CSRF, XSS, nagłówki, upload, zależności), Etap 3 (`deploy.ps1` + migracja, kopia bazy, logi), Etap 4 (mobile, martwy kod #012).
5. Sprawdzić na produkcji wydruk i nazwę PDF z prawdziwą listwą (drewno/alu).

## Ważne do zapamiętania
- Push `main` na GitHub = deploy (ok. 40 s: testy, rsync, `pip install`, restart). Gałęzie nie wdrażają. Hook blokuje push z Claude – pushuje Krzysiek.
- Deploy NIE nadpisuje `data/`, `.env` ani `public/static/images/` na serwerze.
- `.env` na serwerze (`~/domains/kalk.antyramy.eu/public_python/.env`) – źródło `secret/env-serwer`; zmiana = edycja + restart Passengera.
- Passenger: restart przez `touch tmp/restart.txt passenger_wsgi.py`.
- Lokalnie: `.env` z `ADMIN_PASSWORD_LOGIN=1`, `COOKIE_SECURE=0`; `python -m uvicorn api.index:app --port 8000`, wejście przez
  http://localhost:8000. Antywirus podmienia HTTPS → certyfikaty Google przez `truststore` (requirements-dev).
- Testy: `pip install -r requirements.txt -r requirements-dev.txt`, `pytest`. `google-auth==2.38.0` celowo (czysty Python na FreeBSD).
- Odczyt produkcji tylko przez Krzyśka (`! ssh … python - < skrypt`) – SSH z Claude blokuje tryb auto.
- Klucze formatów: `21x29.7`, `29.7x42` (kropka); WooCommerce `21x29,7` – mapowanie w `wc_sync.py`. Sklep nie ma 20x30 i 40x50+ (#010).
- Konta: mydevil s61 `Pluszek`; GitHub `biuro-ship-it/kalk.antyramy`; Firebase `crm-antyramy`. Hasła w `secret/` – bez haseł tutaj.

## Historia sesji
- **2026-11-14** – Audyt 4-obszarowy (`AUDYT-2026-11-14.md`) i plan naprawy z Cowork (#009–#012); odczyt produkcji (wyjątki marż);
  Etap 1 sesja 1 (limit logowań, sekrety, testy + CI, walidacja, bramka cen w sync, sama rama – #013); logowanie Google (#014);
  logo lokalnie; wdrożone (`7c9938e`). Repo okazało się publiczne.
- **2026-10-27** – Pliki schematu; naprawa wydruku; `data/` w `.gitignore`; nowa formuła antyram z 4 marżami (wdrożona); nazwa PDF wg wyceny.
- **2026-07-30** – Porządki: `secret/` w `.gitignore`, testy przeniesione do `temp/`.
- **2026 (lato)** – Wypełnienia antyrefleks, format A3 29.7x42, synchronizacja z WooCommerce (variable i simple).
- **2026-06** – v2: FastAPI + SQLite + panel admina, deploy na s61.
