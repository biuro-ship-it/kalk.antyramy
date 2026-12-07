# KALK_ANTYRAMY – decyzje

<!-- Nowe wpisy dodawaj NA GÓRZE. Wpisy #001–#006 odtworzone 2026-10-27 z historii gita (daty przybliżone). -->

## #016 – 2026-12-07 – Formularze zamówień na b2b: statyczny zrzut cen (na teraz)
- **Status:** obowiązuje (rozwiązanie tymczasowe)
- **Decyzja:**
  - Formularze zamówień ramek (plastik, drewno) to statyczne strony HTML w `zamowienia/` (źródło w tym repo), wgrywane ręcznie
    na b2b.antyramy.eu pod `/zamowienia/plastik/` i `/zamowienia/drewno/`, poza WordPressem. Ceny publiczne, bez logowania.
  - Ceny brutto (szkło, bez passe-partout) to zrzut z kalkulatora wpisany w `FRAMES` (plastik 2026-12-06, drewno 2026-12-07).
  - Strona WP „Zamówienia” ma slug `zamow` (adres `/zamowienia/` zajmuje folder z formularzami → przekierowanie na `/zamow/`).
  - Docelowo: strona `/zamowienie` w kalkulatorze, która czyta ceny na żywo z `api/calc.py` – wtedy statyczne formularze znikają.
- **Dlaczego:** Szybkie uruchomienie bez zmian w `api/`, bazie i wycenie (plan naprawy po audycie w toku).
- **Konsekwencje:** Niezmiennik „cena w formularzu = cena z kalkulatora” jest pilnowany RĘCZNIE: każda zmiana marż/cen
  w kalkulatorze wymaga przepisania `FRAMES` w obu formularzach i ponownego wgrania (`zamowienia/WDROZENIE.md`).
  Ceny w formularzu są „orientacyjne”, końcową potwierdza biuro.

## #015 – 2026-11-14 – Logo w aplikacji; kółka wyboru kategorii zostają
- **Status:** obowiązuje
- **Decyzja:**
  - Logo Antyram trzymamy w `static/logo.jpg` (kopia `WWW-GODEK\secret\elogo6.jpg`), zamiast ładować je z `https://godek.eu/upload/elogo6.jpg`.
    Dotyczy logo na stronie, w panelu i na stronie logowania, favicony, ikony iOS i ikon PWA.
  - Widoczne kółka wyboru (radio) nad kafelkami kategorii i wypełnień zostają – nie ukrywamy ich klasą `.sr-only`.
- **Dlaczego:** Plik na godek.eu zniknął (404) i kalkulator stracił logo. Kółka: decyzja Krzyśka (2026-11-14).
- **Konsekwencje:** Zmiana logo = podmiana `static/logo.jpg` w repo. Punkt „brak `.sr-only`” z audytu (Etap 4) zamknięty bez zmian.

## #014 – 2026-11-14 – Logowanie do panelu kontem Google (Firebase), hasło tylko awaryjnie
- **Status:** obowiązuje (zastępuje logowanie samym hasłem; realizuje etap 2.1–2.2 planu naprawy)
- **Decyzja:**
  - Wzór: AUTO_MANAGER / `C:\Claude\szablony\firebase-google-login`. Przeglądarka loguje się Google (Firebase Auth, popup) →
    ID token → `POST /admin/session` → serwer sprawdza podpis publicznymi certyfikatami Google (bez klucza serwisowego),
    `sign_in_provider = google.com`, zweryfikowany e-mail i listę `ADMIN_EMAILS`.
  - Projekt Firebase: istniejący firmowy `crm-antyramy` (ta sama aplikacja web co CRM). Konta: `biuro@antyramy.eu`, `krzysiekgodek@gmail.com`.
  - Sesja: losowy token w ciasteczku `kalk_admin` (HttpOnly, SameSite=Lax, Secure na serwerze), w bazie (`admin_sessions`)
    tylko hash i data wygaśnięcia (7 dni). Wylogowanie i zmiana hasła unieważniają sesje; zdjęcie konta z `ADMIN_EMAILS` działa od razu.
  - Hasło: tylko awaryjnie, przy `ADMIN_PASSWORD_LOGIN=1` w `.env` na serwerze; min. 10 znaków; z limitem prób.
  - `google-auth==2.38.0` (czysty Python, pakiet `rsa`) – nowsze wersje wymagają `cryptography`, którą na FreeBSD trzeba kompilować w Rust.
  - Konfiguracja (Firebase, lista kont) tylko w `.env` poza repo – repo na GitHubie jest publiczne.
