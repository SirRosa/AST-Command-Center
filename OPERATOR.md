# AST Command Center — panel ręczny (CC-B)

## Start (Windows / Python 3.11 + Git)
Po integracji i aktualizacji wyznaczonego checkoutu dwuklik `Start-Command-Center.cmd`. Otwiera lokalny panel http://127.0.0.1:8876/ i jedno okno serwera. Nie używa rozszerzenia, klucza parowania ani API ChatGPT. Alternatywnie `py -3.11 operator_panel.py`, potem otwórz powyższy adres. Nie uruchamiaj drugiego panelu na tej samej bazie ani niezależnego CLI/serwera dispatcher na niej; zatwierdzone scoped CLI agentów korzysta z tej samej bazy zgodnie z DEC-010. Zatrzymanie: Ctrl+C w oknie serwera. Nie uruchamiaj starego POC; port 8765 jest zarezerwowany.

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


## DEC-010 — jedna sesja uprawnień, zwykła praca wielu agentów

Tryb **MANUAL_ONLY**. Helpery po zaakceptowaniu i wdrożeniu przypiętego commita: operator_workflow.py (wyłącznie operator), agent_session.py (wywołanie istniejącego agent_control.py). Używają dokładnie tej samej bazy i panelu, bez drugiego serwera, kolejki lub monitorowania czatów. Nie powtarzaj ręcznego P01 ani nie twórz nowych rozmów, jeśli dotychczasowe są właściwe. Polecenia poniżej to instrukcja dla przyszłego autoryzowanego wdrożenia, nie zgoda na uruchomienie produkcji.

### A. Raz na sesję — operator

1. W istniejącym panelu zarejestruj poprawne rozmowy i jedno zaufane źródło na każdy projekt, jeżeli jeszcze nie są zarejestrowane. Włącz pauzę globalną, rozlicz niepewne rezerwacje i zakończ uzgodnienia źródeł/mapowań. Nie uruchamiaj drugiego panelu.
2. Przygotuj lokalny plik JSON (poza repozytorium), np. %TEMP%\cc-session.json. Wpisz tylko zatwierdzone logiczne identyfikatory, działania, odbiorców i typy zdarzeń. Przykład fikcyjny, nie rzeczywiste uprawnienia:

~~~json
{
  "session": "SESSION-01",
  "ttl_minutes": 120,
  "grants": [
    {"project":"P","agent":"C","role":"coordinator","actions":["status","send"],
     "recipients":["W"],"event_types":["TASK_ASSIGNED","TURN_RELEASED"]},
    {"project":"P","agent":"W","role":"worker","actions":["status","send"],
     "recipients":["C"],"event_types":["REPORT_READY","CHECKPOINT_READY","TURN_RELEASED","BLOCKED"]}
  ]
}
~~~

3. W PowerShell w wyznaczonym checkoutcie:

~~~powershell
py -3.11 -B .\operator_workflow.py provision --plan "$env:TEMP\cc-session.json" --approve
py -3.11 -B .\operator_workflow.py audit --session SESSION-01
~~~

Operator zatwierdza pełny zakres jednorazowo; wynik PROVISIONED zawiera wyłącznie logiczne role, dozwolone działania i czas wygaśnięcia (Unix UTC). Jeden identyfikator sesji jest niepowtarzalny. Maks. 64 jawnie wymienione role na sesję, 1–720 minut, limit istniejącej polityki 256 grantów; brak domyślnych uprawnień i automatycznego odnowienia. Stare granty są zachowane; kolizja projekt/agent z dowolnym istniejącym grantem (również wygasłym) jest odrzucana. Nie zastępuj nieznanych grantów. Dla status-only użyj actions=["status"], recipients=[] i event_types=[]. Obecny helper ogranicza się do status/send; nie nadaje resume, telemetry, pause, create, claim, finish ani reconcile. Managed-generation nieobsługiwane: marker zarządzanego projektu odrzucany, nawet przy niedostępnych tabelach. 

4. Agentom podaj raz tylko identyfikatory SESSION-01, P, własny agent_id, zatwierdzony checkout i instrukcję B. Nie podawaj zawartości credential ani lokalnego URL. Wznów panel, kiedy rzeczywiście można realizować pracę. Nie przekazuj agentom polecenia provision/revoke ani uprawnień operatora.

