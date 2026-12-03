# AST Command Center — panel ręczny (CC-B)

## Start (Windows / Python 3.11 + Git)
Po integracji i aktualizacji wyznaczonego checkoutu dwuklik `Start-Command-Center.cmd`. Otwiera lokalny panel http://127.0.0.1:8876/ i jedno okno serwera. Nie używa rozszerzenia, klucza parowania ani API ChatGPT. Alternatywnie `py -3.11 operator_panel.py`, potem otwórz powyższy adres. Nie uruchamiaj drugiego panelu na tej samej bazie ani CLI/serwera dispatcher na niej. Zatrzymanie: Ctrl+C w oknie serwera lub w aktualnym panelu ręcznym, po włączeniu PAUSED i rozliczeniu aktywnych/niepewnych tur, formularz „Zatrzymaj panel”. Formularz używa tych samych zabezpieczeń Origin/Host/CSRF; nie zmienia uprawnień, nie uruchamia aktualizacji i nie dotyka Chrome. Odpowiedź HTTP potwierdza rozpoczęcie zamykania, nie zakończenie procesu; przed podmianą kodu sprawdź wyjście procesu i zwolnienie blokady home. Nie uruchamiaj starego POC; port 8765 jest zarezerwowany.

Stan domyślnie: PAUSED. Dane lokalne: `%LOCALAPPDATA%/AST-Command-Center/operator/` (osobne od POC). Nie udostępniaj bazy, URL rozmów ani operator.json. Panel jest przeznaczony dla lokalnego, zaufanego użytkownika Windows; nie wystawiaj portu w sieci ani przez tunel. Konfiguracja pozostaje lokalna. Nie uruchamiaj testów na bazie produkcyjnej.

## Pierwsze użycie
1. W panelu zarejestruj istniejącą rozmowę Dyrygenta i Wykonawcy (ten sam projekt; odrębne stabilne ID, URL skopiowany z paska adresu). Nazwy i rozmowy tworzysz ręcznie; rejestr nie używa tytułu jako klucza. Zarejestruj wszystkie przewidywane adresy nadawców i odbiorców.
2. W PAUSED dodaj zaufane źródło: projekt, owner/repo, gałąź (np. main), katalog plików zdarzeń (np. events lub odrębny katalog dla projektu). Panel tworzy osobny lokalny Git bez checkoutu; nie zmienia głównego projektu ani jego plików. Używa istniejącego dostępu Git; bez interaktywnego logowania. Jedno źródło na projekt, bez zmiany mapowania w trakcie cyklu. Zmiana repo/źródła lub mapowania URL wymaga osobnego uzgodnionego projektu/rejestru; nie edytuj DB w locie.
3. Opcjonalnie w PAUSED przypisz zasób (np. UE) agentowi. Blokada rdzenia nie jest rezerwacją fizycznego pulpitu; obowiązuje DESKTOP-PROTOCOL.md.
4. Wybierz „Sprawdź GitHub teraz”, zweryfikuj accepted/duplicates/rejected. Rejected może oznaczać nieznanego agenta, nieprawidłowy dokument lub zdarzenie spoza konfiguracji. Nie wznawiaj, dopóki konfiguracja nie jest właściwa.
5. „Wznów” umożliwia nowe ręczne rezerwacje; panel nie wysyła sam. Automatyczny polling co 30 sekund, widok odświeżasz linkiem „Odśwież”. Zatrzymanie globalne/projektowe blokuje kolejne rezerwacje.