- **Dlaczego:** Krzysiek (2026-11-14): „logowanie do admina przez Google, mamy to już opracowane”; usuwa W2 (ciasteczko z hasha hasła)
  i stare hasło v1 z publicznego repo przestaje mieć znaczenie.
- **Odrzucone opcje:** Authlib/OAuth jak ZBIERACZ (Client Secret na serwerze, inny framework); nowy projekt Firebase; całkowite
  usunięcie hasła (awaria Google = brak wejścia); równoległe hasło + Google.
- **Konsekwencje:** Przed wdrożeniem: `kalk.antyramy.eu` w Autoryzowanych domenach Firebase `crm-antyramy` i plik `.env` na serwerze
  (`secret/env-serwer`). Po wdrożeniu wszyscy logują się od nowa (stare ciasteczka nieważne). Do zrobienia nadal: CSRF (2.4).

## #013 – 2026-11-14 – Zasady walidacji i limitu logowań (Etap 1, sesja 1)
- **Status:** obowiązuje
- **Decyzja:**
  - Zapisy admina przechodzą walidację (`api/validation.py`): liczby skończone, ceny ≥ 0, marże 0–95 %, marża listwy profilu 1–95 %, VAT 0–100, robocizna 0–10 000 zł; nieznane klucze ustawień odrzucane; przecinek dziesiętny zamieniany na kropkę; `wc_url` tylko `https://`; adresy zdjęć/sklepu tylko http(s) albo ścieżka, bez cudzysłowów i `<>`. Błąd = 422/404/409 z polskim opisem, nic się nie zapisuje.
  - `calc.py` nie ufa danym z bazy: tekst/NaN/inf w ustawieniach → wartość domyślna, w wyjątku per format → brak wyjątku. Wzór się nie zmienia. Uwaga: ustawienie z przecinkiem (np. `28,50`) liczyło się dotąd jako 0, teraz jako liczba.
  - Do WooCommerce idą tylko ceny skończone > 0; reszta jest pomijana i pokazywana w panelu.
  - Antyrama „sama rama”: brak wyceny w `calc.py`, serwer podmienia ją na szkło, kafelek ukryty.
  - Limit logowań: 5 nieudanych prób na adres i 30 łącznie w 15 min (SQLite, bo Passenger ma kilka procesów). Limit globalny pozwala zablokować logowanie admina na 15 min – akceptujemy (rzadkie logowanie, mała strona).
  - Sekrety (`admin_password_hash`, `wc_key`, `wc_secret`) nie trafiają do HTML panelu ani do backupu; po przywróceniu z kopii trzeba ustawić hasło i wpisać klucze.
- **Dlaczego:** Audyt 2026-11-14 (K2, K3, W1, W3, W4); decyzje #010.
- **Konsekwencje:** Przed merge sprawdzić, czy dane produkcyjne przejdą walidację (`ro_check2.py`), bo panel odsyła wszystkie pola naraz.

## #012 – 2026-11-14 – Porządki po audycie (pole „Marża spinki/zaczepy”, `setup_admin.py`)
- **Status:** obowiązuje
- **Decyzja:** Usuwamy pole „Marża spinki/zaczepy” (nic już nie zmienia) i martwy `setup_admin.py` (Etap 4 planu).
- **Dlaczego:** Martwy kod i pole, które mylą admina.
- **Konsekwencje:** Zmiana po Etapie 1–3, z testem, że wzór ceny się nie zmienił.

