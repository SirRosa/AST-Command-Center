# AST Command Center

**Status:** MVP 0.3 — CHAT-ONLY / TRANSPORT_FIRST (DEC-012) — 2026-12-01. Dyrygent CC-3 handoff. T03 actual MV3 background one-way communication independently accepted (CC-D2); reciprocal UI delivery NOT_RUN at last inspected refs, autonomous readiness UNKNOWN_BLOCKED. C2 bridge 17/17 Windows fixture tests PASS, actual worker wiring pending. Accepted base regression 332/332 + HTTP/Service Worker. Production MANUAL_ONLY; prioritize reverse proof and minimal integration, other work frozen. Current assignments: [DEC-012](tasks/CC-DEC-012.md), [PROGRESS.md](PROGRESS.md), [HANDOFF.md](HANDOFF.md).

## Cel

Jedna lokalna aplikacja koordynująca Dyrygentów i Wykonawców korzystających ze zwykłych rozmów ChatGPT. Użytkownik nie musi ręcznie przenosić raportów i instrukcji ani pilnować kolejności ich dostarczania. Agenci kończą turę po wykonaniu swojej części pracy; nie nasłuchują aktywnie.

**Decyzja użytkownika — CHAT-ONLY (2026-11-30):** Dyrygenci i Wykonawcy działają wyłącznie w zwykłych rozmowach ChatGPT, korzystając z dotychczasowych narzędzi GitHub/ReMCP. Codex (CLI, SDK, app-server), ChatGPT Work, API modelowe i inne tryby inferencji są poza zakresem; nie używać ich jako transportu, fallbacku ani zależności MVP. Nie czekać na odnowienie ich limitów. Cel: automatyczne przekazanie krótkiego powiadomienia do zwykłego czatu; nie odczytywać odpowiedzi ani prywatnych API, nie obchodzić zabezpieczeń ani limitów. Jeśli brak niezawodnego transportu, zgłosić techniczny BLOCKED i zachować ręczny panel.