Poświadczenia: osobny katalog agent-session-<hash> pod istniejącym lokalnym operator home, ACL Windows bieżący użytkownik i SYSTEM (dziedziczenie katalogu wyłączone), weryfikowane przed publikacją i przy wywołaniu. Przechowywane lokalnie losowe tokeny, nie w Git, argv, środowisku ani komunikacie. Zatwierdzony agent wybiera swój lokalny plik przez logiczny lokator sesji/roli; helper przekazuje jego uchwyt jako stdin do istniejącego CLI. Lokator nie jest uwierzytelnieniem sam w sobie. Osoby/procesy na tym samym koncie Windows są zaufane; ACL nie izoluje agentów od siebie ani od administratora. Nie używaj dla niezaufanych współdzielących to konto. Polityka agent-access.json jest jedyną władzą; chroniony manifest sesji przechowuje tylko metadane/grant i odciski dla audytu i cofnięcia. Nie skanuj ani nie odczytuj plików poświadczeń w czacie. Operator home i ścieżki nadrzędne muszą pozostawać zaufane i lokalne.

### B. Rutyna agenta — bez ponownego provisioningu

Przez ReMCP start_process na uprawnionym urządzeniu Windows wywołaj wskazany, zaakceptowany checkout. Poniższe polecenia zakładają bieżący katalog checkoutu; w ReMCP użyj pełnej, poprawnie ujętej w cudzysłów ścieżki do agent_session.py. Nie wstawiaj credential do komendy, nie uruchamiaj panelu ani procesu stałego. Jeśli proces jeszcze działa, użyj read_process_output z tym samym PID; nie uruchamiaj ponownie w celu odebrania wyniku.

~~~powershell
py -3.11 -B .\agent_session.py --session SESSION-01 --project P --agent C status
py -3.11 -B .\agent_session.py --session SESSION-01 --project P --agent C send --recipient W --event-id task1 --correlation-id task-turn1 --commit FULL_TASK_EVENT_SHA
py -3.11 -B .\agent_session.py --session SESSION-01 --project P --agent W send --recipient C --event-id report1 --correlation-id report-turn1 --release-correlation-id task-turn1 --commit FULL_REPORT_EVENT_SHA
py -3.11 -B .\agent_session.py --session SESSION-01 --project P --agent C send --recipient W --event-id release1 --correlation-id release-turn1 --release-correlation-id report-turn1 --commit FULL_RELEASE_EVENT_SHA
~~~

FULL_*_SHA oznacza pełne, zweryfikowane 40 znaków SHA **commita pliku zdarzenia**, nie dokumentu. Repozytorium i ścieżka pliku zdarzenia wynikają z istniejącego zaufanego źródła, nie trzeba ich przekazywać agentowi za każdym razem. Najpierw commit dokumentu, następnie immutable JSON v2 zgodnie z EVENT-PROTOCOL.md; event_id odpowiada nazwie JSON. Dla ostatniej komendy typ TURN_RELEASED, release_turn=true, requires_user=false; tylko rejestracja RECORDED, nie wiadomość do W. Jeśli C nadaje kolejne zadanie, może użyć TASK_ASSIGNED z release_correlation_id poprzedniej tury C i nowym correlation_id odbiorcy; nie trzeba osobnej wiadomości release. Nie zwalniać niepotwierdzonej tury.

Wynik EXIT 0 / ACCEPTED lub DUPLICATE = przyjęcie zdarzenia, nie dostawa. FOUND/status pokazuje stan kolejki, nie rzeczywistą gotowość. EXIT 2 / REJECTED: nie obchodź uprawnień. Sprawdź dozwolony status lub zgłoś operatorowi; podczas równoległego wycofania grantów przyjęcie i odczyt mogą mieć różny wynik. Nie wykonuj automatycznych ponowień dostawy; deduplikacja dotyczy tej samej niezmiennej referencji Git. Po zdarzeniu zwalniającym zakończ turę; nie nasłuchuj.

### C. Jedyna rutynowa ręczna czynność — dostawa w istniejącym panelu