## Dostawa i rekoncyliacja
- Karta „Następne zadanie” pokazuje najwcześniejszy dopuszczalny kandydat według reguł Queue.claim (projekt, zdarzenie, adresat, zadanie, korelacja i dokładny pin dokumentu). To podgląd bez rezerwacji i bez pomiaru gotowości; przy aktywnym claim, pauzie, niepewności lub braku dopuszczalnego zdarzenia karta nie sugeruje wysyłki. Istniejące operacje w tabeli i reguły claim pozostają bez zmian. Kliknij „Otwórz rozmowę” przy zdarzeniu, sprawdź właściwy adres i czy odpowiedź agenta rzeczywiście się zakończyła. Jeżeli jest gotowy, zaznacz checkbox i „Rezerwuj”. Rdzeń ponownie weryfikuje IDLE, pauzy, blokady, retry i limit. Jedna aktywna rezerwacja globalnie.
- W aktywnej rezerwacji skopiuj gotową krótką wiadomość (przycisk lub Ctrl+C), sprawdź ponownie gotowość, wklej i wyślij ręcznie we właściwej rozmowie. Nie wysyłaj w trakcie pauzy. Nie przełączaj cudzych okien. Wróć do panelu i potwierdź rzeczywisty wynik: Wysłano (SENT), Na pewno nie wysłano (NOT_SENT, ponowienie najwcześniej po 30 s), Niepewne (UNCERTAIN). Nie potwierdzaj SENT tylko po skopiowaniu. Checkbox i wybór wyniku to jawna deklaracja operatora, nie niezależny dowód odbioru ani zakończenia tury.
- SENT oznacza WORKING aż do poprawnego zwolnienia tury przez kontrakt zdarzeń v2 (EVENT-PROTOCOL.md), nie do ręcznego restartu. WORKING nie dostaje następnych zadań. REPORT_READY i TASK_ASSIGNED w v2 mogą zwolnić poprzednią turę zgodnie z jej korelacją. TURN_RELEASED jest rejestrowane, nie wysyłane.
- UNCERTAIN po awarii lub niejasnym wyniku: włącz globalną pauzę, sprawdź rzeczywisty stan rozmowy i użyj odpowiedniego potwierdzenia w wierszu zdarzenia. Nigdy nie ponawiaj „na próbę”. Restart zaczyna w PAUSED i zamienia przerwaną rezerwację w UNCERTAIN. Reconcile SENT zachowuje stan WORKING lub IDLE, jeśli matching release już odebrano.
- BLOCKED wymaga decyzji operatora/Dyrygenta, nie jest automatycznie dostarczany. W pauzie już zarezerwowane zdarzenie nadal trzeba uczciwie rozliczyć.

## Deklaracja odbiorcy — wyłącznie fixture (DEC-005)
W odizolowanym teście z jawnym przekazaniem FixturePreview do konstruktora panel pokazuje odrębnie deklarację ODEBRANE i stan końcowy GOTOWE/BLOKER albo UNKNOWN. Dane pochodzą z przypiętych lokalnych plików i zaufanego manifestu testowego; identyczne duplikaty nie tworzą kolejnego statusu, błędy są widoczne. To tylko podgląd: nie potwierdza dostawy, gotowości ani końca tury, nie zmienia kolejki i nie rozlicza deklaracji operatora. Brak włączenia w zwykłym runtime, konfiguracji, CLI lub HTTP. Testy: `python -B -m unittest -v test_operator_panel.RecipientPreviewTests`.

## Powiadomienia i PWG v3
W „Powiadomienia WAV” podaj lokalne pełne ścieżki do istniejących krótkich nagrań Clementine (REPORT_READY, BLOCKED, UNCERTAIN); puste pola wyłączają dźwięk. Rdzeń waliduje WAV, deduplikuje odtworzenia i nie zmienia głośności. Odsłuch przez operatora nie jest potwierdzony.

Dla przyszłego PWG v3 Dyrygent ustala project_id, agent_id, zaufaną gałąź i katalog zdarzeń. Zarejestruj właściwe rozmowy przed uruchomieniem; agenci publikują niezmienne pliki JSON zgodnie z EVENT-PROTOCOL.md, dokument w poprzednim commicie, kończą turę po zdarzeniu release. Nie zmieniano repo PWG v3. To workflow wspomagany przez operatora, nie autonomiczny.

## Odbiór
`py -3.11 -B -m unittest -v test_operator_panel test_command_center test_resources test_recovery test_turn_cycle`
Testy używają izolowanych tymczasowych baz, portów i fikcyjnych rozmów. Nie są dowodem komunikacji rzeczywistej. Dyrygent: po integracji uruchom panel, zarejestruj dwie istniejące rozmowy testowe i jedno odrębne zaufane źródło; przeprowadź jedno ręczne zadanie i raport zwalniający turę, sprawdź zmianę stanów oraz odsłuch wybranego WAV. Nie używaj starego POC ani produkcji PWG do odbioru.


## Globalny budżet tur — kandydat CC-A5 (fixture / ręcznie nadzorowany)

