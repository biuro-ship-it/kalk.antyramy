# KALK_ANTYRAMY – plan naprawy po audycie 2026-11-14 (PROJEKT DO UZGODNIENIA)

Status: **ZATWIERDZONY przez Krzyśka 2026-11-14 (decyzje A–E, G, zgoda na plan; F otwarte).** Wersja po uwagach Code (zmiany Z1–Z4 wprowadzone niżej). Kodu nie zmieniamy do zgody Krzyśka.
Źródło: `AUDYT-2026-11-14.md`. Niezmiennik: cena na stronie = cena wysłana do WooCommerce.

## Decyzje Krzyśka (2026-11-14, patrz `DECISIONS.md` #009–#012)
- A: sklep nie ma 7 formatów, brak w mapie to nie błąd (W1 → niski, tylko pokazać `skipped`). B: „Sama rama” ukryta. C: wyjątki per profil. D: ceny szkła i tyłu stałe, 14 spinek OK, przykład 50x60 nieaktualny. E: usunąć pole „Marża spinki/zaczepy” i `setup_admin.py`. G: usunąć wyjątki poza `060` i `als`, `21x30` → `21x29.7`. F: nie wiadomo, otwarte.

## Zasady wykonania
1. **Push = deploy** (GitHub Actions). Commity robimy lokalnie, push dopiero po zielonych testach i po zgodzie Krzyśka, najlepiej raz na etap.
2. **Produkcja i WooCommerce:** żadnej synchronizacji do sklepu w trakcie prac. Sync dopiero po Etapie 1 i po kontroli próbki cen ręcznie. Przed pierwszym sync po zmianach: kopia bazy produkcyjnej i porównanie cen sklep ↔ kalkulator.
3. **Baza:** każda migracja najpierw na kopii `cennik.db`, potem na produkcji z kopią `sqlite3 .backup` tuż przed.
4. **Testy:** najpierw przeniesienie `temp/` → `tests/` do repo (i wykluczenie z rsync), potem dla każdej poprawki test, który wcześniej padał.
5. **Praca na gałęzi `naprawa-audyt`** (`deploy.yml` reaguje tylko na `main`, więc push gałęzi nie wdraża). Merge do `main` dopiero po zielonych testach i zgodzie Krzyśka.
6. **WAF na s61** (mod_security) blokował duże paczki JSON: nie łączyć zapisów w duże paczki, każdą zmianę API przetestować na produkcji małym żądaniem.
7. **Małe commity po polsku**, jedna poprawka = jeden commit. Nie usuwać działających funkcji bez pytania.
8. Po każdym etapie: aktualizacja `HANDOVER.md`, nowe decyzje w `DECISIONS.md`.

## Etap 0 – bez zmian w kodzie (od razu)
- 0.1 Krzysiek: nie używa „Zapisz zmiany” w wycenie i nie synchronizuje do czasu Etapu 1.
- 0.2 ✅ Wykonane (odczyt tylko do czytania, 2026-11-14): 93 wyjątki w 6 profilach, sieroty `21x30` w każdym z 6, K1 widoczne w `aura` (id 22, ma powiązanie z WC) i `201` (id 2); `060` (45%) i `als` (50%) raczej celowe. Szczegóły w `HANDOVER.md`. Do decyzji Krzyśka: G.
- 0.3 ✅ Decyzje A–E, G i zgoda na plan: są (patrz wyżej). F otwarte.