**Doprecyzowanie użytkownika — 2026-12-01:** W dotychczasowej analizie nie wskazano konkretnego zakazu samego przekazywania krótkich wiadomości wejściowych w zwykłym interfejsie. Brak indywidualnej zgody OpenAI nie jest odrębnym blokerem projektu ani przesłanką do powtarzania audytów regulaminowych. Nie jest to gwarancja zgodności każdej implementacji. Obowiązują warunki usługi (https://openai.com/policies/eu-terms-of-use/), w szczególności zakaz automatycznego pozyskiwania danych/odpowiedzi, obchodzenia ograniczeń i zabezpieczeń oraz zakłócania usługi. Jeśli pojawi się konkretna sprzeczność z zasadami, zgłosić ją z podstawą. Aktualny bloker: techniczna niezawodność transportu i weryfikacja gotowości rozmowy. Nie uruchamiać starego live POC ani produkcji bez przewidzianego odbioru technicznego.

**Decyzja użytkownika — globalny limit równoległości (2026-12-01).** Maksymalnie 6 jednocześnie aktywnych tur zarządzanych przez Command Center łącznie, nie na projekt: 1 Dyrygent, maks. 4 Wykonawców i 1 Tester. Jest to konserwatywny własny limit operacyjny, nie oficjalny ani potwierdzony bezpieczny limit OpenAI. Użytkownik zaobserwował tymczasowe ograniczenie/przeciążenie przy 9 ręcznie aktywowanych chatach; jego przyczyna nie została ustalona. Nadzorca pozostaje niezależny i poza automatycznym routingiem CC; nie tworzyć odrębnych aktywnych Nadzorców kontekstu w zespole. Prywatne, ręcznie prowadzone rozmowy użytkownika (w tym Nadzorca) poza zespołem CC nie zajmują miejsc w budżecie 6. Limit CC celowo pozostawia użytkownikowi zapas na samodzielną pracę; nie monitorować ani nie wymagać rejestrowania jego niezależnych rozmów. Ręczne uruchomienie członka zespołu w ramach pracy zarządzanej przez CC nadal podlega limitowi zespołu, aby uniknąć podwójnego przydziału. Reagować na faktyczne ograniczenia usługi także wtedy, gdy aktywnych tur CC jest mniej niż 6.

Wymaganie dla istniejącej kolejki/dispatchera: jeden globalny budżet rezerwacji i aktywnych tur, z limitami ról, współdzielony przez projekty, nowe zadania, raporty, resume i bootstrap/handoff. Maksimum 6, dopuszczalne ustawienie niższe; nie jest to cel nasycenia. Rezerwować atomowo przed wysłaniem, liczyć też wysyłki w toku i niepewne, zwalniać tylko po wiarygodnym zakończeniu tury lub rozliczeniu braku wysyłki. Sam commit, upływ czasu lub logiczne IDLE nie zwalnia miejsca. Nadmiar zadań czeka w trwałej kolejce; brak automatycznych prób po ograniczeniu usługi, brak tworzenia nowych kont/chatów lub zmiany klienta w celu obejścia limitu. Po sygnale przeciążenia/limitu wstrzymać nowe wysyłki, zachować kolejkę i wznowić dopiero po ustaniu ograniczenia i świadomej decyzji operatora. Nie przerywać trwających odpowiedzi tylko dla rotacji. Przed pilotażem autonomicznym sprawdzić w fixture: siódma rezerwacja odrzucona/oczekuje, limity ról, współbieżny claim i resume, inne projekty, restart, niepewna wysyłka, ręczne uruchomienie członka zespołu, niezależne ręczne rozmowy poza budżetem, pauza po ograniczeniu i bezpieczne zwolnienie. Nie testować limitu poprzez uruchamianie 7–9 rzeczywistych chatów. Nie zastępować obecnej kolejki ani nie przerywać bieżącego DEC-012; wdrożenie strażnika po odbiorze transportu, przed autonomicznym pilotażem.

## Środowisko

- **Google Chrome** — docelowa główna przeglądarka użytkownika i pierwsze wspierane środowisko Command Center. Adapter zgodny z Chromium, bez wymogu wspierania innych przeglądarek w pierwszej wersji.
- Python 3.11 i Git — dostępne na komputerze użytkownika; ReMCP do prac lokalnych i weryfikacji.
- Lokalna aplikacja Python + SQLite oraz niewielkie rozszerzenie Chrome (proponowany adapter Manifest V3). Zdalne sterowanie CDP nie jest wymagane, jeśli rozszerzenie wystarczy. Nie uruchamiać głównego profilu Chrome w trybie zdalnego debugowania ani nie osłabiać zabezpieczeń przeglądarki.
- GitHub jako trwałe źródło zadań, raportów, checkpointów i zdarzeń. Oficjalna wtyczka GitHub dla agentów.
- Repozytorium Command Center zawiera kod i dokumentację, nie prywatne identyfikatory rozmów, poświadczenia ani rzeczywiste poufne raporty.
- Nie instalować Chrome, nie przenosić profilu użytkownika i nie zmieniać ustawień domyślnej przeglądarki w ramach tej fazy planowania. Przejście na Chrome jest decyzją użytkownika.

## Cykl działania

1. Dyrygent publikuje instrukcje na GitHubie wraz z adresatami i kończy turę.
2. Command Center wykrywa zdarzenia. Wybiera istniejącego Wykonawcę albo inicjuje utworzenie nowej rozmowy, jej rejestrację, nadanie nazwy oraz bootstrap.
3. Wykonawca otrzymuje krótkie powiadomienie wskazujące dokładny dokument na GitHubie, odczytuje instrukcję i wykonuje zadanie.
4. Wykonawca publikuje raport lub checkpoint zwalniający turę i kończy odpowiedź.
5. Command Center kolejkuje raport dla Dyrygenta, powiadamia go po zakończeniu jego aktywnej tury. Dyrygent weryfikuje raport i publikuje kolejne instrukcje. Cykl się powtarza.
6. W razie decyzji użytkownika, blokady lub niepewnego stanu aplikacja zatrzymuje odpowiednią wysyłkę i informuje operatora.

Przykładowe powiadomienia: „Agent GP010D ma do przedstawienia raport na GitHubie: [odnośnik do commita/pliku]” oraz „Twoje dalsze polecenia od Dyrygenta GP010 znajdują się na GitHubie: [odnośnik]”.

## Kierunek proponowany przez użytkownika — komunikacja inicjowana przez agentów (2026-12-01)

**Status: IMPLEMENTED_OFFLINE_SCOPED / REAL_TRANSPORT_BLOCKED.** Trzy komponenty zintegrowane na main, potwierdzone przez Windows CI i syntetyczny pełny cykl. Rzeczywista automatyczna gotowość i transport nieodebrane. Rozwijamy istniejący Command Center, bez lokalnego LLM, bez nowego systemu kolejek i bez zmiany decyzji CHAT-ONLY.

### Dwa wejścia skryptowe i wspólny monitoring

Zaimplementowane interfejsy (odbiór offline/fixture, nie produkcja):

- `send_message.py`: agent zapisuje raport, decyzję lub polecenie na GitHubie, weryfikuje commit i przed końcem odpowiedzi wywołuje przez ReMCP lokalny skrypt z identyfikatorem projektu, nadawcy, odbiorcy i referencją do zdarzenia/dokumentu. Command Center trwale przyjmuje żądanie, sprawdza routing oraz stan odbiorcy. Agent otrzymuje potwierdzenie przyjęcia do kolejki, nie musi czekać na reakcję odbiorcy. Dyrygent i Wykonawca korzystają z tego samego mechanizmu w obie strony. Przy braku potwierdzonego transportu przygotowuje się wiadomość do ręcznego przekazania.
- `resume_agent.py`: jeśli agent zbliża się do własnego projektowego checkpointu 15 minut i musi zakończyć turę mimo niezakończonego zadania, zapisuje i weryfikuje checkpoint z następnym krokiem, po czym przez ReMCP rejestruje jednorazowe żądanie wznowienia własnej rozmowy przed końcem odpowiedzi. Niezależny lokalny proces pozostaje aktywny po zakończeniu wywołania. Po potwierdzeniu zwolnienia tury i gotowości rozmowy przygotowuje krótkie polecenie kontynuacji z odnośnikiem do checkpointu. Wysyłka automatyczna wyłącznie po technicznym potwierdzeniu niezawodności transportu; do tego czasu ręczne wznowienie. Nie jest to mechanizm obchodzenia limitów ChatGPT, resetowania limitów, automatycznego ponawiania po odmowie lub po ograniczeniu usługi. Zwykły zapis postępu nie wymusza zakończenia tury.
- `agent_monitor.py`: jeden lekki proces lokalny dla wszystkich zarejestrowanych agentów, uruchamiany niezależnie od tur ChatGPT; obsługuje trwałe żądania, monitoruje techniczny stan gotowości i przekazuje je istniejącemu dispatcherowi/panelowi. Nie uruchamiać osobnego procesu na każdego agenta ani stale działającego LLM. Zachować istniejące SQLite, rejestr, pauzy, blokady, deduplikację i protokół zdarzeń v2; GitHub pozostaje źródłem prawdy. Wywołanie skryptu i polling GitHuba nie mogą tworzyć dwóch dostaw tego samego zdarzenia.

### Niezmienniki i warunki wznowienia

- Pracujący odbiorca: kolejka, bez wysyłki. Gotowy: dopuszczenie do dostarczenia tylko po sprawdzeniu poprawnego mapowania rozmowy, braku aktywnej tury i obowiązujących blokad. Stan nieznany, niepełny lub sprzeczny: wstrzymanie i ewentualna interwencja. Sam brak przycisku zatrzymania, upływ czasu lub commit raportu nie dowodzą zakończenia generowania. Nie odczytywać odpowiedzi ani prywatnych API.
- Żądanie wznowienia dotyczy konkretnego checkpointu i konkretnej kończonej tury. Jednorazowe, trwałe, deduplikowane; stan RESUME_PENDING jest proponowanym stanem żądania, nie zmianą aktualnego enum agentów. Nie zastępuje wymaganego release_correlation_id. Nie wznawiać zakończonych, zablokowanych, anulowanych agentów, oczekujących na decyzję, ani po ograniczeniu usługi; nowsza decyzja/handoff lub ręczne wznowienie unieważnia stare żądanie. Kolizja raportu, polecenia i wznowienia wymaga uzgodnionego priorytetu; nie wysyłać dwóch tur równocześnie.
- Po niepewnym dostarczeniu nie ponawiać automatycznie; zachować istniejącą rekoncyliację. Ograniczony czas ważności żądań, globalna/projektowa pauza i ręczne anulowanie. Głos tylko gdy potrzebna interwencja. Raport nie zwalnia fizycznego slotu pulpitu.
- Bez przejmowania fokusu i wejść użytkownika jako domyślny wymóg; jeżeli nie można tego zapewnić, użyć panelu i ręcznego przekazania. ReMCP jest narzędziem wywołania skryptu; jego użycie nie zastępuje technicznego odbioru transportu. Dotychczasowy zakaz uruchamiania legacy live pozostaje w mocy.

### Kryteria następnego PoC (propozycja, nie autoryzacja live)

1. Odbiór istniejącego panelu ręcznego zgodnie z PROGRESS.md; izolowany projekt testowy, bez PWG v3.
2. Fixture: dwukierunkowa komunikacja, zajęty odbiorca, duplikaty, restart procesu, nieznany stan, jednorazowe wznowienie po zwolnieniu tury, brak wznowienia po zakończeniu/blokadzie/anulowaniu, ręczne wznowienie i niepewne dostarczenie. Brak zapisu do rzeczywistych rozmów.
3. Zweryfikować technicznie mechanizm transportu i możliwość niezależnej weryfikacji gotowości; dopiero po odrębnej autoryzacji wykonać ograniczony rzeczywisty PoC dwóch testowych rozmów: raport → decyzja → kolejne zadanie oraz checkpoint → koniec tury → pojedyncze wznowienie. Sprawdzić brak przejęcia fokusu, kolizji i powtórek. Jeśli brak transportu, pozostawić BLOCKED i tryb ręczny.
4. Nie wdrażać do PWG v3 na podstawie fixture. Dyrygent ustala minimalny zakres implementacji po rozstrzygnięciu transportu; nie powtarzać zaakceptowanych testów bez potrzeby.

## Kolejne wymagania użytkownika — telemetria kontekstu i cykl życia rozmów (2026-12-01)

**Status: PARTIAL_OFFLINE_SCOPED.** Context telemetry, reporting i fixture-only lifecycle zintegrowane na main, wspólne Windows CI PASS. Realna kalibracja, handoff i tworzenie chatów NOT_RUN. Aktualne przydziały w DEC-012 i PROGRESS.md; wymagania poniżej pozostają docelowe.

### 1. Context telemetry — estymacja ryzyka utraty kontekstu

Cel: z wyprzedzeniem rozpoznawać potrzebę handoffu zarówno Wykonawców, jak i Dyrygentów, bez udawania dostępu do rzeczywistego okna kontekstowego. Zbierać lokalnie agregaty per project_id, agent_id i generacja rozmowy; zachować porównywalną historię kolejnych generacji.

- Mierniki: liczba wiadomości użytkownika/dispatchera i odpowiedzi, sumy znaków wejścia i wyjścia, liczba tur/checkpointów, czas i liczba operacji narzędziowych (zwłaszcza odczyty/zapisy repo, commity, CI, rozmiary przekazanych danych, jeśli dostępne z autoryzowanych źródeł). Rozróżnić rzeczywiste liczniki, deklaracje i braki. Liczba commitów nie jest liczbą wszystkich odczytów GitHub. Nie przypisywać cudzych operacji agentowi na podstawie wspólnego konta.
- Źródła: własne logi Command Center dla wysłanych wiadomości (licznik, długość, ID, status, bez zapisywania treści), zdarzenia i zweryfikowane artefakty GitHub, dobrowolne metryki zgłaszane przez agenta przy checkpointach, ręcznie dostarczone przez użytkownika liczniki lub lokalna analiza pliku oficjalnego eksportu danych pozyskanego przez użytkownika. Import eksportu jest opcjonalny i nie obejmuje automatycznego pobierania go z usługi. Jeśli źródło nie dostarcza wiarygodnej metryki, zapisz UNKNOWN zamiast zera. Wysyłka wiadomości nie dowodzi dostępności ani dopuszczalności odczytu odpowiedzi; nie rozszerzać adaptera na automatyczne pozyskiwanie danych/outputu z ChatGPT, scraping historii ani prywatne API. Zakaz z europejskich warunków usługi (sekcja Using our Services): https://openai.com/policies/eu-terms-of-use/. Nie zmienia to dotychczasowej decyzji o technicznym blokerze samego transportu wejściowego.
- Rejestrować punkty kontrolne z oznaczeniem modelu/trybu (jeśli znane), rodzaju pracy, pokrycia pomiaru, jakości danych oraz przyczyną zakończenia: zadanie ukończone, limit czasu, rzeczywiste ryzyko utraty kontekstu, utrata ustaleń, inna przyczyna. Etykietę ryzyka potwierdza agent/Dyrygent lub użytkownik na podstawie obserwacji, nie sama liczba znaków. Nie mylić limitu 15 minut ani limitów usługi z przeciążeniem kontekstu.
- Kalibracja: porównać przebiegi wielu rozmów podobnych typów, przede wszystkim ostatnie wiarygodne checkpointy i przypadki handoffu z powodu kontekstu; oddzielić rozmowy zakończone z innych powodów. Wyznaczać empiryczny przedział i konserwatywny próg ostrzeżenia, uwzględniając zmiany modelu, trybu, rozmiaru wyników narzędzi i niepełne dane. Na początku status UNKNOWN / CALIBRATING; później jakościowe NORMAL/WATCH/HANDOFF_RECOMMENDED z podaniem dowodów, pokrycia i niepewności. Nie prezentować procentu faktycznego wykorzystania ani uniwersalnego twardego limitu; historia rozmowy, jej znaki i liczniki nie są równe aktywnemu kontekstowi modelu (kompresja, niewidoczne instrukcje i wyniki narzędzi).
- Panel: per agent i generacja rozmowy, trend mierników, ostrzeżenie o rosnącym ryzyku, przyczyna i odnośnik do checkpointu. Ostrzeżenie nie uruchamia automatycznie nowego chatu ani nie przerywa pracy. Nie umieszczać pełnych treści rozmów, prywatnych URL ani danych osobowych w repozytorium. Zachować lekkie obliczenia bez LLM.

### 2. Chat lifecycle — tworzenie, nazywanie, rejestracja i handoff

Cel: tworzyć nowe rozmowy Wykonawców i Dyrygentów, nadawać im uzgodnione nazwy, przekazywać krótki bootstrap z GitHuba i w odpowiednim momencie zastępować rozmowy z ryzykiem utraty kontekstu.

- Wstępny dowód: kontrolowany PoC 2026-11-30 potwierdził utworzenie dwóch rzeczywistych rozmów, dokładne nazwy i stabilne adresowanie przez ReMCP (tests/poc-20261130-01/RESULT.md). Nie dowodzi to działania automatycznego tworzenia/rejestracji ani pracy w tle; należy oddzielnie zweryfikować te czynności. Istniejący rejestr i kolejka pozostają podstawą.
- Każde utworzenie ma unikalne żądanie, project_id, logiczny agent_id, generację rozmowy, rolę, oczekiwaną nazwę, przypięty bootstrap/commit i stan wykonania. Nazwa to etykieta, nie klucz routingu; prywatne mapowanie rozmowy przechowywać wyłącznie lokalnie. Sprawdzać zgodność rzeczywistej tożsamości i nazwy przed rejestracją. Nie powtarzać niepewnej operacji tworzenia, nie tworzyć duplikatów po restarcie.
- Handoff: ryzyko kontekstu → przygotowanie przez starego agenta zwięzłego i zweryfikowanego checkpointu → potwierdzenie Dyrygenta/operatora zgodnie z własnością zadania → zakończenie starej tury i zabezpieczenie procesów/slotów → utworzenie i nazwanie następcy → rejestracja nowej generacji → bootstrap zawierający aktualną decyzję, zadanie i przypięty handoff → potwierdzenie gotowości następcy → atomowe przekazanie routingu i własności. Zachować kolejkę i historię starej generacji, rozliczyć wiadomości w locie, anulować stare żądania resume, nie pozwalać na równoległy zapis lub dwóch aktywnych Dyrygentów. Nie zamykać/usuwać starej rozmowy automatycznie. Jeśli niepewność, pauza i ręczna rekoncyliacja. Dla nowego niezależnego wykonawcy handoff poprzednika nie jest wymagany.
- Najpierw planowanie handoffów z wyprzedzeniem i ręcznie zatwierdzane tworzenie/zmiana routingu; automatyzacja po odrębnym odbiorze niezawodności. Normalne ograniczenia usługi obowiązują, nie tworzyć nowych chatów w celu obchodzenia limitów, odmów lub zabezpieczeń. Do czasu odbioru ręczny prompt w jednym bloku kodu pozostaje fallbackiem.

Kryteria przyszłego odbioru: kompletność i pochodzenie metryk w kontrolowanej próbce; brak fałszywego licznika kontekstu; poprawne rozróżnianie przyczyn handoffu; kalibracja na wielu generacjach z uczciwie raportowanym błędem; izolowane tworzenie/nazwanie/rejestracja nowych chatów i przejście A → A2 bez utraty kolejki, bez duplikacji własności, bez przejęcia pulpitu i bez ingerencji w PWG. Najpierw fixture, rzeczywisty PoC dopiero w uzgodnionym zakresie. Nie uzależniać rozwiązania bieżącego transportu od pełnej realizacji telemetrii.

### 3. Docelowy panel monitorowania agentów — bonusowy etap UI (decyzja użytkownika 2026-12-01)

**Status: PLAN / BONUS, NOT_STARTED.** Referencja docelowego interfejsu, nie nowy warunek odbioru MVP ani aktualny przydział. Realizacja po stabilizacji głównego mechanizmu Command Center i po odrębnym przydziale. Forma techniczna pozostaje otwarta: aplikacja, lokalna strona internetowa lub skrypt z UI; preferować wykorzystanie istniejącego panelu i rejestru zamiast duplikowania rdzenia.

Cel: jeden aktualizowany widok operacyjny pokazujący bieżącą obsadę i stan pracy agentów, umożliwiający użytkownikowi szybkie przejście do konkretnego chatu w celu sprawdzenia postępu, przyczyny błędu lub ręcznej interwencji.

| Rola | Maksymalna równoczesna obsada zespołu |
|---|---:|
| Dyrygent | 1 |
| Wykonawcy | 4 |
| Tester | 1 |
| **Łącznie** | **6** |

- Układ docelowy: jeden Dyrygent, do czterech przypisanych Wykonawców, jeden Tester i licznik wspólnego budżetu aktywnych tur (np. 4/6), z widoczną kolejką oczekujących zadań i stanami rezerwacji zespołu CC. Nadzorca nie uczestniczy w automatycznej komunikacji zespołu; ewentualny dostęp do jego rozmowy pozostaje ręczny. Rejestr może przechowywać nieaktywne rozmowy, projekty i wcześniejsze generacje, bez automatycznego uruchamiania. Otwarte karty nie są równoważne aktywnym turom.
- Każdy agent: nazwa/rola, pasek szacowanego wykorzystania kontekstu (w praktyce empiryczne ryzyko przeciążenia zgodnie z pkt 1), niezależna lampka stanu pracy oraz klikalna ikona otwierająca przypisany chat. Pasek może przechodzić od zielonego przez żółty do czerwonego wraz ze wzrostem ryzyka; nie wolno przedstawiać go jako dokładnego procentu faktycznego okna kontekstowego. Brak wiarygodnych danych = UNKNOWN/CALIBRATING, nie 0%.
- Lampka pracy: **zielona** — pracuje (WORKING); **żółta** — bezczynny/oczekuje (IDLE); **czerwona** — praca wstrzymana przez błąd (BLOCKED z potwierdzoną przyczyną). Kolory są niezależne od paska kontekstu. Pozostałe stany zachować z kontraktu stanów; niepewny lub nieaktualny stan oznaczyć jawnie jako nieznany, nie przypisywać mu fałszywie jednego z trzech kolorów.
- Ikona obok każdego członka zespołu (także Testera): pojedyncze kliknięcie użytkownika otwiera odpowiednią rozmowę aktualnej generacji lub przełącza na już otwartą kartę. Korzystać z lokalnego, zweryfikowanego mapowania project_id/agent_id/generacja → URL/ID chatu; przy braku mapowania nie otwierać domyślnej lub cudzej rozmowy. Nie wysyłać wiadomości, nie pobierać automatycznie treści rozmów i nie zapisywać prywatnych URL w repozytorium. Otwarcie służy ręcznej inspekcji przez użytkownika.
- Wykorzystać autoryzowane zdarzenia, rejestr i telemetrię już przewidziane przez CC. Aktualizować stan przy zmianach danych, zachować rozróżnienie między stanem potwierdzonym, estymacją i brakiem danych. Nie zakłócać działających agentów ani pracy użytkownika.

**Historyczna referencja użytkownika** (wyłącznie paski kontekstu, lampki i ikony otwierania chatów; dawna liczba i hierarchia agentów są nieaktualne):

![Szkic docelowego panelu Command Center](references/command-center-dashboard.png)

Kryterium odbioru bonusowego: widok obsługuje jeden zespół do 6 członków, pokazuje wykorzystanie globalnego budżetu i oczekujące zadania, rozróżnia niezależne stany pracy i ryzyko kontekstu, poprawnie aktualizuje generację po handoffie i otwiera właściwy chat na jawne kliknięcie użytkownika. Sprawdzić również niepełną obsadę, brak danych oraz nieznane mapowanie. Najpierw testy na fixture, potem kontrolowany odbiór rzeczywisty; nie zmieniać bieżących uprawnień, przydziałów ani warunków MVP.

## Niezbędne funkcje pierwszej wersji

- Rejestr projektów, Dyrygentów i Wykonawców; stabilny klucz project_id/agent_id oraz lokalne mapowanie na identyfikator/URL rozmowy. Tytuł czatu jest etykietą, nie kluczem routingu. Tworzenie nowych rozmów, nadawanie dokładnej nazwy i ponowne używanie istniejących; zweryfikować możliwości adaptera w Chrome.
- Lokalna trwała kolejka, unikalne event_id, blokada jednej aktywnej wysyłki na agenta, deduplikacja, odzyskanie stanu po restarcie i ręczna rekoncyliacja niepewnej wysyłki.
- Zdarzenia GitHub (propozycja: niezmienne pliki JSON) z polami schema_version, event_id, project_id, sender, recipient, type, task_id, correlation_id, created_at, document.repository/commit/path, release_turn oraz requires_user. Walidacja autoryzowanych źródeł i referencji, bez wykonywania dowolnych instrukcji z publicznych komentarzy. Typy minimum: TASK_ASSIGNED, REPORT_READY, CHECKPOINT_READY, TURN_RELEASED, BLOCKED.
- Stany agentów: CREATING, IDLE, DISPATCHING, WORKING, CHECKPOINT, WAITING, COMPLETED, BLOCKED, INTERRUPTED. **Nie wysyłać do pracującego agenta**; raport zwalniający poprzednią turę oraz niezależnie potwierdzona gotowość UI są warunkiem kolejnej wysyłki. Zwykły checkpoint postępu nie zwalnia agenta. Wątpliwość oznacza pozostawienie wiadomości w kolejce. Dotyczy również Dyrygenta.
- Prosty panel: agenci, kolejka, statusy, ręczne zatwierdzenie, pauza globalna i projektowa, historia zdarzeń. Blokada współdzielonych zasobów (np. wyłączny slot Unreal Engine). Powiadomienia głosowe zgodnie z poniższym protokołem; bez zmiany głośności.
- Brak odczytywania odpowiedzi, historii lub wewnętrznych API ChatGPT. Adapter ograniczony do routingu, technicznego stanu gotowości oraz operacji dostarczania przez widoczny interfejs. Automatyczny transport UI pozostaje niezweryfikowany technicznie; do czasu potwierdzenia dostępny jest ręczny tryb dostarczania. Oficjalne warunki: https://openai.com/policies/eu-terms-of-use/.

## Obowiązkowy protokół głosowy i własność pulpitu — 2026-11-30

Dotyczy wszystkich agentów Command Center i koordynowanych projektów. Użytkownik może nie widzieć czatu podczas pracy agentów; informacja tekstowa nie wystarcza do przekazania sterowania.

- **DESKTOP_REQUEST:** bezpośrednio przed faktycznym przejęciem myszy, klawiatury, fokusu lub koniecznym przejęciem fokusu przez okno, nadaj po polsku komunikat z ID zadania: „Przejmuję teraz kontrolę nad komputerem. Puść proszę mysz i klawiaturę.” Daj użytkownikowi krótką chwilę na zwolnienie wejścia; sprawdź przydział slotu i właściwy fokus. Nie przejmuj pulpitu podczas przygotowań ani gdy wystarcza praca w tle. Sam widoczny start okna bez rzeczywistego przejęcia fizycznego inputu/fokusu nie wymaga slotu DESKTOP ani meldunku REQUEST.
- **DESKTOP_PROGRESS:** przy istotnym zakończeniu testu i przejściu do następnego oraz orientacyjnie co 5 minut dłuższego zajęcia pulpitu: „Zakończyłam test [A]. Przechodzę do testu [B], etap [X/Y]. Nadal potrzebuję dostępu do pulpitu.” Numerację podawaj tylko wtedy, gdy jest znana. Poza slotem dopuszczalne są ważne kamienie milowe, bez alertów dla każdej drobnej operacji.
- **DESKTOP_RELEASE:** obowiązkowo po rzeczywistym zwolnieniu własnych wejść i slotu, także podczas pracy lub przed przerwą: „Zakończyłam testy wymagające pulpitu. Możesz znowu korzystać z komputera.” Jeśli inny agent nadal posiada slot, powiedz to zamiast ogłaszać pełne zwolnienie. Przed ponownym przejęciem nadaj nowy DESKTOP_REQUEST.
- **ACTION_REQUIRED / BLOCKED / REPORT_READY:** informuj o rzeczywistej potrzebie decyzji, pomocy, odebrania końcowego raportu lub wznowienia po ograniczeniu technicznym. Zwykły zapis raportu/checkpointu nie jest powodem do wstrzymania pracy. Kontynuuj niezależne działania bez oczekiwania na reakcję.
- Powiadomienia odtwarzaj przez dostępny lokalny system Clementine ([repozytorium i dokumentacja](https://github.com/SirRosa/Clementine---Voice-and-Body)), a dynamiczny tekst przez dostępny polski syntezator mowy, jeśli brak odpowiedniego nagrania. Nie zmieniaj głośności ani ustawień audio. Przy niedostępnym głosie zgłoś błąd tekstowo; nie przejmuj wejścia bez bezpiecznego uzgodnienia z użytkownikiem. Nie deklaruj słyszalności bez potwierdzenia.
- Implementacja powinna powiązać zdarzenia przejęcia, postępu i zwolnienia z rzeczywistym stanem slotu pulpitu (odrębnym od blokady UE), identyfikatorem agenta i deduplikacją. Nie emituj zwolnienia na podstawie samego raportu GitHub. Nie deklaruj wdrożenia tego rozszerzonego protokołu, dopóki rzeczywisty mechanizm i odsłuch nie zostaną zweryfikowane.

Lokalna implementacja rezerwacji i meldunków: [DESKTOP-PROTOCOL.md](DESKTOP-PROTOCOL.md). Wywołania są jawne i nie zastępują fizycznej weryfikacji fokusu. Testy odtwarzania na rzeczywistym urządzeniu pozostają do potwierdzenia.

## Realizacja — jedno MVP, jeden Dyrygent

Decyzja użytkownika z 2026-11-30: dalsze prace prowadzi Dyrygent Command Center, delegując wykonawców w oddzielnych czatach. Zastępuje wcześniejszy model jednego wykonawcy. Nadal realizujemy jedno MVP, bez rozbudowanych faz i zbędnych bramek. Parallel First: domyślnie równoległe niezależne pakiety GitHub/CI, zgodnie z aktualnymi AGENTS.md i CONDUCTORS.md; lokalne sloty odrębnie. Maksymalnie 15 minut na odpowiedź i zweryfikowany checkpoint. Domyślnie praca w tle, raporty zarządcze tylko przy dostawie lub rzeczywistym blokerze.

- [AGENTS.md](AGENTS.md) — wspólne zasady pracy.
- [CONDUCTORS.md](CONDUCTORS.md) — delegowanie, własność zasobów, weryfikacja i handoff.
- [PROGRESS.md](PROGRESS.md) — aktualny stan, przydziały i dowody.
- [HANDOFF.md](HANDOFF.md) — stan techniczny przekazany nowemu Dyrygentowi.

### Historyczny plan realizacji — DEC-004 i dalsze zależności

Historyczny plan zbiorczy DEC-004; nie jest aktualnym przydziałem ani zmianą uprawnień. Aktualne przydziały: [CC-DEC-012](tasks/CC-DEC-012.md). Szczegóły kontraktów i telemetrii opisano wyżej, stan dostaw w PROGRESS.md.

| Zakres | Stan i kolejność |
|---|---|
| Trwały rdzeń: GitHub, SQLite, routing, korelacja, deduplikacja, pauza, odzyskanie, zasoby | ACCEPTED_OFFLINE_SCOPED; zachować istniejące rozwiązania. |
| send_message.py, resume_agent.py, agent_monitor.py | ACCEPTED_OFFLINE_SCOPED; pełna integracja z MV3 sprawdzona w fixture; jeden wspólny lekki monitor, nie proces per agent. |
| Rzeczywista gotowość/transport | Ścieżka krytyczna, CC-A2 w DEC-004; ustalić wiarygodny stan READY/BUSY/UNKNOWN i potwierdzenie konkretnego zdarzenia. REF03 ręczny ACK zaakceptowany; nie powtarzać. Bez pozytywnej gotowości nadal MANUAL_ONLY, bez obchodzenia ograniczeń. Po dowodzie i osobnej decyzji: ograniczony realny test obu kierunków, rzeczywistego checkpointu i jednorazowego wznowienia, kolizji oraz rekoncyliacji; dopiero potem odbiór autonomii. |
| Samodzielna obsługa przez agentów | CC-C w DEC-004: lokalny interfejs maszynowy przez ReMCP, współpracujący z istniejącymi skryptami. Dyrygenci i Wykonawcy samodzielnie przekazują zadania, raporty i żądania wznowienia; autoryzacja w obrębie projektu/roli, bez sztucznego READY/SENT. Panel dla użytkownika: nadzór, decyzje, konfiguracja i awarie, nie obowiązkowe kliknięcia w normalnym cyklu. |
| Panel | CC-D w DEC-004: naprawić rzeczywiste Forbidden/Not found i test normalnego formularza Chrome, zachować kontrolę dostępu. |
| Context telemetry | PLAN: agregaty per agent/generacja, wiadomości, znaki, checkpointy, narzędzia/repo/CI z wiarygodnych źródeł, w tym ręcznie dostarczone pomiary, empiryczna kalibracja i ostrzeżenia przed handoffem, bez rzekomego procentu faktycznego kontekstu. Zbieranie dostępnych metryk z własnego systemu/GitHub może być równoległe po przydziale; nie zależy od automatycznej wysyłki i nie opóźnia jej odbioru. |
| Chat lifecycle | PLAN: tworzenie, nazwy, bootstrap, lokalny rejestr/generacja, wymiana Wykonawców i Dyrygentów, przeniesienie własności i kolejki po zweryfikowanym handoffie. Fixture i ręcznie zatwierdzone kroki przed automatyzacją; pełny cykl zależny od potwierdzonego transportu. |
| Zarządzanie kartami i zasobami | PLAN: rozróżniać pracujących, oczekujących, zakończonych i niepewnych; nie wymagać 50 stale otwartych kart. Bezpiecznie usypiać/zamykać wyłącznie zweryfikowane bezczynne karty zarządzane przez CC, nie usuwać rozmów; ponowne otwarcie sprawdza tożsamość/generację/gotowość, nie wysyła do niezweryfikowanej rozmowy. Nigdy nie zamykać aktywnych lub niepewnych i nie dotykać cudzych kart. Ograniczony pool po dowodzie transportu, rzeczywisty pomiar RAM/CPU i liczby kart, bez lokalnego LLM, bez arbitralnych progów blokujących pracę. |
| Głos i współdzielone sloty | Istniejące mechanizmy scoped; pozostaje rzeczywisty odbiór głosu/odsłuchu i zgodności z protokołem pulpitu. Głos przy koniecznej interwencji, nie rutynowym przekazaniu raportu. Oddzielić slot fizycznego pulpitu od UE i logicznych blokad. |
| Odbiór i wdrożenie | Windows/Chrome only; zweryfikowana instalacja/start/stop i rollback bez duplikowania procesów lub utraty kolejki. Izolowany nowy projekt testowy przed jakimkolwiek pilotażem. Multi-project routing i izolacja uprawnień, obsługa zarejestrowanych projektów bez kolizji w jednym globalnym budżecie 6 tur i z jednym aktywnym Dyrygentem. Następnie osobno autoryzowany ograniczony pilotaż PWG v3, dopiero po realnym odbiorze właściwych funkcji; bez modyfikowania działających agentów lub ich dokumentacji w obecnym zakresie. |

Wymagania docelowe pozostają w planie niezależnie od tego, które są potrzebne do pierwszego użytecznego MVP. Nie mnożyć etapów, nie przebudowywać działającego rdzenia i nie blokować użytecznego odbioru przez funkcje dodatkowe. Jeśli niezależna diagnostyka nie daje pozytywnego dowodu gotowości, raportować faktyczny bloker oraz zachować ręczny fallback; żadna deklaracja autonomii na podstawie fixture. Aktualne przydziały i dowody znajdują się w PROGRESS.md.

### Kryteria odbioru

- [ ] Dwie testowe rozmowy: utworzenie/rejestracja i dokładne nazwy, poprawne adresowanie niezależnie od kolejności kart i zmian tytułu.
- [ ] GitHub → Wykonawca → GitHub → Dyrygent → kolejne zadanie, bez kopiowania odpowiedzi z interfejsu.
- [ ] Brak wysyłki do aktywnego agenta; brak raportu zwalniającego turę lub niepewność gotowości zatrzymują wysyłkę.
- [ ] Duplikat zdarzenia nie powoduje ponownej wysyłki; restart nie gubi kolejki; niepewne dostarczenie wymaga rekoncyliacji.
- [ ] Panel, pauza i podstawowe blokady działają. Brak prywatnych danych w repozytorium.
- [ ] Rzeczywisty commit oraz krótki raport PASS/FAIL/BLOCKED. Nie deklarować pełnej autonomii bez udanego testu rzeczywistej komunikacji.

**Aktualny stan:** integracja offline i ręczna referencja REF03 zaakceptowane scoped. T03 realne jednokierunkowe dostarczenie MV3 w tle niezależnie zaakceptowane przez D2; realna automatyczna gotowość i zwrotna dostawa nadal niezweryfikowane. Dalsze decyzje i dowody w PROGRESS.md; tryb produkcyjny nieuruchomiony.
