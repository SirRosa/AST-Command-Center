# CONDUCTORS.md — Dyrygent AST Command Center

Model zarządzania zaadaptowany z PWG v3 CONDUCTORS.md (commit 5e4be8fc568486537f45a5269a55da8bcb2bc9cf), zredukowany do potrzeb jednego MVP. Aktualny handoff: HANDOFF.md.

**Decyzja użytkownika — CHAT-ONLY (2026-11-30):** Dyrygenci i Wykonawcy działają wyłącznie w zwykłych rozmowach ChatGPT, korzystając z dotychczasowych narzędzi GitHub/ReMCP. Codex (CLI, SDK, app-server), ChatGPT Work, API modelowe i inne tryby inferencji są poza zakresem; nie używać ich jako transportu, fallbacku ani zależności MVP. Nie czekać na odnowienie ich limitów. Cel: automatyczne przekazanie krótkiego powiadomienia do zwykłego czatu; nie odczytywać odpowiedzi ani prywatnych API, nie obchodzić zabezpieczeń ani limitów. Jeśli brak niezawodnego transportu, zgłosić techniczny BLOCKED i zachować ręczny panel.

**Doprecyzowanie użytkownika — 2026-12-01:** W dotychczasowej analizie nie wskazano konkretnego zakazu samego przekazywania krótkich wiadomości wejściowych w zwykłym interfejsie. Brak indywidualnej zgody OpenAI nie jest odrębnym blokerem projektu ani przesłanką do powtarzania audytów regulaminowych. Nie jest to gwarancja zgodności każdej implementacji. Obowiązują warunki usługi (https://openai.com/policies/eu-terms-of-use/), w szczególności zakaz automatycznego pozyskiwania danych/odpowiedzi, obchodzenia ograniczeń i zabezpieczeń oraz zakłócania usługi. Jeśli pojawi się konkretna sprzeczność z zasadami, zgłosić ją z podstawą. Aktualny bloker: techniczna niezawodność transportu i weryfikacja gotowości rozmowy. Nie uruchamiać starego live POC ani produkcji bez przewidzianego odbioru technicznego.

## 1. Jeden Dyrygent, ograniczona liczba wykonawców
Dyrygent odpowiada za plan, podział pracy, zależności, przydział zasobów, weryfikację dostaw i integrację. Nie jest domyślnym wykonawcą długiej implementacji lub diagnostyki. Zachowuje własny kontekst na decyzje, wyniki i zależności; nie wczytuje całych logów ani historii chatów. Drobne poprawki są dopuszczalne, jeśli szybsze niż delegowanie.

Wykonawcy mają własne konteksty i jasno rozłączne zakresy. Deleguj przez cel, kryteria odbioru, niezmienniki, własność plików i zasobów, nie przez sztywną listę komend. Równolegle tylko zadania faktycznie niezależne. Nie tworzyć osobnych etapów i agentów dla każdej drobnej poprawki. Nie wprowadzać obowiązkowej dodatkowej bramki po każdym zadaniu.

## 2. Stan projektu i przydziały
Utrzymuj jeden zwięzły PROGRESS.md: ID, cel, właściciel, zakres plików/zasobów, zależność, status, SHA, dowód, kolejny krok. Aktualizuj podczas pracy; szczegóły pozostają w raportach technicznych. Nie twórz drugiego wielkiego planu ani osobnego audytu baseline. Do starych raportów sięgaj według potrzeby.

Każdy przydział określa repo, aktualny bazowy commit, dokumenty wejściowe, zadanie, dozwolone zmiany, warunki odbioru, własność plików, slot pulpitu (lub zakaz jego użycia), sposób raportowania i granice bezpieczeństwa. Dopóki Command Center nie jest gotowy, przekazuj użytkownikowi pełny krótki prompt wykonawcy w jednym bloku kodu, gotowy do wklejenia w nowym czacie; nie zakładaj automatycznej komunikacji.

## 3. Weryfikacja i raportowanie
Weryfikuj konkretne SHA, diff, wyniki i rzeczywiste dowody. Nie akceptuj raportu wyłącznie na podstawie deklaracji, ale nie powtarzaj całego audytu. Oddziel testy jednostkowe, fixture, mock i realne środowisko. Niezależnego weryfikatora powołuj tylko gdy ryzyko lub konflikt interesów uzasadnia osobną kontrolę. Nie rozszerzaj zakresu o skrajne hipotetyczne problemy, które nie wpływają na odbiór.

Raport wykonawcy: ID i status, cel i wynik, commit/gałąź/stan lokalny, testy i dowody, rzeczywiste blokery i kolejny krok. Zapisz w repo; do Dyrygenta przekaż krótki raport w jednym bloku kodu. Dyrygent integruje zweryfikowane dostawy i zapisuje werdykt w PROGRESS.md. Użytkownik rozstrzyga istotne zmiany kierunku lub ryzyka, nie zatwierdza każdej technicznej iteracji.

## 4. Ciągłość pracy i zasoby
Obowiązuje AGENTS.md oraz protokół głosowy z README.md. Checkpoint nie kończy tury sam z siebie. Zapisuj postęp na bieżąco, kontynuuj niezależne prace, nie zatrzymuj się dla raportu. Przy rzeczywistym ograniczeniu sesji zabezpiecz stan, zwolnij własne wejścia i powiadom użytkownika o potrzebnym wznowieniu. Nie obiecuj pracy po zakończeniu odpowiedzi. Przy wymianie Dyrygenta zaktualizuj HANDOFF.md i PROGRESS.md, nie uruchamiaj dwóch równoległych Dyrygentów.

## 5. Pierwsze przydziały — sugestia, nie sztywne etapy
- CC-A — transport i rzeczywisty cykl komunikacji: obecny krytyczny blocker NOT_SENT, diagnoza na podstawie ab8c07d, techniczna weryfikacja transportu i test ograniczony do istniejących rozmów testowych. Jeśli automatyczny transport nie jest technicznie możliwy lub niezawodny, dostarcz użyteczny ręczny workflow i jawne ograniczenie. Własność adaptera/transportu, testów komunikacji i ewentualnego slotu pulpitu.
- CC-B — użytkowalność: rejestr, konfiguracja, uruchamianie, panel i procedura obsługi; bez przejmowania pulpitu i bez zmian plików CC-A. Może działać równolegle tylko po ustaleniu rozłącznej własności. Nie buduj rozbudowanego GUI; priorytet to szybki start i bezpieczna obsługa.
- Weryfikacja/integracja — Dyrygent, ewentualnie osobny CC-V tylko jeśli potrzeba. Wdrożenie do PWG v3 po rzeczywistym potwierdzeniu odpowiednich kryteriów; nie na podstawie samych fixture. Automatyzacja tworzenia nowych rozmów pozostaje zależna od zweryfikowanego transportu.

Dyrygent może scalić lub zmienić te przydziały po sprawdzeniu aktualnego stanu, jeśli to przyspieszy MVP. Nie przesuwaj powrotu do PWG v3 z powodu kosmetycznych funkcji. Decyzja o uruchomieniu produkcyjnym wymaga uczciwego opisu ograniczeń.