Operator otwiera właściwą rozmowę, sprawdza aktualną gotowość, potwierdza i rezerwuje zdarzenie, kopiuje i przekazuje przygotowane powiadomienie, następnie potwierdza faktyczny wynik w panelu. Nie potrzeba dodatkowego czatu z CC-C, nowej konfiguracji ani grantów per zadanie/raport. W stanie niepewnym UNCERTAIN i rekoncyliacja w pauzie; brak automatycznego resend. Nie oznaczaj SENT na podstawie samego Git/QUEUED, zaznaczenia gotowości lub skopiowania. Przy końcowym raporcie odbiorca publikuje TURN_RELEASED, jeśli naprawdę kończy turę. Panel zachowuje dotychczasowe bramki i historię.

### D. Koniec sesji, zmiana uprawnień lub awaria

Włącz globalną pauzę panelu. Rozlicz dostawę w locie niezależnie (helper nie zmienia zdarzeń, stanu tury, lease, blokady ani źródła). Operator uruchamia:

~~~powershell
py -3.11 -B .\operator_workflow.py revoke --session SESSION-01 --approve
py -3.11 -B .\operator_workflow.py audit --session SESSION-01
~~~

REVOKED usuwa wyłącznie dokładne granty tej sesji z istniejącej polityki i jej credential files, zachowuje lokalny manifest audytu; można powtórzyć cofnięcie, lecz nie provisioning tego ID. Expiry jest sprawdzane przez istniejący CLI i wrapper, nie wymaga listenera, nie usuwa automatycznie plików; jawnie cofnij wygasłą sesję. ACTIVE_POLICY w audycie oznacza obecność pasującej polityki/zakresu i pliku, nie weryfikację zawartości tokenu ani gotowość rozmowy. NO_AUTHORITY, EXPIRED, CONFLICT, SCOPE_CHANGED, CREDENTIAL_MISSING lub CONFLICT_OR_SCOPE_UNAVAILABLE nie są zgodą na działanie. Jeśli potrzebna nowa sesja, po cofnięciu zatwierdź nowy plan i nowe ID. Nie modyfikuj istniejącego manifestu, polityki czy pliku ręcznie w trakcie pracy. Grant spoza helpera nie jest przejmowany. Zmienione mapowanie lub źródło blokuje wrapper; najpierw cofaj sesje, potem zmieniaj źródło/route w pauzie i wydawaj nową zgodę. Helpery serializują edycję polityki w transakcji istniejącej bazy, z atomową podmianą pliku. Zewnętrzny plik polityki nie jest częścią transakcji SQLite; niezależna zmiana plików, rejestru lub ręczne edytowanie źródła w trakcie wywołania nie jest wspierane. W razie przerwania sprawdź audyt i politykę jako operator w pauzie: manifest publikowany przed grantem, grant cofany przed usunięciem credential. Osierocony plik bez grantu nie daje uprawnienia; jeśli brak kompletnego manifestu, ustal dokładnego właściciela, brak grantu i usuń tylko osierocony katalog po weryfikacji. Nie usuwaj masowo innych katalogów/polityki. Na przyszłym wdrożeniu korzystaj z uzgodnionego, zweryfikowanego checkoutu; nie testuj na rzeczywistych danych bez osobnego przydziału.

**Granice:** scope CLI nie ogranicza zaufanego legacy pollera GitHub — publikuje się tylko zatwierdzone zdarzenia w zaufanym katalogu. Zaufany operator i autorzy Git pozostają granicą; nie twierdzimy, że cofnięcie grantu usuwa wcześniej przyjęte zdarzenia lub uniemożliwia legacy polling. Managed-generation pozostaje poza zakresem. Real readiness UNKNOWN_BLOCKED, auto transport NOT_RUN, żadnej automatycznej komunikacji, tworzenia chatów ani obliczania zużycia kontekstu. Testy fixture, nie powtórka P01. 

## Odbiór
`py -3.11 -B -m unittest -v test_operator_panel test_command_center test_resources test_recovery test_turn_cycle`
Testy używają izolowanych tymczasowych baz, portów i fikcyjnych rozmów. Nie są dowodem komunikacji rzeczywistej. P01 jest już zaakceptowany w DEC-010; nie powtarzaj rzeczywistego pilota bez nowej decyzji i materialnego powodu. Test DEC-010: py -3.11 -B -m unittest -v test_operator_workflow (tylko izolowane Windows fixture).