## Etap 1 – błędy cen (K1–K3, W1)
**Sesja 1 ✅ 2026-11-14** (gałąź `naprawa-audyt`, commity `6c76ee7`, `f455bfe`, `dba964c`, `c16a86b`): 1.0, 1.1, 1.2, 1.3, 1.4 – testy 159/159, 0 różnic strona ↔ sklep. Dodatkowo: `/calculate` i trasy profili nie dają 500 przy złych id, logowanie odporne na brak tabeli prób. **Sesja 2:** 1.5, 1.5a, 1.6, 1.7, 1.8.
| # | Zmiana | Test akceptacji |
|---|---|---|
| 1.0 | Z2: trzy tanie poprawki bezpieczeństwa: limit prób logowania, `wc_secret` nie w HTML panelu, sekrety (`wc_*`, hash hasła) wycięte z backupu ZIP; poprawka README backupu („podaj hash Claude'owi”) | 300 prób logowania nie przechodzi; HTML panelu bez sekretu; backup bez sekretów |
| 1.1 | `temp/` → `tests/`, wykluczone z deployu. Z1: job `test` w `deploy.yml` (`pytest tests`) i `needs: test`; ujednolicony `httpx`; testy na wersjach z `requirements.txt` (lokalnie fastapi 0.136 / Py 3.14, produkcja 0.115) | `pytest tests` 60/60 w repo i w CI; deploy nie rusza przy czerwonych testach |
| 1.2 | K3: walidacja zapisów admina (liczby skończone, ceny ≥ 0, marża 0–95, VAT 0–100); `calc.py` odporny, bez 500 | nan/inf/ujemne/puste → 422, `/calculate` nigdy 500 |
| 1.3 | Bramka w `wc_sync`: wysyłamy tylko ceny skończone > 0; `skipped` i błędy widoczne w panelu | sync na atrapie WC: zła cena = pominięta i widoczna |
| 1.4 | K2: „Sama rama” ukryta i odrzucana dla antyramy (UI + serwer), chyba że B = wycenić | antyrama + sama rama nie daje 0,00 zł ani w UI, ani w API, ani w sync |
| 1.5 | K1: zapis tylko zmienionych pól; puste = brak zmiany; zdjęcie/opis osobnym zapisem; „przywróć domyślną”; oznaczenie formatów z wyjątkiem | zapis samego zdjęcia nie zmienia żadnej ceny (porównanie 3570 kombinacji przed/po) |
| 1.6 | W1: mapa formatów z `FORMATS_CONFIG` (zależnie od A); normalizacja zapisu formatu i materiału; nieznany materiał = pominięty, nie „szkło” | test: każdy format z A mapowany w obie strony; nieznany materiał nie dostaje ceny |
| 1.5a | Z4: migracja istniejących wyjątków wg decyzji G: „przypadkowe” (marża = marża efektywna widoku i robocizna bazowa dla wszystkich 17 formatów) proponowane do usunięcia, pozostałe pokazane Krzyśkowi; `21x30` → `21x29.7` lub skasowanie; zawsze z kopią bazy | raport per profil przed zmianą; po zmianie brak sierot `21x30` |
| 1.7 | Wyścig przy edycji profilu (`wc_links`), blokada edycji profili `ANTYRAMA_*`, odporność sync na zły HTML/wariant bez `id` | edycja profilu nie kasuje powiązań; zły JSON z WC nie daje 500 |
| 1.8 | Z3: podgląd synchronizacji (dry-run): dla każdego wariantu cena obecna w sklepie (GET, tylko odczyt) vs cena do wysłania, bez zapisu | podgląd pokazuje różnice i warianty bez mapowania; żadnego zapisu do WC |

Po etapie: test niezmiennika na kopii bazy (strona ↔ payload do WC, wszystkie kombinacje) i dopiero wtedy decyzja o pierwszym sync.

## Etap 2 – bezpieczeństwo
**2.1 i 2.2 zastąpione logowaniem Google (#014, gałąź `logowanie-google`, 2026-11-14):** sesje losowe w bazie z ważnością,
Secure, wylogowanie unieważnia; hasło tylko awaryjne (flaga), min. 10 znaków. Zostaje z 2.2: ewentualnie `scrypt` dla hasła awaryjnego (niski priorytet).
- 2.1 Sesja: losowy token z ważnością, `Secure`, wylogowanie unieważnia (W2).
- 2.2 Hasło: `scrypt` z losową solą, limit prób logowania, zmiana hasła wymaga starego, minimalna długość (W3). Migracja: stary hash przy pierwszym logowaniu.
- 2.3 Klucze WC do `.env` na serwerze, pole w panelu tylko do zapisu, wycięte z backupu (W4). **Potem Krzysiek generuje nowe klucze w WooCommerce.**
- 2.4 CSRF (wymagany `application/json`, sprawdzanie `Origin`), `wc_url` tylko `https://b2b.antyramy.eu`.
- 2.5 XSS (`createElement`/`|tojson`, tylko `https:`), nagłówki bezpieczeństwa, `openapi_url=None`, upload z limitem i sprawdzeniem sygnatury.
- 2.6 Aktualizacja `fastapi`/`starlette`/`python-multipart`, jeden `httpx`.

## Etap 3 – deploy i niezawodność
- 3.0 Migracja na `deploy.ps1` (folder `apps\FIRMOWE`, origin na D:, testy, kopia bazy, `curl -f`) zamiast 3.1–3.2, na początku Etapu 3.
- 3.1 (w `deploy.ps1`) Testy przed deployem, `set -euo pipefail`, `curl -f` po restarcie (W5). Alternatywa: od razu `deploy.ps1` z migracją na model 3 kopii.
- 3.2 Kopia bazy przed każdym restartem; migracje łapią tylko „duplicate column”.
- 3.3 Logi błędów do pliku + tabela `wc_sync_log`, zamykanie połączeń SQLite.
- 3.4 rsync: kotwiczone wzorce; `static/images/`, `.vscode/` do `.gitignore`.
- 3.5 Service worker: bez `fetch` albo cache tylko plików statycznych.

## Etap 4 – wygląd i porządki
- 4.1 Mobile: koniec przewijania w bok, zoom, większe czcionki, przewijany modal.
- 4.2 Martwy kod po decyzji E; poprawka opisu odpadu listwy w `SPEC.md`; przykład kontrolny 50x60 po decyzji D.

## Pytania do Code (uwagi proszę wpisać poniżej)
1. Czy kolejność etapów jest dobra? Czy coś z Etapu 2 (sesja, hasło) powinno wejść przed Etap 1, bo ryzyko jest większe niż błędy cen?
2. K1: czy da się naprawić bez zmiany schematu bazy? Co zrobić z już zamrożonymi wyjątkami (czyścić czy zostawić z oznaczeniem)?
3. Walidacja: Pydantic (jest w FastAPI) czy ręczna w `index.py`? Który mniej rusza istniejące API?
4. Sesja: tabela `sessions` w SQLite czy podpisany token (HMAC z kluczem w `.env`)? Co prostsze przy Passengerze?
5. Czy 1.5 i 1.6 można zrobić bez przebudowy panelu (`panel.html`), czy trzeba?
6. Czy wolisz zrobić migrację na `deploy.ps1` przed Etapem 3, żeby punkty 3.1 i 3.2 zrobić raz?
7. Co pominąłem albo co w audycie według Ciebie jest błędnie zaklasyfikowane (waga)? Szacunek pracochłonności per etap.

## Szacunek pracy Code (bez testów Krzyśka)
Etap 1: 4–6 h (+1–2 h przy C = per wypełnienie), w 2 sesjach: (1.0, 1.1, 1.2–1.4) i (1.5–1.8). Etap 2: 3–4 h. Etap 3: 2–3 h z migracją. Etap 4: 1–2 h. Razem 10–15 h.

## Uwagi Code
**Code, 2026-11-14 – ogólnie: zgoda na plan, z 4 zmianami (Z1–Z4) i odpowiedziami poniżej.**

### Zmiany w planie
- **Z1. Bramka testów w CI razem z 1.1, nie w Etapie 3.** Push na `main` = deploy, więc zanim wejdzie pierwsza poprawka,
  `deploy.yml` musi mieć job `test` (`pip install -r requirements.txt -r requirements-dev.txt` + `pytest tests`) i `needs: test`.
  To ok. 10 linii, a chroni każdy kolejny push. Przy okazji ujednolicić `httpx` (konflikt 0.27.2 vs 0.28.1 blokuje tę instalację).
  Testy w CI mają iść na wersjach z `requirements.txt`. Lokalnie jest fastapi 0.136 / Python 3.14, produkcja 0.115.
- **Z2. Do Etapu 1 dorzucić 3 tanie poprawki bezpieczeństwa (1.0):** limit prób logowania (W3, część online),
  `wc_secret` nie w HTML panelu, sekrety (`wc_*`, `admin_password_hash`) wycięte z backupu ZIP. To 3 małe zmiany,
  a usuwają najłatwiejsze drogi ataku (zgadywanie hasła, hash z backupu → podrobione ciasteczko). Reszta Etapu 2 bez zmian.
- **Z3. Nowy punkt 1.8 – podgląd synchronizacji (dry-run).** Przycisk/endpoint „co zostałoby wysłane”: dla każdego wariantu
  cena obecna w sklepie (GET) vs cena do wysłania, bez zapisu. To jedyny bezpieczny sposób na kontrolę przed pierwszym sync
  po Etapie 1 (zasada 2) i na wykrycie formatów/materiałów bez mapowania. GET do WC jest tylko odczytem.
- **Z4. Etap 0.2 przy okazji ustala, co zrobić z istniejącymi wyjątkami** (patrz pyt. 2). Bez tego 1.5 nie ma sensu,
  bo zamrożone ceny zostaną.

### Odpowiedzi na pytania
1. **Kolejność:** Etap 1 przed 2 – zostaje. Błędy cen działają dziś i dotyczą pieniędzy (0,00 zł widoczne dla klienta).
   Podrobienie sesji wymaga hasha, a ten jest tylko w backupie i na serwerze. Wyjątek: Z2 (3 tanie poprawki) idą od razu w Etapie 1.
2. **K1 bez zmiany schematu: tak**, jeśli decyzja C = „per profil” (jak dziś). Wystarczy:
   - JS wysyła tylko pola zmienione względem `defaultValue`, puste pole = nie wysyłaj;
   - serwer odrzuca puste/NaN/spoza zakresu;
   - nowy `DELETE /api/format-margins/{profile_id}/{format}` („przywróć domyślną”);
   - zdjęcie/opis osobnym przyciskiem;
   - oznaczenie formatu z wyjątkiem w karcie.

   Jeśli C = „per profil + wypełnienie”, potrzebna kolumna `front_type` w `format_margins` (zmiana `UNIQUE`, czyli przebudowa tabeli
   w SQLite – migracja z kopią). Kolumny `mode` nie nadużywać do tego celu.
   **Istniejące wyjątki: nie czyścić hurtem.** Raport per profil: wyjątek „przypadkowy” rozpoznamy, gdy marża = marża efektywna
   widoku (zaokr. 0,1) i robocizna = bazowa z ustawień dla wszystkich 17 formatów naraz. Takie proponujemy usunąć,
   pozostałe pokazujemy Krzyśkowi z oznaczeniem. Usuwa Krzysiek przyciskiem „przywróć domyślną” albo my za jego zgodą (z kopią bazy).
3. **Walidacja: Pydantic dla `save-margins`, `profiles`, `wc-links`** – te ciała mają stały kształt, a JS i tak sprawdza tylko `status !== 200`,
   więc 422 nic nie psuje. **`/api/settings` ręcznie:** to słownik klucz–wartość z mieszanymi typami (liczby + `wc_url`/`wc_key`),
   więc lepsza tabela reguł `{klucz: (min, max)}` dla kluczy liczbowych i odrzucanie nieznanych kluczy.
   Do tego w `calc.py` bezpieczna konwersja pól profilu i wyjątków (dane, które już są w bazie, nie mogą dawać 500).
   Uwaga: na s61 jest WAF/mod_security, który blokował większe paczki JSON (komentarz w `index.html` przy `saveMargins`) –
   nie łączyć zapisów w duże paczki i każdą zmianę API przetestować na produkcji małym żądaniem.
4. **Sesja: tabela `sessions` w SQLite** (token `secrets.token_urlsafe(32)`, data ważności, w bazie tylko hash tokenu).
   Wylogowanie i zmiana hasła naprawdę unieważniają. Przy Passengerze kilka procesów korzysta z tego samego pliku bazy, więc działa bez
   dodatkowej konfiguracji. HMAC z `.env` nie da prawdziwego wylogowania bez dodatkowego licznika wersji – więcej logiki, mniej korzyści.
5. **Bez przebudowy panelu.**
   - 1.5 to głównie `templates/index.html` (karty wyceny w widoku admina) + 1 endpoint.
   - 1.6 to `wc_sync.py`, a w `panel.html` tylko pokazanie `skipped`/błędów w komunikacie po sync (ok. 15 linii).
   - 1.7 to drobne poprawki `editProfile`/`saveProfile` w `panel.html`.
   - Sync antyram z panelu (profile `ANTYRAMA_*` mają `active=0`) wymaga małej sekcji w panelu – osobny punkt, po decyzji, czy jest potrzebny.
6. **Migracja na `deploy.ps1`: nie przed Etapem 1.** Z1 robi bramkę testów w obecnym Actions małym kosztem.
   Migrację (folder `apps\FIRMOWE`, origin na D:, `deploy.ps1` z testami, kopią bazy i `curl -f`) robimy zamiast punktów 3.1–3.2,
   na początku Etapu 3. Wtedy 3.1/3.2 piszemy raz, w skrypcie. Do tego czasu pracujemy na gałęzi (np. `naprawa-audyt`) –
   `deploy.yml` reaguje tylko na `main`, więc push gałęzi nie wdraża.
7. **Waga i braki:**
   - W1: jeśli sklep nie ma tych 7 formatów (decyzja A) → NISKI (zostaje tylko pokazanie `skipped`).
   - K3: realnie wymaga błędu admina (pole `type=number` chroni przed tekstem), ale puste pole → marża 0 jest bardzo realne (łączy się z K1).
     Zostaje w Etapie 1 i jest WYSOKI, nie krytyczny.
   - Brakowało: bramki testów od razu (Z1), dry-run sync (Z3), różnicy wersji lokalnie vs produkcja (Z1), WAF przy zmianach API (pkt 3).
   - README backupu każe „podać hash Claude'owi” – do poprawy razem z Z2.
   - `price_history` rośnie bez limitu – NISKI, do Etapu 3.
   - Zaokrąglenia float/Decimal – zostawić (strona = sklep, różnice 1 gr), ewentualnie Etap 4.
   - **Szacunek (praca Code, bez testów Krzyśka):**
     - Etap 1: 4–6 h (+1–2 h, jeśli C = per wypełnienie);
     - Etap 2: 3–4 h;
     - Etap 3: 2–3 h razem z migracją na `deploy.ps1`;
     - Etap 4: 1–2 h.
     Etap 1 najlepiej w 2 sesjach: (1.0, 1.1, 1.2–1.4) i (1.5–1.8).

### Status Etapu 0.2
Nie wykonany. Odczyt produkcji przez SSH został zablokowany przez zabezpieczenia Claude Code (tryb auto) – Code tego nie obchodzi.
Gotowy skrypt tylko do odczytu (`sqlite3` z `mode=ro`, same SELECT-y) leży w scratchpadzie sesji. Krzysiek może go uruchomić
sam (`! ssh …`) albo zezwolić Code na ten jeden odczyt.