Nowy strażnik działa w tej samej bazie Queue; nie jest drugim dispatcherem.
Nie zmienia istniejącej instalacji V017 ani nie uruchamia żadnej rozmowy.
Przed przyszłym autonomicznym pilotażem wymagany jest jego odbiór i
wyłączny aktualny checkout wszystkich klientów bazy. Nie mieszaj starego
kodu z bazą, na której włączono strażnik. Dodatkowe transakcyjne blokady
SQLite odrzucają zwykły claim starszego kodu bez rezerwacji, usunięcie
wciąż zajętego zasobu oraz wznowienie przy zatrzaśniętym ograniczeniu
usługi. Nie zastępują wyłączności procesu i nie stanowią bariery wobec
uprawnionego właściciela pliku bazy. Domyślne legacy/manual-only pozostaje
niezmienione; nie uznawaj wyłączonego strażnika za gotowość autonomiczną.

Panel ma teraz sekcję „Budżet tur”, działającą na jego istniejącej bazie
`operator-queue.sqlite3`, z konfiguracją ról, rozliczeniem i trwałą pauzą
po ograniczeniu usługi. Do obsługi panelu używaj tych formularzy; nie
uruchamiaj drugiego procesu na jego bazie. Dla niezależnego, wyłącznego,
rozliczonego checkoutu CLI (najpierw izolowanego) wymagany jest jawny plik
istniejącej bazy: `command_center.py --queue-db <dokładny-plik-Queue.sqlite3>`.
Samo `--home` nie identyfikuje bazy panelu i nie jest wystarczające.
CLI nie utworzy nowej bazy w ramach polecenia budżetowego:

- `budget-role PROJECT AGENT conductor|executor|tester` — przypisanie ról
  zarejestrowanym członkom. Nadawca techniczny bez roli nie może dostać tury.
- `budget-enable --max-active 6 --confirmed` — globalnie do sześciu (można mniej);
  role maks. 1/4/1 łącznie we wszystkich projektach, nie per projekt.
- `budget-status` — stan budżetu i rezerwacje bez adresów rozmów.
- `budget-manual-start PROJECT AGENT CORRELATION TASK --confirmed` —
  przed ręcznym uruchomieniem zarejestrowanego członka zespołu. Zarezerwuj
  świeżą korelację i tę samą wartość przekaż w rzeczywistej turze; w razie
  odmowy rezerwacji nie wysyłaj. Prywatne niezależne rozmowy nie podlegają
  rejestracji. Nie uruchamiaj drugi raz tej samej niepewnej tury.
- `budget-confirm-end PROJECT AGENT CORRELATION --confirmed` — dopiero po
  dokładnym release v2 (ta sama korelacja i zadanie), rozliczonej dostawie
  oraz niezależnym sprawdzeniu, że rzeczywista tura przestała generować.
  Sam commit, czas lub IDLE nie zwalniają miejsca ani zasobu.
- `budget-manual-cancel PROJECT AGENT CORRELATION --confirmed` — wyłącznie
  w PAUSED po pozytywnym ustaleniu, że zarezerwowany ręczny start nie miał
  efektu. Zwykłe niepewne zadania nadal rozlicza istniejące reconcile.
- `service-limit` — trwała globalna pauza po rzeczywistym sygnale limitu.
  `service-clear --confirmed` dopiero po niezależnym potwierdzeniu ustania
  ograniczenia; pozostawia PAUSED. Oddzielne `resume` to świadoma decyzja,
  nie automatyczne ponowienie. Nie obchodź ograniczenia inną kartą/chatem.

Rezerwacja powstaje atomowo w istniejącym Queue.claim, także dla resume i
jawnej zarządzanej tury fixture; ręczny start korzysta z tego samego budżetu.
Po restarcie niepewna rezerwacja pozostaje zajęta. Zmiana ról i przejęcie
rozmowy nie są dopuszczalne dla nierozliczonego agenta. Dla aktywowanego
strażnika panel pokazuje REZERWACJA obok logicznego IDLE do czasu końcowego
potwierdzenia; nie jest to gotowość. Stan widoczny jest też w budget-status.
Aktualny monitor fixture przyjmuje wyłącznie jawny, świeży i tożsamościowo
zweryfikowany sygnał SERVICE_LIMIT. Istniejący fixture-only lifecycle rezerwuje również miejsce przy PREPARED
przed przygotowaniem następcy; rezerwacja pozostaje przy niepewności i
znika dopiero przy atomowym cutover po potwierdzonym bootstrapie i
nieaktywności albo anulowaniu po stwierdzeniu braku skutku. Nie można jej
zwolnić zwykłym release ani anulowaniem ręcznego startu. PREPARED w pauzie
nie zezwala na wysłanie wiadomości. Automatyczna live detekcja końca
generacji/ograniczenia oraz rzeczywiste tworzenie i bootstrap/handoff
wymagają późniejszej weryfikacji transportu; nie są dowiedzione tym pakietem.


