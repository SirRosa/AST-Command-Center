# POC-20261130-01 — wynik pierwszego testu transportu

**Wynik: PASS_SCOPED — rzeczywista komunikacja dwóch czatów, kontrolowana przez ReMCP.**
Data: 2026-11-30. Chrome, zwykłe zalogowane rozmowy ChatGPT, GitHub.

| Sprawdzenie | Wynik |
|---|---|
| Utworzenie dwóch nowych rozmów | PASS |
| Nadanie i weryfikacja dokładnych nazw AST-TEST-Dyrygent / AST-TEST-Wykonawca | PASS |
| Dwa różne stabilne URL rozmów; powrót do właściwego istniejącego Dyrygenta i sprawdzenie URL | PASS |
| Lokalny rejestr identyfikatorów rozmów (bez publikacji na GitHubie) | PASS |
| Dyrygent zapisuje zadanie, Wykonawca odczytuje je i zapisuje raport | PASS |
| Powiadomienie Dyrygenta i jego weryfikacja raportu | PASS |
| Wykrycie przycisku Zatrzymaj podczas pracy, brak wysyłki do aktywnego agenta | OBSERVED; nie pełny test automatycznej blokady |
| Automatyczny dispatcher, monitoring GitHub, kolejka, deduplikacja, restart, równoległość | NOT RUN / NOT IMPLEMENTED |

## Dowody
- [Zadanie Dyrygenta](https://github.com/SirRosa/AST-Command-Center/blob/893813d900b9fab04f21a6d145ca1a9b0e6f1e3a/tests/poc-20261130-01/task.md) — commit 893813d900b9fab04f21a6d145ca1a9b0e6f1e3a.
- [Raport Wykonawcy](https://github.com/SirRosa/AST-Command-Center/blob/469d5cf1008c67d61ffb82a4b9bd0af33b824c31/tests/poc-20261130-01/report.md) — commit 469d5cf1008c67d61ffb82a4b9bd0af33b824c31.
- [Akceptacja Dyrygenta](https://github.com/SirRosa/AST-Command-Center/blob/32a970acd3aa6a402bd376e5ff051ba64066cd2f/tests/poc-20261130-01/ack.md) — commit 32a970acd3aa6a402bd376e5ff051ba64066cd2f.
- Wynik 7*8=56 i znaczniki TASK_ASSIGNED, REPORT_READY, REPORT_ACCEPTED oraz RELEASE_TURN potwierdzone odczytem plików GitHub.

## Wnioski
Chrome w aktualnej sesji nie udostępniał CDP. ReMCP Native Accessibility umożliwiło tworzenie nowych kart, wypełnienie edytora, kliknięcie Wyślij, zmianę tytułu przez menu Działania na czacie → Zmień nazwę oraz weryfikację adresu rozmowy. Jeden identyfikator elementu edytora wygasł przed wprowadzeniem tekstu; odświeżenie UI rozwiązało problem. Snapshot może być obcięty — brak przycisku Zatrzymaj w niepełnym snapshocie sam w sobie nie jest dowodem gotowości. Przed wysyłką zweryfikowano adres rozmowy i aktywny przycisk Wyślij. Pełny adapter powinien sprawdzać wyłącznie precyzyjne kontrolki interfejsu i działać fail-closed.

Test nie korzystał z treści odpowiedzi jako źródła raportów; dowody pochodzą z GitHuba. Native Accessibility może zwracać szersze drzewo UI, dlatego w teście filtrowano metadane do potrzebnych kontrolek i tytułów. Docelowy adapter powinien nie pobierać tekstu odpowiedzi. Nie uruchomiono autonomicznego procesu, nie użyto prywatnego API ChatGPT i nie ingerowano w istniejące rozmowy projektowe. Automatyczny transport UI pozostaje niezweryfikowany technicznie. Aktualna decyzja dotycząca zakresu i ograniczeń: [AGENTS.md](../../AGENTS.md) (2026-12-01).

Następny krok: pojedyncza implementacja dispatchera i adaptera Chrome z bezpiecznym trybem ręcznym, a następnie testy rzeczywistej kolejki. Nie powtarzać podstawowego PoC bez powodu.
