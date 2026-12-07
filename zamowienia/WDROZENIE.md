# Formularze zamówień na b2b.antyramy.eu – wdrożenie (ręczne, robi Krzysiek)

Paczka: `zamowienia\paczka-b2b-zamowienia.zip` (folder `zamowienia/` z `index.html`, `plastik/`, `drewno/`).
Docelowo:
- https://b2b.antyramy.eu/zamowienia/plastik/
- https://b2b.antyramy.eu/zamowienia/drewno/
- https://b2b.antyramy.eu/zamow/ – strona WordPress „Zamówienia” z dwoma przyciskami

b2b.antyramy.eu ma ten sam adres IP co kalk.antyramy.eu (128.204.223.17 = s61.mydevil.net). Konto mydevil i katalog
WordPressa nie są zapisane w dokumentacji – sprawdź w panelu DevilWEB (WWW → b2b.antyramy.eu). Zwykle: `~/domains/b2b.antyramy.eu/public_html/`.

## 1. Wgranie plików
Folder `zamowienia/` ma się znaleźć OBOK `wp-config.php` (w katalogu głównym WordPressa).

**SFTP (FileZilla / WinSCP):** połącz się z `s61.mydevil.net`, wejdź do `domains/b2b.antyramy.eu/public_html/`,
przeciągnij folder `zamowienia` (rozpakowany z paczki).

**albo SSH (z folderu aplikacji w PowerShell):**
```
scp zamowienia\paczka-b2b-zamowienia.zip KONTO@s61.mydevil.net:~/
ssh KONTO@s61.mydevil.net "cd ~/domains/b2b.antyramy.eu/public_html && unzip -o ~/paczka-b2b-zamowienia.zip && rm ~/paczka-b2b-zamowienia.zip"
```
(`KONTO` = login mydevil, pod którym jest b2b.)

Permalinki WordPressa się nie psują: reguły WP w `.htaccess` przepuszczają istniejące pliki i foldery.

## 2. Strona WP „Zamówienia”
1. WP admin → Strony → Dodaj nową. Tytuł: **Zamówienia**. **Slug (bezpośredni odnośnik): `zamow`**.
   - NIE używaj slugu `zamowienia` – ten adres zajmuje folder z formularzami, strona WP by się nie otworzyła.
   - `/zamowienia/` w paczce przekierowuje na `/zamow/`. Jeśli wybierzesz inny slug, popraw dwa adresy w `zamowienia/index.html`.
2. Dodaj blok **Własny HTML** i wklej treść pliku `zamowienia\wp-strona-zamowienia.html`. Opublikuj.
3. Wygląd → Menu (albo Edytor witryny → Nawigacja): dodaj stronę „Zamówienia” do menu głównego
   **między „Współpraca” a „Kontakt”**. Zapisz.

## 3. Sprawdzenie po wgraniu
- Otwórz oba adresy formularzy: zdjęcia ramek się wyświetlają, przełącznik „Plastik | Drewno” przenosi między formularzami.
- Wpisz kilka ilości → sumy i „Cena orientacyjna” się zmieniają.
- „Kopiuj zamówienie” → komunikat „Skopiowano”; „Otwórz klienta poczty” otwiera maila do biuro@antyramy.eu.
- https://b2b.antyramy.eu/zamowienia/ przenosi na stronę „Zamówienia”.

## Zmiana cen
Ceny są zrzutem z kalkulatora (plastik 2026-12-06, drewno 2026-12-07) wpisanym w `FRAMES` w `index.html`.
Po zmianie marż/cen w kalkulatorze trzeba je przepisać ręcznie i wgrać ponownie (decyzja #016 w `DECISIONS.md`).
