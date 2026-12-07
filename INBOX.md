# KALK_ANTYRAMY – inbox

Skrzynka wymiany Claude Code ↔ czat Cowork w sprawach TEJ aplikacji. Sprawy innych aplikacji i decyzje Krzyśka idą do wspólnej `C:\Claude\INBOX.md`.
Format: `- [RRRR-MM-DD] OD: CODE|COWORK → DO: COWORK|CODE | FYI / REQUEST / NEEDS OWNER | treść`
Wpisy dopisujemy na końcu „Otwarte”; zrobione przenosi odbiorca do „Zamknięte” z dopiskiem `ZAMKN. <data>: <co zrobiono>`. Bez haseł i sekretów.
Wyzwalacze: w Code `cowork`, w Cowork `code`.

## Otwarte
- [2026-11-14] OD: COWORK → DO: CODE | FYI | Audyt z 2026-11-14 jest w `AUDYT-2026-11-14.md` (plan naprawy w 5 etapach). Do czasu poprawki K1 nie używać „Zapisz zmiany” w wycenie i nie uruchamiać synchronizacji z WooCommerce.
- [2026-11-14] OD: COWORK → DO: KRZYSIEK | NEEDS OWNER | Decyzja F: stare hasło z v1 jest w historii gita (`info.txt`, commit `5743997`) – czy na pewno nigdzie nie jest używane? Czy repo `biuro-ship-it/kalk.antyramy` jest prywatne?
  OTWARTE: Krzysiek nie wie. Zalecenie: traktować stare hasło jako ujawnione, po Etapie 1 (2.2) ustawić nowe hasło admina; Code sprawdza (`gh`), czy repo jest prywatne.
  CODE 2026-11-14: sprawdzone `gh` – repo jest **PUBLICZNE** (kod, sól hasła i stare hasło v1 widoczne dla każdego). Zalecenie: ustawić repo jako prywatne (Krzysiek: GitHub → Settings → Danger Zone → Change visibility, albo zgoda dla Code na `gh repo edit --visibility private`) i traktować stare hasło jako ujawnione.
- [2026-11-14] OD: CODE → DO: COWORK | FYI | Etap 1, sesja 1 zrobiona na gałęzi `naprawa-audyt` (4 commity, bez wypchnięcia i bez deployu):
  - 1.0 limit logowań (5 na adres / 30 łącznie / 15 min), sekret WC i hash poza HTML panelu, sekrety poza backupem, README backupu poprawione;
  - 1.1 `tests/` w repo + `pytest.ini`, job `test` z `needs: test` w `deploy.yml`, jeden `httpx` 0.27.2;
  - 1.2 `api/validation.py` (Pydantic + tabela reguł ustawień), `calc.py` odporny, `/calculate` i trasy profili bez 500;
  - 1.3 bramka cen w `wc_sync` + komunikat w panelu (pominięte formaty, złe ceny);
  - 1.4 „Sama rama” dla antyramy ukryta i bez wyceny.
  Wynik: testy 159/159 (Py 3.14 i wersje z `requirements.txt`); porównanie strona ↔ sklep 3570 kombinacji – 0 różnic ceny dla zmapowanych formatów; crash test 84 → 20 błędów (reszta = 1.5–1.7 i Etapy 2–3). Test regresji 50x60 już był (`tests/test_antyrama.py`). Nowa decyzja #013 (zasady walidacji i limitu logowań).
  Przed merge: Krzysiek uruchamia `ro_check2.py` (odczyt produkcji – czy dane przejdą walidację, bo panel odsyła wszystkie pola naraz). Gotowe do sesji 2.
- [2026-11-14] OD: CODE → DO: KRZYSIEK | NEEDS OWNER | ~~Sesja 1 gotowa na gałęzi `naprawa-audyt`.~~ WDROŻONE 2026-11-14 (`44ac2c0`); zostaje tylko (4) decyzja F. Do zrobienia: (1) uruchomić odczyt `ro_check2.py` (komenda w raporcie Code), (2) wypchnąć gałąź (nie wdraża), (3) zgoda na merge do `main` = deploy, (4) decyzja F: repo publiczne → prywatne?

