# AST Command Center

**Status:** PLAN / PRE-PoC · 2026-11-29  
**Cel:** zdarzeniowa koordynacja zwykłych rozmów ChatGPT pełniących role Dyrygentów i Wykonawców, bez ręcznego przenoszenia instrukcji i raportów.

Dokument jest zapisem uzgodnionego kierunku oraz proponowanych zabezpieczeń technicznych. Nie oznacza wdrożenia ani potwierdzenia działania automatycznego transportu do ChatGPT.

## 1. Założenia nadrzędne

- Dyrygent planuje, deleguje, weryfikuje raporty i podejmuje decyzje w ramach projektu. Wykonawcy realizują przydzielony zakres.
- Agenci nie nasłuchują, nie odpytują cyklicznie GitHuba w oczekiwaniu na pracę i nie utrzymują sztucznie aktywnej tury.
- Po wydaniu zadań Dyrygent kończy turę. Po zapisaniu raportu końcowego lub checkpointu Wykonawca kończy turę. Kolejna tura jest inicjowana przez zdarzenie.
- GitHub jest kanałem trwałych instrukcji, raportów, checkpointów i dowodów (commit SHA, testy, artefakty). Powiadomienie w czacie zawiera tylko informację o nowym dokumencie i jego dokładny adres.
- Lokalny Command Center jest niezależnym od agentów dispatcherem, kolejką i watchdogiem. Nie analizuje treści odpowiedzi ChatGPT, nie używa prywatnego API ChatGPT i nie wymaga płatnego API modelu.
- Wykorzystujemy istniejące narzędzia GitHub, ReMCP i w razie potrzeby Google Drive. Mechanizm transportu do zwykłego czatu wymaga PoC; nie jest jeszcze potwierdzony.
- Nie wysyłamy nowej wiadomości do pracującego agenta. Sam zapis raportu nie oznacza zakończenia generowania.
- Użytkownik zachowuje kontrolę nad projektami, decyzjami wymagającymi akceptacji, globalną pauzą i awaryjnym zatrzymaniem.

## 2. Architektura

```mermaid
flowchart TD
    U[Użytkownik] --> CC[AST Command Center]
    D[Dyrygent] -->|Zadania i instrukcje| GH[GitHub: trwałe dokumenty i zdarzenia]
    GH -->|Nowe zdarzenia| CC
    CC -->|Powiadomienie / nowy czat| W[Wykonawcy A, B, C...]
    W -->|Raport lub checkpoint| GH
    CC -->|Powiadomienie o raporcie| D
    CC -->|Blokada lub decyzja| U
```

Warstwy:
1. **GitHub transport danych:** trwałe dokumenty i zdarzenia wskazujące dokładny commit oraz ścieżkę.
2. **Lokalny scheduler/dispatcher:** trwała kolejka, deduplikacja, stany, blokady, routing, ponowne uruchomienie po restarcie.
3. **Adapter przeglądarkowy:** obsługa konkretnych rozmów przez widoczny interfejs; nie pobiera treści wiadomości. Wykonalność utworzenia, zmiany nazwy, identyfikacji i bezpiecznego wysłania wymaga oddzielnych testów.
4. **Panel operatora:** projekty, agenci, statusy, kolejka, blokady zasobów, historia, ręczne zatwierdzenie i awaryjna pauza.

## 3. Cykl wykonania

