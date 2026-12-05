# AST Command Center

**DEC-016 — 2026-12-05: CC-MAIN, jeden właściciel do końca projektu.** Aktualny mandat: [AGENTS.md](AGENTS.md). Punkt startowy: [HANDOFF.md](HANDOFF.md). Historia techniczna: [PROGRESS.md](PROGRESS.md). Dawne instrukcje zespołowe, zamrożenia, wyłączne role i dodatkowe odbiory nie obowiązują; nie trzeba powtarzać decyzji Dyrygenta. Pełna [poprzednia specyfikacja i plan](https://github.com/SirRosa/AST-Command-Center/blob/8d9f9af2d7170f23659058052d8e62704fdcb886/README.md) pozostają dostępne jako materiał techniczny i lista wymagań, nie aktualne reguły organizacyjne.

## Cel
Jedna lekka lokalna aplikacja koordynująca pracę zwykłych rozmów ChatGPT bez rutynowego ręcznego przekazywania poleceń. Windows, Python/Git, Chrome MV3 lub inna faktycznie dostępna dozwolona ścieżka zwykłego interfejsu. GitHub przechowuje przydziały i raporty, lokalny rejestr przechowuje prywatne mapowanie rozmów. Nie czytaj odpowiedzi/historii i prywatnych API. Pierwszym użyciem jest rozwój CC, potem inne projekty w odrębnym autoryzowanym zakresie.

## V1 — minimalny działający produkt
1. Stabilny project_id/agent_id i lokalne mapowanie rozmowy, trwała pojedyncza kolejka, unikalne zdarzenia, deduplikacja, recovery i rekoncyliacja. Korzystaj z istniejącego [EVENT-PROTOCOL.md](EVENT-PROTOCOL.md); zachowaj dotychczasowe zweryfikowane kontrakty lub świadomie uprość je bez utraty właściwości.
2. Jawne raporty kooperacyjne READY/ODEBRANE/GOTOWE/BLOKER i wynik na GitHubie. Zweryfikowany dopasowany READY → 15 sekund → najwyżej jedno zadanie do właściwej rozmowy z dostępnym slotem. Nie dodawaj osobnej bramki końca odpowiedzi dla tego kontraktu.
3. Działający rzeczywisty transport, monitor, przydział, wznowienie i raport zwalniający następny krok. Użyj istniejących send_message.py, resume_agent.py, cc_requests.py, Queue i adapterów, jeśli są użyteczne; nie buduj równoległego brokera. Sam wybierz najkrótszy sposób rzeczywistej integracji. Brak dostępnego transportu to konkretny techniczny brak, nie podstawa do obejścia zabezpieczeń.
4. Podstawowy panel: rejestr, statusy, kolejka, historia, pauza, ręczna obsługa i rozliczenie, ochrona współdzielonych zasobów. Zobacz [OPERATOR.md](OPERATOR.md) jako dokument istniejącego mechanizmu, nie bramkę odbioru. Ochrona fizycznego pulpitu: [DESKTOP-PROTOCOL.md](DESKTOP-PROTOCOL.md).
5. Jedno normalne wydanie i kontrolowane uruchomienie z przypiętym SHA, backupem/rollbackiem i rzeczywistym obiegiem dwóch rozmów testowych CC. Zero fikcyjnych efektów. Zachowaj możliwość MANUAL_ONLY, jeśli automatyzacja jeszcze nie działa; taki zakres można wydać, ale nie jest ukończeniem autonomicznej V1.

## Bieżące raportowanie i kolejka
Zwykły panel obsługuje opcjonalne [raporty kooperacyjne GitHub](COOPERATIVE.md), z regułą READY + 15 s i pojedynczą rezerwacją na deklarację. To tryb MANUAL_ONLY; nie potwierdza automatycznego transportu.

## Pozostałe wymagania
Po podstawowym działającym obiegu: samodzielna instalacja/aktualizacja, tworzenie i rejestracja rozmów (nazwy tylko jako etykiety), ciągłość i następstwo, telemetria kontekstu, monitoring, wspólny Tester i blokady zasobów, powiadomienia, priorytety, zakleszczenia, ograniczanie częstotliwości, zapętlenia, decyzje, statystyki, harmonogram i raport zbiorczy. Szczegóły w [pełnej wcześniejszej specyfikacji](https://github.com/SirRosa/AST-Command-Center/blob/8d9f9af2d7170f23659058052d8e62704fdcb886/README.md). CC-MAIN sam ustala kolejność i proporcjonalność, bez obowiązku powoływania zespołu i bez blokowania pierwszego działającego wydania dodatkami.

## Stan przy przejęciu
Przypięty kandydat A6 035853f5, dostawa 1a7248a9, odbiór D2 841b9a4e, Windows CI 47482050828: podgląd aktualnego przydziału read-only PASS_SCOPED. Historyczne rzeczywiste transporty i ręczny obieg potwierdzone tylko w swoich zakresach. Raportowanie kooperacyjne GitHub potwierdzone; reguła 15 sekund i transfer slotu przetestowane fixture, nie w zwykłym runtime. Aktualny wspólny adapter fixture-only; brak dowodu obecnego autoryzowanego transportu i całościowego uruchomienia. Ostatni shared artifact 15684128883 odpowiada starszemu 6037b1d5, nie najnowszemu kandydatowi. V1 nieukończona. Nie powtarzać dawnych prób bez nowej potrzeby; nie przenosić ich pozytywnego wyniku na obecny runtime.