## SELF_HOSTING_FIRST — wspólna kolejka i istniejące wejścia

Dla członków zespołu korzystających z istniejącej bazy operatora stosuj
jawny tryb **scoped**, z wcześniej autoryzowanym lokalnym poświadczeniem
przekazanym na standardowe wejście zgodnie z kontraktem agent_control.py.
Nie przekazuj poświadczenia w argumentach, logach lub repozytorium.

- `send_message.py --scoped --home <operator-home> --recipient ... --event-id ... --correlation-id ... --repository ... --commit ... --path ... [--release-correlation-id ...]`
- `resume_agent.py --scoped --home <operator-home> reserve --recipient ... --event-id ... --correlation-id ... --repository ... --commit ... --path ... --release-correlation-id ...`
- `resume_agent.py --scoped --home <operator-home> status --release-correlation-id ...`
- `resume_agent.py --scoped --home <operator-home> cancel --release-correlation-id ... --reason ...`

Wszystkie powyższe wywołania delegują do istniejącego agent_control, który
wyprowadza tożsamość z przyznanego poświadczenia i nie tworzy drugiej bazy.
Nie podawaj project/sender z argumentów: tożsamość jest z grantu. Tryb bez
`--scoped` pozostaje starszym wejściem zaufanego operatora dla legacy DB,
nie dla wspólnego runtime zespołu.

Monitor fixture może teraz korzystać z niezależnego jawnego
FixtureTurnEnd dla konkretnego odebranego eventu, korelacji, trwale
przypiętej generacji i trasy. Dopiero zgodny świeży dowód nieaktywności
po rozliczonej dostawie i release zwalnia rezerwację w tej samej Queue.
Zmiana generacji pomiędzy zakończeniem tury a promocją wznowienia
unieważnia zamiar. W trybie tym niepewna wysyłka zatrzymuje dyspozytor.
Nie ma włączonego źródła rzeczywistych obserwacji ani live runtime:
adapter i niezależne potwierdzenie w testach są syntetyczne. Nie
uznawać tej implementacji za odbiór rzeczywistego SELF_HOSTING.


Dla dokładnie przypiętej rezerwacji guarded fixture żądanie checkpointu,
które nadejdzie przed rozliczeniem odbioru, zapisuje się atomowo jako
`AWAITING_RECEIPT` (w tej samej kolejce i tabeli żądań). Jest to przyjęcie
metadanych, nie odbiór ani zezwolenie na wysyłkę. Dopiero rzeczywiste
rozliczenie poprzedniego zdarzenia jako DELIVERED, poprawny release
oraz osobne potwierdzenie końca tury i gotowości umożliwiają promocję.
Niepewne wysłanie pozostaje w pauzie; restart, upływ czasu i sam
checkpoint nie rozliczają go. Anulowanie/handoff/zmiana generacji
unieważniają oczekujący zamiar. Starsze lub live trasy bez takiego
powiązania nadal odrzucają niepotwierdzoną turę.


## SELF_ADDRESS — rejestracja i rozliczenie początkowej tożsamości

Scalony moduł CC-E udostępnia w istniejącym uwierzytelnionym `agent_control status`
wyłącznie logiczną generację i nieprzezroczysty route_id. BOUND oznacza
powiązanie grantu z rejestrem, nie potwierdzenie gotowości rozmowy.
Nie ma automatycznego wykrywania tożsamości aktualnego czatu.

W wewnętrznym, jawnym trybie fixture InitialAddress zapisuje przed
odczytem capture atomową intencję PREPARED w istniejącym lifecycle i
rezerwację w tym samym budżecie roli/globalnym. Bez zastępczego URL lub
agenta IDLE. Rejestracja po zgodnym, niezależnym dowodzie completion
rozlicza tę rezerwację i aktywuje wpis w jednej transakcji. Nieznany
wynik i wyłączny restart właściciela oznaczają UNCERTAIN, zachowanie
rezerwacji oraz pauzę. Anulowanie wymaga niezależnego potwierdzenia
braku skutku; anulowany request/generation nie są ponawiane.
Moduł przeglądarkowy self_address.js pozostaje nieaktywnym źródłem,
poza przypiętym payloadem V017. Brak podłączenia rzeczywistych źródeł
autoryzacji, capture, receipt/inactivity i provisioningu grantu. Nie
ma polecenia CLI/HTTP uruchamiającego tę ścieżkę ani zgody na instalację.
