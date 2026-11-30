# PROGRESS.md — AST Command Center

2026-11-30 — koordynacja przejęta. Baseline main 717fbe04631ab7b05e09f0ebd28dc59ced06eeab; kod ab8c07dec99de76ee7bd90ab6aaa4312607e8a3c. Stan lokalny według HANDOFF: serwer POC zatrzymany, kolejka PAUSED, pulpit zwolniony; nie sprawdzano lokalnie w tej turze. Brak otwartych PR na moment odczytu. Nie powtarzano testów.

| Zakres | Status | Dowód / następny krok |
|---|---|---|
| Dispatcher, SQLite, GitHub, zasoby, protokół v2 | PASS_SCOPED | 42/42 unit według handoff; e1f36c0, ab8c07d |
| Chrome, dostawa do ukrytej karty localhost | PASS_SCOPED | dc3f5c8; nie dowód realnego transportu ChatGPT |
| Głos i slot pulpitu | PASS_SCOPED / odsłuch NOT_RUN | 4fe122a; rzeczywiste request/release, słyszalność niepotwierdzona |
| CC-A: transport CHAT-ONLY | REASSIGNED / autonomia BLOCKED | [Skorygowane polecenie](tasks/CC-A.md); dostawa e0d71a2 PASS_SCOPED fixture, Codex poza zakresem, NOT_SENT nierozpoznany; nie scalać adaptera Codex |
| CC-B: rejestr, panel, konfiguracja i start | DELIVERED / PASS_SCOPED wg raportu, odbiór oczekuje | 1aabcb3c23e3900f7f6502c091129da68d630635; 38/38, GitHub fixture i Chrome headless wg raportu; Start-Command-Center.cmd, port 8876; niezależne od A |
| Integracja i odbiór | NOT_RUN | Dyrygent: sprawdzenie SHA/diff/dowodów, scalanie kolejno i jeden celowany odbiór użytecznego workflow |
| PWG v3 | NOT_RUN | nie ingerować w działające zadania; powrót po odbiorze użytecznego trybu, autonomia tylko po dowodzie |

**Decyzja użytkownika — CHAT-ONLY (2026-11-30):** Dyrygenci i Wykonawcy działają wyłącznie w zwykłych rozmowach ChatGPT, korzystając z dotychczasowych narzędzi GitHub/ReMCP. Codex (CLI, SDK, app-server), ChatGPT Work, API modelowe i inne tryby inferencji są poza zakresem; nie używać ich jako transportu, fallbacku ani zależności MVP. Nie czekać na odnowienie ich limitów. Cel: automatyczne przekazanie krótkiego powiadomienia do zwykłego czatu wyłącznie dozwolonym mechanizmem; nie odczytywać odpowiedzi ani prywatnych API, nie obchodzić zabezpieczeń ani limitów. Jeśli brak potwierdzonego dozwolonego sposobu, zgłosić BLOCKED dla autonomii, zachować ręczny panel jako rozwiązanie tymczasowe. Nie oznacza to gwarancji braku limitów samego ChatGPT.

CC-A: wynik Codex quota [0,100] nie jest blockerem projektu po decyzji CHAT-ONLY. Eksperyment pozostaje w historii własnej gałęzi; nie scalać ani wznawiać. CC-B: niezależny odbiór SHA/diff/dowodów, panel ręczny jako fallback, nie pełne MVP autonomiczne. Bez zmian lokalnych, uruchamiania produkcji lub PWG v3 w tej turze. Następny krok: przekazać CC-A korektę; Dyrygent weryfikuje CC-B. Nie uruchamiać starego POC; nie zmieniać głównego projektu PWG.
