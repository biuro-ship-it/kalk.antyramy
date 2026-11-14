# KALK_ANTYRAMY – handover

**Ostatnia aktualizacja:** 2026-11-14
**Wersja produkcyjna:** v2 – https://kalk.antyramy.eu (s61, wdrażana przez GitHub Actions po pushu na `main`)
**Wdrożone 2026-11-14 (commit `44ac2c0`, workflow 43620174920: test ✓, deploy ✓):** Etap 1 sesja 1 + logowanie Google.
Sprawdzone na produkcji: strona 200, `/admin/login` z przyciskiem Google (`crm-antyramy`), bez formularza hasła, antyramy liczą się, „sama rama” → szkło.
**Nadal nie używać „Zapisz zmiany” w wycenie (K1) i nie synchronizować z WooCommerce** – to sesja 2 (1.5, 1.8).
Logowanie Google (#014): domena `kalk.antyramy.eu` w Firebase dodana, `.env` na serwerze z `secret/env-serwer` (zmiana = edycja `.env` na serwerze + restart Passengera).

## Stan obecny
### ✅ Działa
- Kalkulator 17 formatów, 5 wypełnień, 4 kategorie, passe-partout.
- Antyramy wg nowej formuły: pole·(wypełnienie + tył) + spinki + zaczepy, 4 marże per wypełnienie (`margin_ant_*`, panel → „Marże antyram (%)”) – wdrożone 2026-10-27.
- Wydruk wyceny: 1 strona A4, jasne kolory także w ciemnym motywie, nagłówek wydruku; nazwa pliku PDF wg wyceny (`antyrama_szklo`, `drewno_a123` …).
- Panel admina: ustawienia, profile, marże per format (bez antyram), backup ZIP, zmiana hasła, upload zdjęć.
- Synchronizacja cen do WooCommerce (b2b.antyramy.eu), produkty variable i simple – liczona tą samą funkcją co strona.
- PWA.

### ✅ Na gałęzi `naprawa-audyt` (2026-11-14, czeka na merge/deploy za zgodą Krzyśka)
- 1.0 limit prób logowania (5 na adres / 30 łącznie w 15 min, tabela `login_attempts`), `wc_secret` i hash hasła poza HTML panelu, sekrety wycięte z backupu ZIP.
- 1.1 testy w repo (`tests/`, `pytest.ini`), job `test` w `deploy.yml` (`needs: test`), jeden `httpx` (0.27.2).
- 1.2 walidacja zapisów admina (`api/validation.py`), `calc.py` odporny na tekst/NaN/inf z bazy, `/calculate` bez 500.
- 1.3 do WooCommerce tylko ceny skończone > 0; panel pokazuje pominięte formaty, złe ceny i ostrzeżenia.
- 1.4 antyrama „Sama rama” bez wyceny (kafelek ukryty, serwer podmienia na szkło).
- Testy: 159/159 (Python 3.14 + najnowsze pakiety oraz wersje z `requirements.txt`). Porównanie strona ↔ sklep: 3570 kombinacji, 0 różnic ceny dla zmapowanych formatów. Crash test z audytu: 84 → 20 błędów (reszta = sesja 2 i Etapy 2–3).

### 🔧 W trakcie
- Produkcja po nowej formule antyram: marże antyram na produkcji (2026-11-14) to szkło 55, szkło AR 55, pleksa 50, pleksa AR 55. Pleksa może być jeszcze domyślna – Krzysiek potwierdza. Sklep ma jeszcze stare ceny antyram: synchronizacja niewykonana, a żaden profil antyram nie ma powiązań z WC.
- Migracja wg `C:\Claude\STAN-MIGRACJI.md` – zrobione tylko pliki schematu.

### 🐛 Znane problemy
- **Repo `biuro-ship-it/kalk.antyramy` jest PUBLICZNE** (sprawdzone `gh` 2026-11-14): każdy widzi kod, sól hasła i stare hasło v1 w historii (`info.txt`, commit `5743997`). Decyzja F – NEEDS OWNER.
- Pole „Marża spinki/zaczepy” w panelu nic już nie zmienia (działało tylko na antyramy).
- `api/auth.py` ma stałą sól hasła w kodzie (`SALT`) – do rozważenia przeniesienie do `.env`.
- Stara kopia testów w `temp/` (poza repo) – po merge można ją usunąć (za zgodą); aktualne testy są w `tests/`.
- **Audyt 2026-11-14** (`AUDYT-2026-11-14.md`): 3 krytyczne (K1 „Zapisz zmiany” zamraża marże wszystkich 17 formatów; K2 antyrama „sama rama” = 0,00 zł; K3 brak walidacji zapisów admina), 5 wysokich (W1 sync pomija 7 formatów, W2–W3 ciasteczko i hasło admina, W4 klucze WC jawne, W5 deploy bez testów), sporo średnich. Cena strona = WooCommerce zgadza się na 3570 kombinacjach. Do czasu poprawki nie używać „Zapisz zmiany” w wycenie i nie synchronizować.
- **Etap 0.2 – wynik odczytu produkcji (2026-11-14, tylko SELECT):**
  - `format_margins` ma 93 wiersze w 6 profilach. Wszystkie pochodzą z czasów sprzed formatów A4 = 21x29.7 i A3 29.7x42.
  - **Sieroty:** każdy z 6 profili ma wyjątek pod starym kluczem `21x30`, który dziś nic nie robi. Żaden nie ma wyjątku dla `21x29.7` ani `29.7x42`, więc A4 i A3 liczą się marżami ogólnymi, inaczej niż sąsiednie formaty. Profile 060, 201 i als nie mają też wyjątku dla 50x60.
  - **Przypadkowe zamrożenie (K1)** – marża płynnie zmienia się z formatem, czyli zapisano marżę efektywną z widoku:
    - `aura - 15 mm` (id 22): 53,9 → 51,6. **Ma powiązanie z produktem WC**, więc ten błąd trafia do sklepu.
    - `201` (id 2): 45,5 → 47,9, a do tego jedna ręczna zmiana: 18x24 = 50,0.
  - **Raczej celowe:**
    - `060` (id 1): stałe 45%, przy ogólnych 50%;
    - `als` (id 29): stałe 50% – to samo, co dają marże ogólne (wszystkie 50%), więc dziś bez wpływu na cenę.
  - **Antyramy** `ANTYRAMA_GLASS`/`PLEXA` (id 12, 13): stare wyjątki, w tym robocizna 5–20 zł dla 40x50 i większych. Przy antyramie z wypełnieniem nowa formuła je ignoruje. Mogą działać tylko w ścieżce „sama rama”, która i tak do ukrycia (K2).
  - Brak marż 0, NULL i ujemnej robocizny. Robocizna ogólna = 0 we wszystkich rozmiarach.
  - Powiązania z WC mają tylko profile plastikowe: 10, 11, 16, 22, 23, 1565, 2007, 2008. Z nich wyjątki ma tylko aura.
- Z schematu zostały do dodania: `deploy.ps1`, `wypchnij.ps1`, `hooks/` (z `D:\Repozytoria\szablon-startowy`, razem z migracją). Pliki `INBOX.md`, `README.md`, `.env.example` założone 2026-11-14.

## Następne kroki (kolejność = priorytet)
0. **Przed merge sesji 1:** ✅ odczyt produkcji `ro_check2.py` (2026-11-14): 0 problemów blokujących – ustawienia, profile i wyjątki przejdą walidację, `wc_url` z `https://`. W bazie jest martwy klucz `frame_margin_mm` (kod go nie używa, panel nie wysyła – bez wpływu). Dalej: wypchnięcie gałęzi `naprawa-audyt` (gałąź nie wdraża), zgoda Krzyśka → merge do `main` = deploy (CI najpierw uruchomi testy).
1. Decyzja F: repo publiczne → ustawić prywatne, nowe hasło admina po Etapie 2.2.
2. Etap 1, sesja 2 (`PLAN-NAPRAWY.md`): 1.5 K1 „Zapisz zmiany”, 1.5a czyszczenie wyjątków wg #011 (z kopią bazy), 1.6 mapowanie materiałów („Sama rama”/nieznany = pominięty), 1.7 wyścig `wc_links` + blokada profili `ANTYRAMA_*`, 1.8 podgląd sync.
3. Po Etapie 1: pierwszy sync dopiero po podglądzie (1.8); antyramy – sync wymaga sekcji w panelu (profile `ANTYRAMA_*` są `active=0`).
4. Etapy 2–4 wg planu (sesja/hasło, CSRF/XSS, `deploy.ps1` + migracja, mobile, martwy kod #012).
5. Sprawdzić na produkcji wydruk i nazwę PDF z prawdziwą listwą (drewno/alu).
6. Migracja: FIRMOWA → `apps\FIRMOWE\KALK_ANTYRAMY`, origin `D:\Repozytoria\git\kalk_antyramy.git`, obecny GitHub jako remote `github`; `deploy.ps1` zamiast GitHub Actions; `README.md`, `.env.example`.

## Ważne do zapamiętania
- Push na GitHub = natychmiastowy deploy (GitHub Actions, ok. 40–80 s). Deploy NIE nadpisuje `data/` ani `public/static/images/` na serwerze.
- Passenger: restart przez `touch tmp/restart.txt passenger_wsgi.py`.
- Klucze formatów: `21x29.7` i `29.7x42` (kropka); WooCommerce używa przecinka (`21x29,7`) – mapowanie w `wc_sync.py`.
- Kopia lokalnej bazy sprzed nowej formuły: `data/backup-przed-nowa-formula.db` (poza repo).
- Konta: mydevil s61 użytkownik `Pluszek`, domena kalk.antyramy.eu; GitHub `biuro-ship-it/kalk.antyramy`. Hasła w `secret/` – bez haseł tutaj.

## Historia sesji
- **2026-11-14 (3)** – Logowanie Google (Firebase `crm-antyramy`, konta z `ADMIN_EMAILS`), sesje w bazie, hasło awaryjne za flagą (#014); gałąź `logowanie-google`.
- **2026-11-14 (2)** – Etap 1, sesja 1 na gałęzi `naprawa-audyt`: 1.0 (limit logowań, sekrety poza HTML i backupem), 1.1 (testy w repo + bramka CI), 1.2 (walidacja), 1.3 (bramka cen w sync), 1.4 (sama rama). 159 testów; odczyt produkcji (Etap 0.2); repo okazało się publiczne.
- **2026-11-14** – Audyt 4-obszarowy (bezpieczeństwo, ceny, crash test, frontend/deploy), raport `AUDYT-2026-11-14.md`; założone `INBOX.md`, `README.md`, `.env.example`; wyzwalacze INBOX w `CLAUDE.md`. Bez zmian w kodzie.
- **2026-10-27** – Pliki schematu; naprawa wydruku (puste strony w ciemnym motywie, nagłówek); `data/` w `.gitignore`; nowa formuła antyram z 4 marżami per wypełnienie (wdrożona); nazwa pliku PDF wg wyceny.
- **2026-07-30** – Porządki: `secret/` w `.gitignore`, testy przeniesione do `temp/`.
- **2026 (lato)** – Wypełnienia antyrefleks (szkło, plexi), format A3 29.7x42, sync WC dla produktów simple.
- **2026 (lato)** – Synchronizacja cen z WooCommerce b2b.antyramy.eu.
- **2026-06** – v2: FastAPI + SQLite + panel admina, deploy na s61.
