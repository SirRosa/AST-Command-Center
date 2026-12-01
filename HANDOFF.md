# HANDOFF — CC-2 DEC-012
T03 actual background MV3 one-way transport corroborated by conductor (actual ReMCP 15732, exact nonce/receipt/ACK); D2 independent acceptance pending. See DEC-012 and PROGRESS.md for pins. A3 owns reverse and narrow target binding; C2 offline minimal bridge plus R reverse sender; D2 independent verifier. Existing branches retained; new C2 integration branch work/cc-c2-mv3-integration. DEC-011B autonomy applies; no repeat of T03 forward, no extra infrastructure, no production/PWG, no automated output extraction/bypass. Roundtrip NOT_RUN, autonomous readiness UNKNOWN_BLOCKED, MANUAL_ONLY. Noncritical work deferred. Earlier handoffs below historical.

---

# HANDOFF — aktualizacja DEC-011B

Dyrygent CC-2 pozostaje właścicielem. Najnowsza decyzja użytkownika: autonomiczne izolowane testy bez powtarzanych zgód organizacyjnych. Obowiązują DEC-011B w tasks/CC-DEC-011.md, sekcja Autonomia wykonawcza w AGENTS.md i §7 CONDUCTORS.md. A3=S, C2=R, D2 niezależny odbiór. A3 i C2 samodzielnie realizują T01 w obu kierunkach w bezpiecznym zakresie, jeśli dokładne cele, stan rozmów i rzeczywisty dostęp są potwierdzone. D2 sprawdza dowody po próbie. Wymagania rzeczywistej autoryzacji narzędzi, ochrony współdzielonych zasobów, zakazu fizycznego inputu, prywatnych API, odczytu odpowiedzi/historii i obchodzenia zabezpieczeń pozostają. Brak ręcznego relay. Transport NOT_RUN; MANUAL_ONLY; nie rozwijać funkcji pobocznych. Poprzednie wpisy poniżej są historyczne w zakresie zastąpionych wymogów organizacyjnych.

---

# HANDOFF — Dyrygent CC-2 — DEC-011 TRANSPORT_FIRST

CC-2 remains conductor. User requested replacement of all three executors and prioritization of real chat-to-chat transport before any more infrastructure. A2/C/D RETIRED; verified delivery pins and scope in tasks/CC-DEC-011.md and PROGRESS.md. D integration merged PR #22 (332/332); A2 cutover and C operator workflow accepted offline but integration deferred. Successors CC-A3 (transport PoC), CC-C2 (minimal independent receiver proof), CC-D2 (verification), separate branches from eb30fd99bf0ac528292a07af90a26b996e0e4e3f. Do not restart accepted work. No automated readiness claim, no production deployment, no legacy live, no automated reply/history extraction or private endpoints. A3 actual one-shot UI action requires separate explicit target/slot authorization; C2/D2 local slots denied. Prior P01 manual success is not automated transport. Freeze other work until actual one-way proof/roundtrip or concrete blocker. Context risk reviewed after each delivery, no fictional usage measurement. Older handoffs below are historical.

---

# HANDOFF — Dyrygent CC-2 — aktualizacja DEC-010

