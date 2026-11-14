# KALK_ANTYRAMY – handover

**Ostatnia aktualizacja:** 2026-11-14
**Wersja produkcyjna:** v2 – https://kalk.antyramy.eu (s61, wdrażana przez GitHub Actions po pushu na `main`)

## Stan obecny
### ✅ Działa
- Kalkulator 17 formatów, 5 wypełnień, 4 kategorie, passe-partout.
- Antyramy wg nowej formuły: pole·(wypełnienie + tył) + spinki + zaczepy, 4 marże per wypełnienie (`margin_ant_*`, panel → „Marże antyram (%)”) – wdrożone 2026-10-27.
- Wydruk wyceny: 1 strona A4, jasne kolory także w ciemnym motywie, nagłówek wydruku; nazwa pliku PDF wg wyceny (`antyrama_szklo`, `drewno_a123` …).
- Panel admina: ustawienia, profile, marże per format (bez antyram), backup ZIP, zmiana hasła, upload zdjęć.
- Synchronizacja cen do WooCommerce (b2b.antyramy.eu), produkty variable i simple – liczona tą samą funkcją co strona.
- PWA.

### 🔧 W trakcie
- Produkcja po nowej formule antyram: marże antyram na produkcji (2026-11-14) to szkło 55, szkło AR 55, pleksa 50, pleksa AR 55. Pleksa może być jeszcze domyślna – Krzysiek potwierdza. Sklep ma jeszcze stare ceny antyram: synchronizacja niewykonana, a żaden profil antyram nie ma powiązań z WC.
- Migracja wg `C:\Claude\STAN-MIGRACJI.md` – zrobione tylko pliki schematu.

### 🐛 Znane problemy
- Przykład kontrolny ze zlecenia (50x60 szkło: 12.32 / 24.64 / 30.31) nie zgadza się z formułą – z formuły wychodzi 12.92 / 25.84 / 31.78 (różnica 0,60 zł = 5 spinek). Do potwierdzenia przez Krzyśka, czy liczba spinek dla 50x60 jest dobra.
- Pole „Marża spinki/zaczepy” w panelu nic już nie zmienia (działało tylko na antyramy).
- `api/auth.py` ma stałą sól hasła w kodzie (`SALT`) – do rozważenia przeniesienie do `.env`.
- Testy w `temp/` są poza repo (`temp/` w `.gitignore`) – istnieją tylko na tym komputerze.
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
0. Audyt: plan naprawy zatwierdzony 2026-11-14 (`PLAN-NAPRAWY.md`, decyzje w `DECISIONS.md` #009–#012). Start: Etap 1, sesja 1 (1.0, 1.1, 1.2–1.4) na gałęzi `naprawa-audyt`. Otwarte: decyzja F (stare hasło v1 w historii gita).
1. Panel → „Marże antyram (%)”: wpisać 4 marże; sprawdzić ceny zakupu; sprawdzić wycenę antyram na stronie.
2. Ręcznie „Synchronizuj” profile antyram (4 wypełnienia) do WooCommerce.
3. Potwierdzić przykład kontrolny 50x60 (liczba spinek) – ewentualnie poprawić `FORMATS_CONFIG`.
4. Sprawdzić na produkcji wydruk i nazwę PDF z prawdziwą listwą (drewno/alu) – lokalna baza nie ma aktywnych profili.
5. Decyzja: usunąć czy zostawić pole „Marża spinki/zaczepy”; przenieść testy z `temp/` do repo (np. `tests/`, już wykluczone z deployu)?
6. Migracja: FIRMOWA → `apps\FIRMOWE\KALK_ANTYRAMY`, origin `D:\Repozytoria\git\kalk_antyramy.git`, obecny GitHub jako remote `github`; `deploy.ps1` zamiast GitHub Actions; `README.md`, `.env.example`.

## Ważne do zapamiętania
- Push na GitHub = natychmiastowy deploy (GitHub Actions, ok. 40–80 s). Deploy NIE nadpisuje `data/` ani `public/static/images/` na serwerze.
- Passenger: restart przez `touch tmp/restart.txt passenger_wsgi.py`.
- Klucze formatów: `21x29.7` i `29.7x42` (kropka); WooCommerce używa przecinka (`21x29,7`) – mapowanie w `wc_sync.py`.
- Kopia lokalnej bazy sprzed nowej formuły: `data/backup-przed-nowa-formula.db` (poza repo).
- Konta: mydevil s61 użytkownik `Pluszek`, domena kalk.antyramy.eu; GitHub `biuro-ship-it/kalk.antyramy`. Hasła w `secret/` – bez haseł tutaj.

## Historia sesji
- **2026-11-14** – Audyt 4-obszarowy (bezpieczeństwo, ceny, crash test, frontend/deploy), raport `AUDYT-2026-11-14.md`; założone `INBOX.md`, `README.md`, `.env.example`; wyzwalacze INBOX w `CLAUDE.md`. Bez zmian w kodzie.
- **2026-10-27** – Pliki schematu; naprawa wydruku (puste strony w ciemnym motywie, nagłówek); `data/` w `.gitignore`; nowa formuła antyram z 4 marżami per wypełnienie (wdrożona); nazwa pliku PDF wg wyceny.
- **2026-07-30** – Porządki: `secret/` w `.gitignore`, testy przeniesione do `temp/`.
- **2026 (lato)** – Wypełnienia antyrefleks (szkło, plexi), format A3 29.7x42, sync WC dla produktów simple.
- **2026 (lato)** – Synchronizacja cen z WooCommerce b2b.antyramy.eu.
- **2026-06** – v2: FastAPI + SQLite + panel admina, deploy na s61.