1. Dyrygent zapisuje zadania na GitHubie wraz z adresatami, zakresem, zależnościami i kryteriami akceptacji.
2. Command Center odbiera zdarzenia. Jeżeli Wykonawca nie istnieje, tworzy czat, rejestruje jego adres, nadaje nazwę i dostarcza bootstrap. Jeżeli istnieje, kolejkuje powiadomienie.
3. Powiadomienie trafia wyłącznie do właściwej, dostępnej rozmowy; dla istniejącego Wykonawcy wymagany jest raport zwalniający poprzednią turę oraz potwierdzona gotowość UI.
4. Dyrygent kończy turę po delegacji; nie czeka aktywnie na raporty.
5. Wykonawca odczytuje instrukcje przez wtyczkę GitHub, wykonuje pracę, zapisuje raport i zdarzenie gotowości do zakończenia tury, następnie kończy odpowiedź.
6. Command Center kolejkuje raport dla Dyrygenta. Gdy Dyrygent zakończy swoją turę, dostarcza powiadomienie; wiele raportów można grupować.
7. Dyrygent weryfikuje raporty, zatwierdza wynik lub zapisuje kolejne instrukcje. Cykl powtarza się do zakończenia etapu.
8. Wymagana decyzja użytkownika: oznaczenie BLOCKED, powiadomienie (docelowo również głosowe), brak samoczynnego wznowienia do rozwiązania blokady.

## 4. Identyfikacja i nazewnictwo

- Klucz logiczny: `project_id + agent_id`, np. `PWGv3/GP010D`. Przypisanie do konkretnej rozmowy przechowywane wyłącznie lokalnie.
- Identyfikator/adres rozmowy (np. UUID w URL, jeśli potwierdzony przez PoC) jest właściwym identyfikatorem transportu. Tytuł rozmowy jest etykietą, nie kluczem routingu.
- Przykładowe nazwy: `GP010 — Dyrygent`, `GP010A — Sandbox`, `GP010B — Harness`, `GP010D — Persistence`.
- Dla nowego agenta: utworzenie rozmowy, wysłanie bootstrapu, uzyskanie stabilnego adresu i ustawienie tytułu przez widoczny interfejs, z weryfikacją. Kolejność zależy od faktycznego zachowania UI.
- Nie zakładamy, że prośba o tytuł w pierwszym prompcie wymusi nazwę. Może być wskazówką; dokładną nazwę należy sprawdzić.
- Nie opieramy routingu na kolejności kart, aktywnej karcie lub samym tytule. Po restarcie ponownie identyfikujemy właściwe rozmowy. Nie nadpisujemy ręcznej zmiany nazwy bez ustalonej polityki.
- Model/tryb nowego agenta i polityka nazewnictwa mają być konfigurowalne. Brak automatycznej zmiany istniejących rozmów bez wyraźnej potrzeby.

## 5. Stany i reguły dostarczania

| Stan | Znaczenie | Nowe zadanie |
|---|---|---|
| CREATING | Tworzenie/rejestracja czatu | Nie |
| IDLE | Zarejestrowany, bez aktywnego zadania | Tak, po sprawdzeniu UI |
| DISPATCHING | Zarezerwowana wysyłka | Nie |
| WORKING | Zadanie wysłane / trwa tura | Nie |
| CHECKPOINT | Zapisano checkpoint, trwa kończenie tury | Nie |
| WAITING | Raport/zdarzenie zwolnienia zapisane i tura zakończona | Tak, po sprawdzeniu UI |
| COMPLETED | Poprzednie zadanie zakończone i zweryfikowane | Tak, po sprawdzeniu UI |
| BLOCKED | Wymagana decyzja lub zasób | Nie |
| INTERRUPTED | Podejrzenie awarii, brak pewnego zakończenia | Nie, wymagana kontrolowana rekoncyliacja |

Warunek wysłania: właściwy agent + poprawne zdarzenie + spełnione zależności + brak globalnej pauzy + brak aktywnej wysyłki/tury + stan przyjmujący zadania + potwierdzona gotowość UI. Sam timer ani sam raport nie uprawniają do wysyłki.

Raport zwalniający turę różni się od zwykłego checkpointu postępu. Checkpoint w trakcie pracy nie zwalnia agenta. Dyrygent również publikuje zdarzenie zakończenia delegacji, aby można było bezpiecznie dostarczyć mu raporty.

W przypadku niepewnego wyniku wysłania: zatrzymaj automatyczne ponowienie, oznacz zdarzenie jako wymagające rekoncyliacji; unikaj podwójnego uruchomienia. Nie myl dostarczenia powiadomienia z potwierdzeniem odczytania zadania przez agenta.

## 6. Kontrakt komunikatów — propozycja v0

