# PROGRESS.md — AST Command Center

2026-11-30 — koordynacja przejęta. Baseline main 717fbe04631ab7b05e09f0ebd28dc59ced06eeab; kod ab8c07dec99de76ee7bd90ab6aaa4312607e8a3c. Stan lokalny według HANDOFF: serwer POC zatrzymany, kolejka PAUSED, pulpit zwolniony; nie sprawdzano lokalnie w tej turze. Brak otwartych PR na moment odczytu. Nie powtarzano testów.

| Zakres | Status | Dowód / następny krok |
|---|---|---|
| Dispatcher, SQLite, GitHub, zasoby, protokół v2 | PASS_SCOPED | 42/42 unit według handoff; e1f36c0, ab8c07d |
| Chrome, dostawa do ukrytej karty localhost | PASS_SCOPED | dc3f5c8; nie dowód realnego transportu ChatGPT |
| Głos i slot pulpitu | PASS_SCOPED / odsłuch NOT_RUN | 4fe122a; rzeczywiste request/release, słyszalność niepotwierdzona |
| CC-A: wspierany transport | ASSIGNED / oczekuje uruchomienia czatu | [Polecenie](tasks/CC-A.md); work/cc-a-transport; adapter i fixture, bez pulpitu; NOT_SENT pozostaje nierozpoznany |
| CC-B: rejestr, panel, konfiguracja i start | ASSIGNED / oczekuje uruchomienia czatu | [Polecenie](tasks/CC-B.md); work/cc-b-operator; rdzeń i panel manualny, bez pulpitu; niezależne od A |
| Integracja i odbiór | NOT_RUN | Dyrygent: sprawdzenie SHA/diff/dowodów, scalanie kolejno i jeden celowany odbiór użytecznego workflow |
| PWG v3 | NOT_RUN | nie ingerować w działające zadania; powrót po odbiorze użytecznego trybu, autonomia tylko po dowodzie |

Decyzja koordynacyjna: A i B mogą rozpocząć równolegle; odrębne checkouty/bazy/porty, żaden nie dostaje slotu pulpitu/UE. Własność plików w poleceniach. Automatyczny transport zwykłego ChatGPT pozostaje wstrzymany: regulamin UE zakazuje programowego pozyskiwania danych/outputu i obchodzenia zabezpieczeń/limitów; brak potwierdzonego oficjalnego mechanizmu sterowania istniejącymi rozmowami, nie jest to dowód zakazu każdej automatyzacji wejścia. Oficjalny Codex exec/SDK/app-server to kandydat, nie zamiennik istniejących czatów bez sprawdzenia. Bez zakupów/API billing i zmiany konta. Tryb ręczny ma być gotowy niezależnie od A. Nie powołuje się dodatkowego audytora. Nie odblokowywać starego POC; nie zmieniać głównego projektu PWG. Brak RUNBOOK.md w root; właściwy plik to tests/poc-live-02/RUNBOOK.md.

Następny krok: operator uruchamia dwa czaty z poleceniami A/B; Dyrygent odbiera rzeczywiste dostawy i integruje. Nie oznacza to, że agenci już pracują.