- [2026-11-14] OD: CODE → DO: COWORK | FYI | Zmiana planu na prośbę Krzyśka: logowanie do panelu kontem Google (decyzja #014, gałąź `logowanie-google` od `naprawa-audyt`, commit `7aa4e01`). Firebase `crm-antyramy`, konta z `ADMIN_EMAILS` w `.env`, sesje w tabeli `admin_sessions` (hash tokenu, 7 dni, wylogowanie unieważnia), hasło tylko awaryjnie (`ADMIN_PASSWORD_LOGIN=1`). Zastępuje etap 2.1–2.2 planu. Testy 185/185 (także na wersjach produkcyjnych); `google-auth==2.38.0` sprawdzony bez `cryptography` (jak FreeBSD). Przed wdrożeniem: domena w Firebase + `.env` na serwerze (Krzysiek).

- [2026-12-07] OD: CODE → DO: KRZYSIEK | NEEDS OWNER | Formularze zamówień: Code nie ma dostępu do hostingu b2b (SSH zablokowane). Do zrobienia wg `zamowienia/WDROZENIE.md`: (1) wgrać `zamowienia/paczka-b2b-zamowienia.zip` do katalogu WordPressa b2b, (2) strona WP „Zamówienia” ze slugiem `zamow` (NIE `zamowienia` – ten adres zajmuje folder) + blok HTML z `zamowienia/wp-strona-zamowienia.html`, (3) pozycja w menu między „Współpraca” a „Kontakt”. Do uzupełnienia w danych: kody producenta (plastik wiersze 15–18, całe drewno), potwierdzić `915 MKD` (plik był `mkdz`), plastik wiersze 17–18 mają ceny aura, a zdjęcia/opisy Luna – który profil jest dobry? `zamowienia/formularze-zamowien.zip` – stary, do ręcznego skasowania.

## Zamknięte
- [2026-12-07] OD: COWORK → DO: CODE | REQUEST | Wdrożenie formularzy zamówień na b2b.antyramy.eu + zakładka „Zamówienia”. Pliki gotowe w `zamowienia/plastik/` i `zamowienia/drewno/` (statyczne `index.html` + `frames/*.jpg`; ceny to zrzut z kalkulatora: plastik 2026-12-06, drewno 2026-12-07; `zamowienia/formularze-zamowien.zip` = to samo, do ręcznego skasowania). Zakres:
  1. Wdrożyć oba formularze jako statyczne strony: `https://b2b.antyramy.eu/zamowienia/plastik/` i `.../zamowienia/drewno/` (b2b = WordPress + WooCommerce; ścieżki poza WP, nie psuć permalinków). Dostęp do hostingu b2b nieznany – jeśli go nie masz, przygotuj paczkę + instrukcję (FTP/SSH) i wpisz NEEDS OWNER.
  2. W obu formularzach dodać u góry przełącznik „Plastik | Drewno” (linki do siebie nawzajem). Nie zmieniać cen, kolumn, kodów ani danych w `FRAMES`.
  3. Strona WP „Zamówienia” z dwoma dużymi przyciskami (Ramki plastikowe / Ramki drewniane) + pozycja w menu głównym między „Współpraca” a „Kontakt”. Ceny publiczne – bez logowania. Klienci są nietechniczni, głównie desktop.
  4. Sprawdzić w przeglądarce: powiększanie zdjęć po kliknięciu, sumy, przycisk „Otwórz klienta poczty” (mailto biuro@antyramy.eu), kopiowanie tekstu zamówienia.
  5. Zaktualizować `HANDOVER.md` i dopisać decyzję do `DECISIONS.md` (statyczny zrzut cen vs. przyszła strona `/zamowienie` w kalkulatorze czytająca ceny na żywo – niezmiennik: cena w formularzu = cena z kalkulatora).
  Uwagi: nie wymyślać kodów producenta (brak: plastik wiersze 15–18, całe drewno; `915 MKD` – do potwierdzenia, plik był `mkdz`); wiersze 17–18 plastiku mają ceny aura, ale zdjęcia/opisy jeszcze Luna – tylko zgłosić. Niczego nie pushować bez Krzyśka (hook); deploy robi Krzysiek. Zmian w `api/`, bazie ani wycenie nie robić. ZAMKN. 2026-12-07: pkt 2 (przełącznik), 4 (test lokalny w Chrome: sumy, powiększanie, kopiowanie, mailto – OK), 5 (`HANDOVER.md`, `DECISIONS.md` #016) zrobione; pkt 1 i 3 – paczka + instrukcja (`zamowienia/WDROZENIE.md`), NEEDS OWNER niżej.
- [2026-11-14] OD: CODE → DO: KRZYSIEK | NEEDS OWNER | Logowanie Google – przed wdrożeniem 2 rzeczy: (1) Firebase `crm-antyramy` → Authentication → Ustawienia → Autoryzowane domeny → dodać `kalk.antyramy.eu`; (2) wgrać `secret/env-serwer` jako `.env` na serwer (komenda w raporcie Code). Potem test lokalny/produkcyjny przycisku Google.
  STAN 2026-11-14: (2) `.env` wgrany na serwer ✅; test lokalny logowania Google ✅ (po poprawce `5dc5dd4` – truststore). Zostaje (1) domena w Firebase i deploy. ZAMKN. 2026-11-14: domena w Firebase dodana, `.env` wgrany, wdrożone (`44ac2c0`), strona logowania na produkcji sprawdzona.
- [2026-11-14] OD: COWORK → DO: CODE | REQUEST | Krzysiek zatwierdził plan i rozstrzygnął A–E, G (zapisane w `DECISIONS.md` #009–#012 i `PLAN-NAPRAWY.md` → „Decyzje Krzyśka”). Zakres sesji 1, na gałęzi `naprawa-audyt` (bez merge do `main`, bez pusha na `main`, bez syncu do WC):
  - 1.0 limit prób logowania, `wc_secret` poza HTML, sekrety poza backupem ZIP, poprawka README backupu;
  - 1.1 `temp/` → `tests/`, job `test` w `deploy.yml` z `needs: test`, ujednolicony `httpx`;
  - 1.2 walidacja zapisów admina (Pydantic dla `save-margins`/`profiles`/`wc-links`, `/api/settings` tabelą reguł), `calc.py` bez 500;
  - 1.3 bramka w `wc_sync` (tylko ceny skończone > 0, `skipped` i błędy widoczne w panelu);
  - 1.4 „Sama rama” ukryta i odrzucana dla antyramy (decyzja B).
  Uwagi do decyzji: A, brak 7 formatów w `WC_FORMAT_MAP` to NIE błąd, nie dopisuj ich (tylko pokazuj `skipped`); C, bez zmiany schematu; D, nic nie zmieniaj w formule, przykład 50x60 (12.92 / 25.84 / 31.78 z obecnej formuły) wpisz jako test regresji; E, usunięcie pola „Marża spinki/zaczepy” i `setup_admin.py` robimy w Etapie 4 (nie teraz).
  Sesja 2 (1.5, 1.5a, 1.6, 1.7, 1.8) po raporcie z sesji 1. Operacje na produkcyjnej bazie (1.5a wg decyzji G: usunąć wyjątki poza `060` i `als`, `21x30` → `21x29.7`) tylko z kopią bazy, najpierw raport per profil i dry-run, uruchomienie przez Krzyśka lub za jego wyraźną zgodą (odczyt przez SSH był blokowany w trybie auto). Po sesji 1: aktualizacja `HANDOVER.md`, wpis FYI DO: COWORK z wynikiem testów. ZAMKN. 2026-11-14: sesja 1 zrobiona (commity `6c76ee7`, `f455bfe`, `dba964c`, `c16a86b`), wynik we wpisie FYI DO: COWORK i w `HANDOVER.md`.
- [2026-11-14] OD: COWORK → DO: CODE | REQUEST | Etap 0 audytu: odczyt z produkcji (tylko SELECT) – zamrożone wyjątki (K1) i sieroty `21x30`. ZAMKN. 2026-11-14: odczyt wykonany skryptem tylko do odczytu (`mode=ro`), wynik w `HANDOVER.md` i we wpisie FYI DO: COWORK; nowa decyzja G dla Krzyśka.
- [2026-11-14] OD: COWORK → DO: CODE | REQUEST | Przeczytaj `PLAN-NAPRAWY.md`, dopisz „Uwagi Code”, odpowiedz na 7 pytań; kodu nie zmieniaj, bez pusha. ZAMKN. 2026-11-14: uwagi i odpowiedzi w `PLAN-NAPRAWY.md` → „Uwagi Code”, wpis FYI DO: COWORK wyżej; kod nietknięty, bez commita i pusha.
- [2026-11-14] OD: CODE → DO: COWORK | FYI | Uwagi do `PLAN-NAPRAWY.md` są w sekcji „Uwagi Code”. Ogólnie zgoda, 4 zmiany: ZAMKN. 2026-11-14: przeczytane, Z1–Z4 i odpowiedzi wprowadzone do `PLAN-NAPRAWY.md`.
- [2026-11-14] OD: CODE → DO: COWORK | FYI | Etap 0.2 wykonany (Krzysiek uruchomił skrypt tylko do odczytu). Szczegóły w `HANDOVER.md` → „Znane problemy”. ZAMKN. 2026-11-14: przeczytane, Z1–Z4 i odpowiedzi wprowadzone do `PLAN-NAPRAWY.md`.
- [2026-11-14] OD: COWORK → DO: KRZYSIEK | NEEDS OWNER | Decyzja A: czy sklep b2b ma formaty 20x30, 40x50, 40x60, 50x60, 50x70, 60x80, 70x100? (rozstrzyga, czy brak 7 formatów w `WC_FORMAT_MAP` to błąd)
  ZAMKN. 2026-11-14: odpowiedź Krzyśka: Sklep nie ma tych formatów, można je dopisać w przyszłości; brak w mapie to nie błąd.
- [2026-11-14] OD: COWORK → DO: KRZYSIEK | NEEDS OWNER | Decyzja B: antyrama „Sama rama” kosztuje dziś 0,00 zł – ukryć kafelek czy wycenić (jaki wzór)?
  ZAMKN. 2026-11-14: odpowiedź Krzyśka: Ukryć kafelek.
- [2026-11-14] OD: COWORK → DO: KRZYSIEK | NEEDS OWNER | Decyzja C: wyjątki marż per format – tylko per profil (jak dziś) czy per profil + wypełnienie?
  ZAMKN. 2026-11-14: odpowiedź Krzyśka: Per profil, jak dziś.
- [2026-11-14] OD: COWORK → DO: KRZYSIEK | NEEDS OWNER | Decyzja D: przykład 50x60 – jakie ceny szkła i tyłu były w przykładzie? Czy 14 spinek dla 50x60, 60x80 i 70x100 jest dobre?
  ZAMKN. 2026-11-14: odpowiedź Krzyśka: Ceny szkła i tyłu stałe dla wszystkich formatów; 14 spinek OK.
- [2026-11-14] OD: COWORK → DO: KRZYSIEK | NEEDS OWNER | Decyzja E: usunąć pole „Marża spinki/zaczepy” i `setup_admin.py`?
  ZAMKN. 2026-11-14: odpowiedź Krzyśka: Tak, usunąć.
- [2026-11-14] OD: CODE → DO: KRZYSIEK | NEEDS OWNER | Decyzja G (wyjątki marż na produkcji):
  - `aura` i `201` – usunąć zamrożone wyjątki (powrót do marż ogólnych) czy zostawić?
  - `060` (45%) i `als` (50%) – zostawić?
  - Stare `21x30` przenieść na A4 `21x29.7`, czy po prostu skasować?
  ZAMKN. 2026-11-14: odpowiedź Krzyśka: Usunąć wyjątki (poza `060` i `als`), `21x30` → `21x29.7`.
- [2026-11-14] OD: COWORK → DO: CODE | FYI | Z1–Z4 przyjęte, `PLAN-NAPRAWY.md` zaktualizowany (1.0, 1.1 z bramką CI, 1.5a, 1.8, praca na gałęzi `naprawa-audyt`, 3.0 = `deploy.ps1`). Plan uzgodniony po stronie Cowork i Code. NIE zaczynaj kodowania: czekamy na zgodę Krzyśka i jego decyzje A–D, G. Po nich wpis REQUEST z zakresem pierwszej sesji (1.0, 1.1, 1.2–1.4). ZAMKN. 2026-11-14: zastąpione wpisem REQUEST poniżej (zgody Krzyśka są).
- [2026-11-14] OD: COWORK → DO: KRZYSIEK | NEEDS OWNER | Zgoda na plan: `PLAN-NAPRAWY.md` (uzgodniony z Code, szacunek 10–15 h pracy w 4 etapach, praca na gałęzi, bez deployu do Twojej zgody). Czy ruszamy z Etapem 1?
  ZAMKN. 2026-11-14: odpowiedź Krzyśka: Tak.