Każde zdarzenie powinno być niezmienne i jednoznaczne, np. osobny plik JSON w skrzynce projektu. Ostateczny format podlega PoC.

```json
{
  "schema_version": 1,
  "event_id": "unique-event-id",
  "project_id": "PWGv3",
  "sender": "GP010D",
  "recipient": "GP010",
  "type": "REPORT_READY",
  "task_id": "GP-010-D",
  "iteration": 2,
  "correlation_id": "task-assignment-id",
  "created_at": "2026-11-29T04:00:00Z",
  "document": {
    "repository": "owner/project-repository",
    "commit": "exact-report-commit-sha",
    "path": "Docs/Reports/GP-010-D2.md"
  },
  "release_turn": true,
  "requires_user": false
}
```

Typy: REGISTER_AGENT / CREATE_AGENT_REQUEST, TASK_ASSIGNED, TASK_ACKNOWLEDGED, CHECKPOINT_READY, REPORT_READY, TURN_RELEASED, BLOCKED, USER_DECISION, CANCEL_REQUEST. Zdarzenie ACK nie zwalnia tury. Zdarzenie z raportem może zawierać release_turn albo oddzielny TURN_RELEASED. Payload powinien odwoływać się do wcześniej zapisanego dokumentu w istniejącym commicie (nie do własnego SHA, którego jeszcze nie znamy).

Przykładowe powiadomienia:
- Do Dyrygenta: „Agent GP010D ma do przedstawienia raport na GitHubie. Odczytaj [repo/commit/path]; event_id: …”.
- Do Wykonawcy: „Twoje dalsze polecenia od Dyrygenta GP010 znajdują się na GitHubie: [repo/commit/path]; event_id: …”.
- Bootstrap nowej rozmowy: rola, project_id, agent_id, nazwa docelowa, repozytorium i dokładna referencja instrukcji; wymagany protokół raportu i zakończenia tury.

## 7. Odporność i bezpieczeństwo

- Trwała lokalna baza kolejki i rejestru (propozycja: SQLite). Atomowa rezerwacja wiadomości i blokada jednej wysyłki na agenta; event_id jako klucz idempotencji.
- Dopuszczone repozytoria, nadawcy, adresaci i typy zdarzeń; walidacja schematu oraz istnienia commita/dokumentu. Nie traktować dowolnego komentarza czy commita z publicznego repo jako autoryzowanego polecenia.
- Źródło zdarzeń: uwierzytelniony monitoring GitHub (polling z backoff lub webhook po ocenie konfiguracji); bez monitorowania tekstu rozmów.
- Przechowywanie lokalne adresów prywatnych rozmów, poświadczeń, mapowania agentów i prywatnych logów. Repozytorium Command Center jest publiczne — nie publikować tam rzeczywistych danych operacyjnych ani poufnych raportów. Prywatne dane w odpowiednio uprawnionych repozytoriach lub lokalnie.
- Brak odczytu odpowiedzi z interfejsu; tylko niezbędne techniczne metadane routingu i sygnały gotowości UI, jeśli potwierdzone w PoC.
- Awaria przeglądarki, nieznany stan UI, brak raportu, timeout, utrata sesji lub niepewna wysyłka: fail closed; zapisz stan, nie ponawiaj na ślepo. Ręczne wznowienie jako bezpieczny fallback.
- Respektowanie mechanizmów i zasad platformy. Automatyczne przekazywanie powiadomień do zwykłych rozmów nie zostało formalnie potwierdzone przez OpenAI; ocena dopuszczalności i wykonalności adaptera pozostaje otwarta. Manualny transport lub oficjalnie obsługiwany mechanizm zdarzeniowy stanowią alternatywę.
- Globalna i projektowa pauza; wyłącznik awaryjny; ręczna kontrola kolejek i audyt operacji.
- Blokady zasobów, w szczególności wyłącznego slotu Unreal Engine; brak równoczesnej pracy agentów na konflikujących zasobach. Odzyskanie blokady po awarii wymaga potwierdzenia stanu zasobu.
- Powiadomienia głosowe dla decyzji użytkownika i zakończeń; bez zmiany głośności bez polecenia.

