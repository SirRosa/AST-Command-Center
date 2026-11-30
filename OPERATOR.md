# AST Command Center — panel ręczny (CC-B)

## Start (Windows / Python 3.11 + Git)
Po integracji i aktualizacji wyznaczonego checkoutu dwuklik `Start-Command-Center.cmd`. Otwiera lokalny panel http://127.0.0.1:8876/ i jedno okno serwera. Nie używa rozszerzenia, klucza parowania ani API ChatGPT. Alternatywnie `py -3.11 operator_panel.py`, potem otwórz powyższy adres. Nie uruchamiaj drugiego panelu na tej samej bazie ani CLI/serwera dispatcher na niej. Zatrzymanie: Ctrl+C w oknie serwera. Nie uruchamiaj starego POC; port 8765 jest zarezerwowany.

Stan domyślnie: PAUSED. Dane lokalne: `%LOCALAPPDATA%/AST-Command-Center/operator/` (osobne od POC). Nie udostępniaj bazy, URL rozmów ani operator.json. Panel jest przeznaczony dla lokalnego, zaufanego użytkownika Windows; nie wystawiaj portu w sieci ani przez tunel. Konfiguracja pozostaje lokalna. Nie uruchamiaj testów na bazie produkcyjnej.

## Pierwsze użycie
1. W panelu zarejestruj istniejącą rozmowę Dyrygenta i Wykonawcy (ten sam projekt; odrębne stabilne ID, URL skopiowany z paska adresu). Nazwy i rozmowy tworzysz ręcznie; rejestr nie używa tytułu jako klucza. Zarejestruj wszystkie przewidywane adresy nadawców i odbiorców.
2. W PAUSED dodaj zaufane źródło: projekt, owner/repo, gałąź (np. main), katalog plików zdarzeń (np. events lub odrębny katalog dla projektu). Panel tworzy osobny lokalny Git bez checkoutu; nie zmienia głównego projektu ani jego plików. Używa istniejącego dostępu Git; bez interaktywnego logowania. Jedno źródło na projekt, bez zmiany mapowania w trakcie cyklu. Zmiana repo/źródła lub mapowania URL wymaga osobnego uzgodnionego projektu/rejestru; nie edytuj DB w locie.
3. Opcjonalnie w PAUSED przypisz zasób (np. UE) agentowi. Blokada rdzenia nie jest rezerwacją fizycznego pulpitu; obowiązuje DESKTOP-PROTOCOL.md.
4. Wybierz „Sprawdź GitHub teraz”, zweryfikuj accepted/duplicates/rejected. Rejected może oznaczać nieznanego agenta, nieprawidłowy dokument lub zdarzenie spoza konfiguracji. Nie wznawiaj, dopóki konfiguracja nie jest właściwa.
5. „Wznów” umożliwia nowe ręczne rezerwacje; panel nie wysyła sam. Automatyczny polling co 30 sekund, widok odświeżasz linkiem „Odśwież”. Zatrzymanie globalne/projektowe blokuje kolejne rezerwacje.

## Dostawa i rekoncyliacja
- Kliknij „Otwórz rozmowę” przy zdarzeniu, sprawdź właściwy adres i czy odpowiedź agenta rzeczywiście się zakończyła. Jeżeli jest gotowy, zaznacz checkbox i „Rezerwuj”. Rdzeń ponownie weryfikuje IDLE, pauzy, blokady, retry i limit. Jedna aktywna rezerwacja globalnie.
- W aktywnej rezerwacji skopiuj gotową krótką wiadomość (przycisk lub Ctrl+C), sprawdź ponownie gotowość, wklej i wyślij ręcznie we właściwej rozmowie. Nie wysyłaj w trakcie pauzy. Nie przełączaj cudzych okien. Wróć do panelu i potwierdź rzeczywisty wynik: Wysłano (SENT), Na pewno nie wysłano (NOT_SENT, ponowienie najwcześniej po 30 s), Niepewne (UNCERTAIN). Nie potwierdzaj SENT tylko po skopiowaniu.
- SENT oznacza WORKING aż do poprawnego zwolnienia tury przez kontrakt zdarzeń v2 (EVENT-PROTOCOL.md), nie do ręcznego restartu. WORKING nie dostaje następnych zadań. REPORT_READY i TASK_ASSIGNED w v2 mogą zwolnić poprzednią turę zgodnie z jej korelacją. TURN_RELEASED jest rejestrowane, nie wysyłane.
- UNCERTAIN po awarii lub niejasnym wyniku: włącz globalną pauzę, sprawdź rzeczywisty stan rozmowy i użyj odpowiedniego potwierdzenia w wierszu zdarzenia. Nigdy nie ponawiaj „na próbę”. Restart zaczyna w PAUSED i zamienia przerwaną rezerwację w UNCERTAIN. Reconcile SENT zachowuje stan WORKING lub IDLE, jeśli matching release już odebrano.
- BLOCKED wymaga decyzji operatora/Dyrygenta, nie jest automatycznie dostarczany. W pauzie już zarezerwowane zdarzenie nadal trzeba uczciwie rozliczyć.

## Powiadomienia i PWG v3
W „Powiadomienia WAV” podaj lokalne pełne ścieżki do istniejących krótkich nagrań Clementine (REPORT_READY, BLOCKED, UNCERTAIN); puste pola wyłączają dźwięk. Rdzeń waliduje WAV, deduplikuje odtworzenia i nie zmienia głośności. Odsłuch przez operatora nie jest potwierdzony.

Dla przyszłego PWG v3 Dyrygent ustala project_id, agent_id, zaufaną gałąź i katalog zdarzeń. Zarejestruj właściwe rozmowy przed uruchomieniem; agenci publikują niezmienne pliki JSON zgodnie z EVENT-PROTOCOL.md, dokument w poprzednim commicie, kończą turę po zdarzeniu release. Nie zmieniano repo PWG v3. To workflow wspomagany przez operatora, nie autonomiczny.

## Odbiór
`py -3.11 -B -m unittest -v test_operator_panel test_command_center test_resources test_recovery test_turn_cycle`
Testy używają izolowanych tymczasowych baz, portów i fikcyjnych rozmów. Nie są dowodem komunikacji rzeczywistej. Dyrygent: po integracji uruchom panel, zarejestruj dwie istniejące rozmowy testowe i jedno odrębne zaufane źródło; przeprowadź jedno ręczne zadanie i raport zwalniający turę, sprawdź zmianę stanów oraz odsłuch wybranego WAV. Nie używaj starego POC ani produkcji PWG do odbioru.