## #011 – 2026-11-14 – Istniejące wyjątki marż per format: czyszczenie
- **Status:** obowiązuje
- **Decyzja:** Usuwamy zamrożone wyjątki z produkcji (profile `aura`, `201` oraz martwe wyjątki antyram, id 12 i 13). Zostają `060` (45%) i `als` (50%); ich stare klucze `21x30` przenosimy na `21x29.7`. Przed zmianą kopia bazy i raport per profil.
- **Dlaczego:** Wyjątki w `aura` i `201` powstały przez błąd K1 („Zapisz zmiany” zamraża marże wszystkich formatów); w `060` i `als` są celowe.
- **Odrzucone opcje:** Hurtowe czyszczenie wszystkich wyjątków; kasowanie `21x30` dla zachowywanych profili (zgubiłoby celowe marże).
- **Konsekwencje:** `aura` ma powiązanie z WC, więc po czyszczeniu ceny w sklepie się zmienią: sync dopiero po podglądzie (dry-run, punkt 1.8).

## #010 – 2026-11-14 – Decyzje cenowe po audycie (A–D)
- **Status:** obowiązuje
- **Decyzja:**
  - A: sklep b2b nie ma formatów 20x30, 40x50, 40x60, 50x60, 50x70, 60x80, 70x100; brak ich w `WC_FORMAT_MAP` to nie błąd (można je dopisać, gdy trafią do sklepu). W1 spada do niskiego: panel ma pokazywać pominięte formaty (`skipped`).
  - B: antyrama „Sama rama” zostaje ukryta (UI + serwer odrzuca).
  - C: wyjątki marż zostają per profil (bez zmiany schematu bazy).
  - D: ceny szkła i tyłu są stałe dla wszystkich formatów; 14 spinek dla 50x60, 60x80 i 70x100 jest poprawne. Przykład kontrolny 50x60 (12.32 / 24.64 / 30.31) uznajemy za nieaktualny; wzorcem w testach są wartości z obecnej formuły (12.92 / 25.84 / 31.78).
- **Dlaczego:** Zamyka pytania z audytu 2026-11-14 bez przebudowy.
- **Konsekwencje:** Punkty 1.4, 1.5, 1.6 planu realizowane wg powyższego.

## #009 – 2026-11-14 – Plan naprawy po audycie zatwierdzony
- **Status:** obowiązuje
- **Decyzja:** Realizujemy `PLAN-NAPRAWY.md` (uzgodniony Cowork + Code, z Z1–Z4): praca na gałęzi `naprawa-audyt`, testy w CI przed deployem, brak syncu do WooCommerce do czasu podglądu (1.8), merge do `main` tylko za zgodą Krzyśka.
- **Dlaczego:** Audyt wykazał 3 krytyczne i 5 wysokich problemów; niezmiennik cena = cena w sklepie trzyma się we wzorze, psują go dane i brak walidacji.
- **Konsekwencje:** Etap 1 w 2 sesjach, szacunek całości 10–15 h.