## 8. Plan realizacji

| Etap | Zakres | Kryterium odbioru |
|---|---|---|
| CC-000 | Dokumentacja założeń i protokołu | Plan zapisany, rozróżnienie założeń i niewiadomych |
| CC-010 | PoC transportu na dwóch testowych czatach | Działające adresowanie, tworzenie, nazwy, instrukcje i raporty, blokada wysyłki do aktywnego agenta |
| CC-020 | Kontrakt zdarzeń GitHub i dispatcher | Walidacja, deduplikacja, rejestr agentów, trwała kolejka i symulowane testy bez UI |
| CC-030 | Integracja adaptera UI z dispatcherem | Bezpieczna wysyłka pojedynczych powiadomień, obsługa błędów i restartu; brak odczytu odpowiedzi |
| CC-040 | Panel lokalny i sterowanie | Widok projektów, stanów, kolejki, ręczne decyzje, pauza, powiadomienia |
| CC-050 | Blokady i wieloagentowość | Wielu Wykonawców/Dyrygentów, grupowanie raportów, wyłączny slot UE i izolacja projektów |
| CC-060 | Pilotaż projektu | Kontrolowany przebieg na rzeczywistym projekcie PWG v3, dowody dostarczenia, brak konfliktów i duplikatów |

Etapy są propozycją organizacji pracy; implementacja nie została jeszcze rozpoczęta.

### CC-010 — bramka PoC

- [ ] Utworzenie dwóch testowych rozmów (Dyrygent + Wykonawca) i bezpieczne ustalenie ich identyfikatorów.
- [ ] Ustawienie dokładnych nazw i test odporności routingu na ręczną zmianę tytułu oraz zmianę kolejności kart.
- [ ] Dyrygent zapisuje instrukcję na GitHubie; powiadomienie trafia wyłącznie do Wykonawcy.
- [ ] Wykonawca odczytuje instrukcję i publikuje raport na GitHubie; powiadomienie trafia wyłącznie do Dyrygenta.
- [ ] Następna instrukcja uruchamia kolejną turę Wykonawcy bez kopiowania treści odpowiedzi.
- [ ] Podczas pracy agenta nowe powiadomienie pozostaje w kolejce, nawet jeśli raport/checkpoint pojawił się przed końcem tury.
- [ ] Niepewność gotowości UI powoduje zatrzymanie wysyłki; duplikat zdarzenia nie uruchamia dodatkowej tury.
- [ ] Weryfikacja rzeczywista, raport PASS/FAIL/BLOCKED z dowodami, bez publikacji prywatnych identyfikatorów.

Jeśli automatyczny adapter do zwykłego czatu nie przejdzie PoC, nadal użyteczny jest dispatcher z ręcznym zatwierdzaniem/dostarczaniem powiadomień. Nie uznawać prototypu za autonomiczny bez pozytywnego wyniku testów.

## 9. Decyzje otwarte

- Ostateczny transport powiadomień do zwykłych rozmów i sposób stwierdzenia ich gotowości bez czytania odpowiedzi.
- Zachowanie istniejącej przeglądarki (Opera/Chromium), dostępność CDP lub konieczność alternatywnego adaptera.
- Wybór stosu aplikacji, formatu skrzynek GitHub, sposobu autoryzacji zdarzeń i grupowania raportów.
- Polityka odtwarzania przerwanych zadań, ręcznych zmian nazwy oraz wyboru modelu nowego agenta.
- Formalna dopuszczalność automatycznego transportu UI; odniesienie: https://openai.com/policies/eu-terms-of-use/.

## 10. Aktualny stan

- CC-000: dokumentacja początkowa.
- CC-010 i dalsze: NOT STARTED.
- Brak przeprowadzonych testów tworzenia, nazywania, wznawiania lub automatycznego powiadamiania czatów.
- Brak wdrożonej usługi lokalnej, kodu wykonawczego oraz zmiany konfiguracji komputera.
