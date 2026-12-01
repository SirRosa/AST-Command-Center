# AGENTS.md — AST Command Center

Obowiązuje wszystkich wykonawców i Dyrygenta. Przed pracą przeczytaj README.md, CONDUCTORS.md, HANDOFF.md, aktualny PROGRESS.md oraz dokumenty dotyczące zadania. Najnowsza jawna decyzja użytkownika ma pierwszeństwo. Zasady zaadaptowane z PWG v3 AGENTS.md i CONDUCTORS.md (main, commit 5e4be8fc568486537f45a5269a55da8bcb2bc9cf).

## Cel i ograniczenia

**Decyzja użytkownika — CHAT-ONLY (2026-11-30):** Dyrygenci i Wykonawcy działają wyłącznie w zwykłych rozmowach ChatGPT, korzystając z dotychczasowych narzędzi GitHub/ReMCP. Codex (CLI, SDK, app-server), ChatGPT Work, API modelowe i inne tryby inferencji są poza zakresem; nie używać ich jako transportu, fallbacku ani zależności MVP. Nie czekać na odnowienie ich limitów. Cel: automatyczne przekazanie krótkiego powiadomienia do zwykłego czatu; nie odczytywać odpowiedzi ani prywatnych API, nie obchodzić zabezpieczeń ani limitów. Jeśli brak niezawodnego transportu, zgłosić techniczny BLOCKED i zachować ręczny panel.

**Doprecyzowanie użytkownika — 2026-12-01:** W dotychczasowej analizie nie wskazano konkretnego zakazu samego przekazywania krótkich wiadomości wejściowych w zwykłym interfejsie. Brak indywidualnej zgody OpenAI nie jest odrębnym blokerem projektu ani przesłanką do powtarzania audytów regulaminowych. Nie jest to gwarancja zgodności każdej implementacji. Obowiązują warunki usługi (https://openai.com/policies/eu-terms-of-use/), w szczególności zakaz automatycznego pozyskiwania danych/odpowiedzi, obchodzenia ograniczeń i zabezpieczeń oraz zakłócania usługi. Jeśli pojawi się konkretna sprzeczność z zasadami, zgłosić ją z podstawą. Aktualny bloker: techniczna niezawodność transportu i weryfikacja gotowości rozmowy. Nie uruchamiać starego live POC ani produkcji bez przewidzianego odbioru technicznego.

- Priorytet: możliwie szybko uzyskać użyteczny Command Center i wznowić PWG v3. Nie rozbudowuj infrastruktury, etapów i raportów bez wpływu na ten cel.
- GitHub przechowuje zadania, kod, raporty i trwałą wiedzę. Lokalny projekt: D:/0 Sirro/AST-Command-Center. ReMCP służy do prac lokalnych; nie używaj pulpitu, kiedy wystarcza praca w tle.
- Nie ingeruj w działających agentów PWG v3, Unreal ani ich sloty. Jeden właściciel zapisu danego zakresu plików i jeden właściciel fizycznego pulpitu. Dyrygent przydziela zasoby.
- Nie publikuj kluczy, prywatnych URL rozmów, baz danych, logów zawierających dane osobowe. Nie obchodź zabezpieczeń ani ograniczeń usługi. Automatyczny transport ChatGPT nie jest jeszcze zweryfikowany technicznie. Jeśli nie jest niezawodny, zachowaj działający tryb ręczny.

## Wykonanie i dowody
- Wykonawca otrzymuje cel, zakres własności, granice bezpieczeństwa i kryteria odbioru. Sam wybiera metodę; nie wymaga akceptacji każdego technicznego kroku.
- Sprawdź HEAD, istniejące zmiany, procesy i blokady. Nie powtarzaj zaakceptowanych testów, chyba że zmiana wpływa na ich ważność. Badaj rzeczywiste problemy, nie mnoż hipotetycznych scenariuszy.
- Testuj proporcjonalnie do ryzyka. Rozróżniaj PASS, PASS_SCOPED, FAIL, BLOCKED i NOT_RUN; symulacja nie jest testem produkcyjnym. Commituj własne zmiany w uzgodnionej gałęzi, sprawdź rzeczywisty SHA i wynik testów. Nie nadpisuj pracy innego agenta.
- Raporty i checkpointy zapisuj podczas pracy. Nie zatrzymuj się wyłącznie dla raportu; kontynuuj niezależne działania. Kończ turę przy zakończeniu zadania, rzeczywistej potrzebie interwencji, handoffie lub rzeczywistym ograniczeniu czasu/kontekstu. Nie deklaruj dalszej pracy po zakończeniu tury bez rzeczywistego mechanizmu.
- W razie wymiany wykonawcy zostaw krótki handoff: stan, SHA, zakres, wyniki, dowody, procesy i blokady, następny krok. Nie zaczynaj zadania od zera.

## Głos i pulpit
Obowiązuje protokół z README.md i DESKTOP-PROTOCOL.md. Używaj Clementine / polskiego TTS bez zmiany głośności. Obowiązkowy komunikat bezpośrednio przed rzeczywistym przejęciem i po oddaniu pulpitu, oraz istotny postęp przy zajętym pulpicie (orientacyjnie co 5 minut przy dłuższej ciszy). Wskaż ID, wynik, następny test, X/Y jeśli znane i stan pulpitu. Poza slotem unikaj drobnych alertów. Zgłaszaj głosowo niezbędną decyzję lub działanie. Głos nie zastępuje zweryfikowania fokusu i zgody na wejście. Nie rezerwuj pulpitu na przygotowania, nie steruj równocześnie z użytkownikiem. Jeśli głos lub dostęp do właściwego okna nie jest pewny, wstrzymaj fizyczny input i wykonuj niezależną pracę.