**CC-2 nadal prowadzi projekt; nie jest to polecenie wymiany.** Aktualny stan w PROGRESS.md i tasks/CC-DEC-010.md. DEC-008 przyjęty na main (PR #19, 314/314 Windows CI). CC-C P01 przyjęty runtime scoped/manual (PR #20, rzeczywiste GitHub/ReMCP, dwa ręczne potwierdzenia, zwolnienie W, końcowy ACK C, cleanup wg raportu; nie drugi release C). Nie powtarzać P01. CC-A2 turn binding przyjęty offline (14/14 Windows CI), PR #21 na integration/cc-dec-009 8f8dda2aba9558644bc7d338d047e9d49a9b54e6, oczekuje weryfikacji CC-D. A2 implementuje fixture cutover, C upraszcza powtarzalny operator-assisted workflow na osobnych gałęziach. Wszystkie lokalne sloty DENIED, GitHub/CI GRANTED. MANUAL_ONLY; real readiness UNKNOWN_BLOCKED; auto transport/real lifecycle NOT_RUN. Bonusowy dashboard zachowany, nie bramka MVP. Następny krok: odbiór D/A2/C. Starsze handoffy poniżej są dowodami historycznymi.

---

# HANDOFF — Dyrygent CC-2 — aktualizacja DEC-009

**CC-2 nadal prowadzi projekt; nie jest to polecenie wymiany.** Aktualny stan w PROGRESS.md i tasks/CC-DEC-009.md. CC-C rzeczywisty izolowany smoke ReMCP przyjęty scoped (337d49536c9fab2163c97c47669c494c19681e0f, PR #17); 10 kontroli, exit 0 i cleanup według raportu. CC-A2 ingress base przyjęty offline (19e7943e72db596b241338dab202f34e7e7e371c, 18/18 Windows CI), PR #18 na integration/cc-dec-008 6310dfdf17e83c506d9c69a2c8f1abcd8658746e, oczekuje weryfikacji CC-D. A2 implementuje turn binding na osobnej gałęzi, C ma warunkowy izolowany slot dla ręcznego pilota z rzeczywistym GitHub ingress, bez automatycznego UI, PWG, pulpitu, UE, heavy I/O i produkcji. D/A2 lokalne sloty DENIED. MANUAL_ONLY; real readiness UNKNOWN_BLOCKED; auto transport/real lifecycle NOT_RUN. Następny krok: odbiór D/A2/C zgodnie z zależnościami DEC-009. Starsze handoffy poniżej są dowodami historycznymi.

---

# HANDOFF — Dyrygent CC-2 — aktualizacja DEC-008

**CC-2 nadal prowadzi projekt; nie jest to polecenie wymiany.** Aktualny stan: PROGRESS.md i tasks/CC-DEC-008.md. DEC-006 przyjęta/scalona (PR #14, 558d38eea83940902afa0a008a17f12c39cd96c1, 292/292 Windows + HTTP/worker). Raporty A2/C DEC-007 przyjęte offline i scalone PR #15/#16, baseline 1bb22c99f031d11cd3e7d8cdfaa9d21b82da2681. CC-C ma warunkowy slot wyłącznie izolowanego smoke ReMCP (bez PWG, pulpitu, UE, heavy I/O, produkcji), CC-A2 implementuje minimalny ingress offline, CC-D oczekuje konkretnego wyniku do integracji. MANUAL_ONLY; real readiness UNKNOWN_BLOCKED, auto transport/real lifecycle NOT_RUN. Następny krok: rzeczywisty wynik C oraz niezależny odbiór A2. Starsze handoffy poniżej są dowodami historycznymi.

---

# HANDOFF — Dyrygent CC-2 — aktualizacja 2026-12-01

**CC-2 przejął koordynację. Nie jest to polecenie wymiany CC-2.** Aktualny stan w końcowej sekcji PROGRESS.md i decyzji tasks/CC-DEC-007.md. DEC-005 scalona na main (9d97cc0e692acbe2b0964ace09681b89ff517141); A2/C DEC-006 przyjęte offline i zintegrowane na integration/cc-dec-006 (52593eb5291ed3b71c4ccc9eb62fb77fcdbddcbe), oczekują wspólnej weryfikacji CC-D. CC-C przygotowuje izolowany smoke, CC-A2 kontrakt ingress. GitHub/CI GRANTED, lokalne sloty DENIED. MANUAL_ONLY; real readiness UNKNOWN_BLOCKED; auto transport/deployment NOT_RUN. Następny krok: odbiór CC-D, merge, oddzielnie autoryzowany smoke. Bez ingerencji w PWG. Poniższy handoff zachowany jako historyczny dowód, nie aktualne przydziały.

---

# HANDOFF — Dyrygent CC-2 — 2026-12-01

**Aktualny handoff, nadrzędny wobec historycznego opisu poniżej.** Użytkownik zarządził wymianę Dyrygenta po trzech błędach odpowiedzi. Przejmij całą odpowiedzialność za AST Command Center. Poprzedni Dyrygent kończy pracę. Nie uruchamiaj dwóch równoległych Dyrygentów.

## Punkt wznowienia
- Repo: SirRosa/AST-Command-Center. Main przed handoffem: 023ee2e053dde8a9bd19deabff9f53d737036e7d. Aktualne wymagania: README.md, AGENTS.md, CONDUCTORS.md; stan PROGRESS.md; obowiązująca decyzja tasks/CC-DEC-006.md. Czytaj selektywnie i zachowaj kontekst.
- DEC-004 już na main: PR #8, 5e9ec460b9d0a09406ea5dc7c2ba922aace730a2; Windows 214/214 PASS.
- CC-D dostarczył FINAL_DEC005_VERIFY PASS_SCOPED. integration/cc-dec-005 HEAD 7ed46a378d77fd2885f00ae26e95a527ab970c4c; report tasks/CC-D-DEC-006-Delivery.md w tym commicie. Poprzedni Dyrygent rzeczywiście zweryfikował ref/diff/raport i CI 46627639960, job 142573467226, tested SHA 27a4a67cd79588a8d1dec6b67c1ed8f9206ac45e: 243/243 PASS + HTTP/Service Worker. Po CI dodano tylko raport. Delta od 82d314f wyłącznie workflow, test harness MV3 i raport; wcześniejszy net::ERR_ABORTED przed wykonaniem fixture, poprawka harnessu, nie retry transportu. FINAL_DEC005_ACCEPTED_SCOPED. **Merge do main PENDING** — przerwanie odpowiedzi, nie wykonano PR ani merge. Sprawdź bieżący main/ref i wykonaj przypięty merge, zachowując dokumenty Dyrygenta; nie powtarzaj pełnego CI bez nowej przesłanki. Main przed handoffem różnił się od 5e9ec46 tylko PROGRESS.md i decyzją DEC-006.
- CC-C TELEMETRY_REPORTING_ACCEPTED_OFFLINE_SCOPED, work/cc-c-telemetry-reporting 8e07183a61afb8a67400355af35f83510e9c3057; Windows CI 46627479500 84/84, 25 nowych, logi sprawdzone. Raport tasks/CC-C-DEC-006-Delivery.md. Nie scalono. Resolver statycznie zgodny z pośrednim pinem A2 f3cb7fc; combined runtime NOT_RUN. CC-C oczekuje przydziału.
- CC-A2 CHAT_LIFECYCLE_BASE: work/cc-a2-chat-lifecycle, ostatnio odczytany head c884c21394d19f88bce567ff5a30899a63fcb9da. **Brak końcowego raportu użytkownika w tym czacie i brak odbioru**; sprawdź dostawę przed akceptacją. Nie resetuj gałęzi ani nie nadpisuj pracy A2.
- Po odbiorze A2: połącz przypięte rozłączne dostawy C/A2 na osobnej integracji od aktualnego main, weryfikuj wspólne SQLite, resolver, zmianę generacji, stare granty/resume, queue preservation, brak podwójnego routingu; test_telemetry_reporting i lifecycle do trwałego Windows workflow. Dyrygent może oddelegować integrację/weryfikację CC-D. Nie przyjmować statycznej zgodności jako runtime.
- Następny użyteczny rzeczywisty krok po integracji: izolowany runtime smoke istniejącego agent_control przez ReMCP (provisioning, status, scope, wspólna kolejka, deklarowane metryki i checkpointy z prawdziwym resolverem, brak fałszywych liczników). Wymaga odrębnej autoryzacji lokalnej i izolowanego testu; nie uruchamiaj samowolnie produkcji. Można następnie zweryfikować ręcznie wspomagany cykl raportu.

## Granice i wymagania
- MANUAL_ONLY; real readiness UNKNOWN_BLOCKED; auto transport NOT_RUN. REF03 ręczny ACK i release zaakceptowane. MV3 auto delivery i resume tylko localhost fixture; realna sonda activeTab potwierdziła foreground/hidden dostęp scoped, nie niezależną gotowość. Kontrakt A2 DEC-005 b565090 wyjaśnia PRE_COMPOSITION BLOCKED, PRE_SUBMIT PARTIAL; brak Stop, release, logiczny IDLE i publiczny status nie dowodzą gotowości. Nie powtarzaj zaakceptowanych pomiarów, REF03 ani audytów bez konkretnej nowej przesłanki. Bez obchodzenia ograniczeń i zabezpieczeń, prywatnych endpointów, automatycznego odczytu odpowiedzi/historii.
- Docelowo agenci sami obsługują Command Center przez ReMCP; panel dla użytkownika do nadzoru, wyjątków, decyzji i rekoncyliacji. Telemetria kontekstu: liczniki z wiarygodnych źródeł, historia generacji i kalibracja empiryczna; realne zużycie UNKNOWN, brak danych nie jest zerem. Kalibracja dotychczas tylko syntetyczna. Chat lifecycle: tworzenie/nazwy/rejestr/bezpieczny handoff zarówno dyrygentów, jak wykonawców; pool kart bez 50 stale otwartych rozmów, zasoby i głos według README. Nie uzależniaj całego MVP od kosmetyki.
- CHAT-ONLY (GitHub/ReMCP), Windows/Chrome only. Nie używaj Codex, Work, model API, lokalnego LLM. Nie ingeruj w PWG v3, aktywne procesy, cudze sloty. GitHub/CI GRANTED; lokalne sloty DENIED w aktualnych przydziałach. W bieżącej pracy Dyrygent nie uruchamiał lokalnych procesów ani nie wykonywał wdrożenia. Nie deklaruj stanu całego hosta bez pomiaru.
- Parallel First, 2–3 wykonawców tylko gdy zadania są niezależne, jeden integrator. Maksymalnie 15 minut na checkpoint, kontroluj kontekst wcześniej, używaj skróconych wyników narzędzi zamiast pełnych logów. Rzeczywiste commity i weryfikacja ref/diff; krótkie osobne prompty dla wykonawców. Nie obiecuj pracy po końcu tury.

---

## Archiwum poprzedniego handoffu (nie aktualne polecenia)

# AST Command Center — handoff 2026-11-30

**Decyzja użytkownika — CHAT-ONLY (2026-11-30):** Dyrygenci i Wykonawcy działają wyłącznie w zwykłych rozmowach ChatGPT, korzystając z dotychczasowych narzędzi GitHub/ReMCP. Codex (CLI, SDK, app-server), ChatGPT Work, API modelowe i inne tryby inferencji są poza zakresem; nie używać ich jako transportu, fallbacku ani zależności MVP. Nie czekać na odnowienie ich limitów. Cel: automatyczne przekazanie krótkiego powiadomienia do zwykłego czatu; nie odczytywać odpowiedzi ani prywatnych API, nie obchodzić zabezpieczeń ani limitów. Jeśli brak niezawodnego transportu, zgłosić techniczny BLOCKED i zachować ręczny panel.

**Aktualizacja decyzji 2026-12-01:** zgodnie z [AGENTS.md](AGENTS.md) brak indywidualnej zgody OpenAI nie jest odrębnym blokerem. Obowiązuje techniczna weryfikacja transportu oraz rzeczywiste ograniczenia regulaminowe; nie powtarzać audytu bez nowej konkretnej przesłanki.

Dostawa CC-A e0d71a200d8a71a8423a9402ee4227fd7ed6d3e0 zawiera eksperyment Codex, który został odrzucony jako kierunek produktu; nie scalać adaptera Codex ani nie wznawiać jego testów po resecie. Historyczny opis poniżej pozostaje dowodem, a nie aktualnym poleceniem. Dostawy CC-A CHAT-ONLY 82713aa9a4ff099c3c161b765abe8b14b5262fa2 i CC-B 1aabcb3c23e3900f7f6502c091129da68d630635 zintegrowano w 7a28ac14373fdfff861d3a20f316856390435eb5. Regresja Dyrygenta 38/38 + HTTP i service worker PASS_SCOPED, legacy --live odrzucony. Aktualny stan w PROGRESS.md; panel ręczny gotowy do jednego rzeczywistego odbioru według OPERATOR.md. Autonomiczny transport nadal BLOCKED; NOT_SENT bez ustalonej przyczyny. Zadania czasowe nie zostały wybrane jako główny transport. Historyczny opis poniżej nie jest instrukcją wznowienia starego live POC.

## Adresat: nowy Dyrygent Command Center

Przejmujesz koordynację, nie wszystkie prace wykonawcze. Przeczytaj AGENTS.md, CONDUCTORS.md i PROGRESS.md; deleguj według rozłącznych zakresów. Dotychczasowy stan techniczny poniżej pozostaje ważny. Nie uruchamiaj samodzielnie całego kolejnego cyklu diagnostyki, jeżeli można go oddelegować.

## Stan i cel
Kontynuuj jedno zadanie: działający Command Center dla PWG v3, bez zbędnych przerw na raporty. Nie zaczynaj od nowa. Przeczytaj README.md, MVP-CHECKPOINT.md (starszy checkpoint), EVENT-PROTOCOL.md, DESKTOP-PROTOCOL.md, tests/poc-live-02/Protocol.md i RUNBOOK.md. Aktualny bazowy commit kodu: ab8c07dec99de76ee7bd90ab6aaa4312607e8a3c. Repo lokalne: D:/0 Sirro/AST-Command-Center. ReMCP, GitHub, Python 3.11, Chrome. Pracuj bez przejmowania fokusu, kiedy to możliwe. Użytkownik może pracować równolegle; nie dotykaj Unreal ani agentów PWG v3 w testach Command Center.

## Potwierdzone
- Ręczny, kontrolowany PoC dwóch rzeczywistych czatów przez ReMCP: tests/poc-20261130-01/RESULT.md (task/report/ack). Nazwy AST-TEST-Dyrygent i AST-TEST-Wykonawca. Prywatne URL w lokalnym mapowaniu %LOCALAPPDATA%/AST-Command-Center/poc-20261130-01-agents.json, nie publikować.
- Dispatcher SQLite, GitHub fetch i deduplikacja, pauza, rejestr agentów, blokady zasobów, bezpieczna rekoncyliacja, v2 kontraktu z osobnym release_correlation_id; test trzech cykli. Commit e1f36c0817cc0ce19163168ef14471f12ac07459.
- Zainstalowane rozszerzenie Chrome MV3: rzeczywisty test jednej wiadomości do ukrytej karty localhost PASS, bez aktywacji karty. Commit dc3f5c89ed8fa7d1f6b69fc8bd2b5172e52a351b. Nie oznacza to automatycznej komunikacji z ChatGPT.
- desktop_control.py: trwały, odrębny slot pulpitu i głos Clementine; mock testy, rzeczywiste polecenie dynamicznego TTS zwróciło NOTIFY_OK. W ostatniej turze rzeczywisty request i release zwróciły RESERVED i RELEASED, status null; fizycznego inputu nie użyto. Słyszalność niepotwierdzona. Commit 4fe122ab33716871719ac8ea0635cc0c22b9cb9c.
- Ostatni pełny zestaw: 42/42 unit PASS, HTTP, service worker z mock Chrome API i rzeczywisty izolowany Chrome fixture PASS. GitHub fixture PASS przed ostatnią zmianą diagnostyki. Brak końcowego testu produkcyjnego.

## Aktualny blocker
POC-LIVE-02: dwie istniejące rozmowy testowe, oddzielna lokalna baza %LOCALAPPDATA%/AST-Command-Center/live-poc-02/queue.sqlite3 i config.json; losowy klucz został ręcznie wprowadzony przez użytkownika do rozszerzenia, nie ujawniać, nie odczytywać ani przenosić przez czat. Limit 4 dostaw i allowlist 5 event IDs. Pierwsze zdarzenie cc-poc2-task1 odebrane z GitHuba, dwa NOT_SENT w logu, brak potwierdzonej dostawy. Kolejka PAUSED, C/W IDLE, zdarzenie QUEUED. Nie powtarzaj prób bez rozpoznania przyczyny. Ostatni commit ab8c07d dodaje ograniczone kody diagnostyczne odrzucenia; rozszerzenie nie zostało przeładowane po tej zmianie. Nie obchodź zabezpieczeń ani nie zmieniaj warunków gotowości na ślepo. Automatyczny transport zwykłego UI ChatGPT nie jest zweryfikowany technicznie; ustal przyczynę nieudanych dostaw na podstawie istniejących dowodów i fixture. Jeżeli nie jest niezawodny, zachowaj manualny transport. Nie odczytuj treści odpowiedzi UI, historii, prywatnych API, kluczy; dowody pochodzą z GitHuba.
- Poprzedni proces live_poc.py (15052) zakończony. Jego osierocony proces serwera 15456 zidentyfikowany jako ten konkretny test i wysłano sygnał zakończenia. Sprawdź port 8765 przed jakimkolwiek kolejnym uruchomieniem; nie zatrzymuj cudzych procesów.
- Rezerwacja pulpitu została zwolniona głosowo; status null. Użytkownik może korzystać z komputera. Karty testowe pozostawione, innych nie zmieniano.

## Następny krok
Zweryfikuj HEAD i aktualny stan, przyczynę NOT_SENT ustal bez naruszania zabezpieczeń. Ustal niezawodny transport; jeżeli automatyczny transport jest niedostępny, dokończ manualny workflow z panelu. Pozostałe prace: faktyczny cykl dwóch agentów na zweryfikowanym technicznie transporcie, bezpieczne tworzenie/rejestrowanie nowych agentów, ergonomiczny panel i uruchamianie, integracja protokołu z wykonawcami PWG v3. Nie deklaruj pełnej autonomii bez dowodów. Priorytet: możliwie szybkie wznowienie PWG v3, bez kolejnych zbędnych warstw infrastruktury. Raporty/checkpointy zapisuj podczas pracy, nie kończ odpowiedzi wyłącznie dla raportu; zakończ przy rzeczywistym blockerze, niezbędnej decyzji, zakończeniu zadania lub ograniczeniu sesji. Zawsze rzeczywisty commit. Głos obowiązkowy przed przejęciem i po oddaniu pulpitu, znaczący postęp przy zajętym pulpicie orientacyjnie co 5 minut; użyj istniejącego Clementine bez zmian głośności. Nie udawaj pracy po zakończeniu tury.
