# CC-B — dostawa panelu operatora

Status: DELIVERED / PASS_SCOPED (ręczny panel, fixture; odbiór rzeczywistych rozmów NOT_RUN).

- Gałąź: work/cc-b-operator
- Punkt startu: 5b3b95ec59f7a84457a3d51afe8423b9d13c1e44 (main w chwili rozpoczęcia; kod zgodny z baseline przydziału).
- Commit implementacji: a07c34d2110638be404a6bb306b7bc7e4a0d5071.
- Ostateczny commit kodu: 194e4872c1d06b03482936dd1d9170d2c7744082. Niniejszy raport w następnym commicie.
- Lokalny niezależny klon: D:/0 Sirro/AST-CC-B-operator. Bez zmian wspólnego checkoutu, main, PROGRESS, HANDOFF, rozszerzenia, transportu CC-A, UE lub PWG v3.

## Dostawa

Start-Command-Center.cmd uruchamia lokalny panel na 127.0.0.1:8876, start PAUSED. operator_panel.py używa istniejącego Queue, poll, finish, reconcile, recover oraz play_notices. Rejestr projektów i agentów, konfiguracja zaufanych repozytoriów GitHub (oddzielny Git bez checkoutu), polling 30 s, pauzy, blokady zasobów, historia, ręczna rezerwacja, gotowy prompt i link, potwierdzenia SENT/NOT_SENT/UNCERTAIN, rekoncyliacja wyłącznie w pauzie. Brak automatycznej komunikacji z ChatGPT. Brak wymaganych dodatkowych zależności.

Stan pozostaje lokalny w %LOCALAPPDATA%/AST-Command-Center/operator (operator-queue.sqlite3 i operator.json); blokada OS uniemożliwia uruchomienie drugiej instancji na tej bazie. HTTP wyłącznie loopback, kontrola Host/Origin/CSRF, brak zdalnego dostępu. Przydział event_id do claim jest opcjonalny, zachowuje kolejność kwalifikujących się zadań agenta i nie zmienia zachowania adaptera bez tego argumentu. Start i rejestracja w OPERATOR.md. Własne pliki nie ingerują w popup/background.js ani POC.

## Weryfikacja

Windows Python 3.11, rzeczywiste wykonanie w oddzielnym klonie:
- `py -3.11 -B -m unittest -v test_operator_panel test_command_center test_resources test_recovery test_turn_cycle`: 38/38 PASS, exit 0. 7 nowych przypadków HTTP/rdzenia + 31 regresji. Cykl task1 → report → standalone release → task2; deduplikacja; blokada WORKING; pauzy; resource locks; SENT/NOT_SENT/UNCERTAIN; retry; restart/reconcile; CSRF/origin i stale lease; konfiguracja Git; kolejność; blokada drugiej instancji.
- Po ostatniej zmianie etykiety pauzy: `py -3.11 -B -m unittest -q test_operator_panel`: 7/7 PASS, exit 0.
- Realny read-only GitHub przez nowe źródło panelu na main 5b3b95e, katalog tests/fixtures/events, projekt POC-GITHUB-ONLY: pierwsze pobranie accepted=1 duplicates=0 rejected=1, powtórzenie accepted=0 duplicates=1 rejected=1 (odrzucony fixture innego projektu). Izolowana tymczasowa baza i port. Brak transportu do ChatGPT.
- Chrome headless, oddzielne tymczasowe profile, 1440×1000: zrzuty PAUSED oraz aktywnej rezerwacji z rzeczywistym fixture wyrenderowane i obejrzane. Po korekcie statusu projektu przy pauzie globalnej powtórzono oba zrzuty. Widoczny stan i główne kontrolki poprawne; brak oczywistego nakładania. Dowody lokalne .git/cc-b-final-paused.png i .git/cc-b-final-reserved.png, skrypt QA .git/cc-b-qa.py; tylko fixture. Pierwsza próba zrzutu zakończyła się zbyt wczesnym sprawdzeniem pliku (Chrome Windows uruchamia potomny proces); ponowna próba z oczekiwaniem na PNG zakończyła się poprawnie.
- Nie sprawdzono fizycznego kliknięcia przycisku kopiowania w głównym Chrome ani faktycznego odsłuchu WAV. Obsługa głosu korzysta z istniejącego play_notices, test mock z regresji PASS. Nie zmieniano głośności.
- `git diff --cached --check` bez błędów; ostrzeżenia Git o konwersji LF/CRLF Windows.

## Odbiór przez Dyrygenta

Po integracji jeden konkretny test: uruchomić Start-Command-Center.cmd, zarejestrować dwie istniejące rozmowy testowe i odrębne zaufane źródło, wykonać jedno rzeczywiste ręczne zadanie i raport zwalniający turę, potwierdzić stan, skopiowanie gotowej wiadomości i odsłuch skonfigurowanego WAV. Nie używać starego POC ani produkcji PWG do odbioru. Panel nie rozwiązuje automatycznego transportu (zakres CC-A); widok odświeża operator, rejestracja/tworzenie rozmów i wysyłka pozostają ręczne. Zmiana źródła istniejącego projektu wymaga nowego uzgodnionego rejestru; bez edycji żywej bazy. Nie uruchomiono produkcji ani nie przejęto pulpitu.