## #008 – 2026-10-27 – Nowa formuła antyram: 4 marże per wypełnienie
- **Status:** obowiązuje (zastępuje w części #004 dla antyram)
- **Decyzja:** Antyrama z wypełnieniem: koszt = pole·(wypełnienie + tył) + spinki + zaczepy (ilości z `FORMATS_CONFIG`),
  jedna marża na wypełnienie (`margin_ant_szklo`, `_szklo_ar`, `_pleksa`, `_pleksa_ar`, domyślnie 50%), bez PP i robocizny.
  Marże per format (`format_margins`), `margin_hurt`/`margin_antyrama` i `margin_clips` nie wpływają na antyramy; API nie zapisuje marż per format dla antyram.
  „Sama rama” bez zmian. Sklep liczy się tą samą funkcją (`wc_sync` → `calculate_price`).
- **Dlaczego:** Prostsza, przewidywalna wycena; wcześniej sync do sklepu brał marżę z wirtualnego profilu (40%), a strona z `margin_antyrama` (35%) – ceny mogły się rozjeżdżać.
- **Konsekwencje:** Stare wiersze `format_margins` dla antyram zostają w bazie, ale są ignorowane. Po wdrożeniu trzeba ustawić 4 marże i ręcznie zsynchronizować sklep.

## #007 – 2026-10-27 – Pliki schematu projektu
- **Status:** obowiązuje
- **Decyzja:** Aplikacja dostaje `CLAUDE.md`, `SPEC.md`, `DECISIONS.md`, `HANDOVER.md` wg `C:\Claude\szablony`.
- **Dlaczego:** Wspólny schemat dla wszystkich aplikacji, przygotowanie do migracji (model 3 kopii).
- **Konsekwencje:** Migracja do `apps\FIRMOWE\KALK_ANTYRAMY`, origin na D: i `deploy.ps1` – jeszcze do zrobienia.

## #006 – 2026 (lato) – Synchronizacja cen z WooCommerce
- **Status:** obowiązuje
- **Decyzja:** Kalkulator wysyła ceny do b2b.antyramy.eu przez REST API; profil może mieć wiele produktów WC (`wc_links`); obsługa produktów variable i simple.
- **Dlaczego:** Jedno źródło cen, bez ręcznego przepisywania do sklepu.
- **Konsekwencje:** Mapowania formatów i materiałów (`WC_FORMAT_MAP`, `WC_MATERIAL_MAP`) trzeba utrzymywać razem z `calc.py`.

## #005 – 2026 (lato) – Wirtualne profile antyram per wypełnienie
- **Status:** obowiązuje
- **Decyzja:** Antyramy mają ukryte profile (`active=0`) `ANTYRAMA_GLASS`, `_PLEXA`, `_GLASS_AR`, `_PLEXA_AR`.
- **Dlaczego:** Klucz obcy `format_margins.profile_id` wymaga realnego id; osobny profil = niezależne marże per format dla każdego wypełnienia.
- **Konsekwencje:** Nowe wypełnienie = nowy wirtualny profil w `database.py` i `antyrama_code` w `FRONT_TYPES`.

## #004 – 2026 (lato) – Marże per element i per format
- **Status:** obowiązuje
- **Decyzja:** Każdy materiał (wypełnienie, plecy, PP, klipsy, zestaw alu) ma własną marżę; listwa – marżę z profilu; admin może nadpisać marżę i robociznę dla formatu (wtedy jeden narzut na całość). Marża liczona od ceny sprzedaży, ograniczona do 99%. Robocizna bez marży.
- **Dlaczego:** Różna opłacalność materiałów; potrzeba ręcznej korekty pojedynczych formatów.

## #003 – 2026-06 – Passenger z a2wsgi zamiast natywnego ASGI
- **Status:** obowiązuje
- **Decyzja:** `passenger_wsgi.py` opakowuje FastAPI przez `a2wsgi`; `init_db()` wywoływane przy imporcie.
- **Dlaczego:** Passenger na mydevil to WSGI; lifespan/startup ASGI się nie odpala.
- **Odrzucone opcje:** WsgiToAsgi wrapper, natywne ASGI – nie działały stabilnie.

## #002 – 2026-06 – Deploy przez GitHub Actions (rsync na s61)
- **Status:** obowiązuje do migracji (zostanie zastąpiona przez `deploy.ps1` wg modelu 3 kopii)
- **Decyzja:** Push na `main` w GitHubie wdraża przez rsync; `data/` i `static/images/` wyłączone z nadpisywania.
- **Dlaczego:** Automatyczne wdrożenie bez utraty bazy i zdjęć na serwerze.

## #001 – 2026-06 – Stack v2: FastAPI + SQLite + panel admina
- **Status:** obowiązuje
- **Decyzja:** FastAPI + Jinja2 + SQLite na mydevil s61, hasło admina w bazie.
- **Dlaczego:** Prosty, tani hosting jak reszta aplikacji; cennik edytowalny w panelu.
- **Odrzucone opcje:** Vercel + Google Sheets (v1) – zależność od arkusza, brak panelu.
