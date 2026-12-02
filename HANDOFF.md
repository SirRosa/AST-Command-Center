# HANDOFF — Dyrygent CC-3 / 2026-12-01 15:33 CET

**Najnowsza decyzja użytkownika — CC-A5 i dyscyplina wykonawcza (2026-12-02).** Pełny mandat A3/A4, w tym nadrzędność techniczna nad CC-3 i autonomia w granicach rzeczywistych uprawnień, dziedziczy A5. A4 i A3 są historycznymi wykonawcami. Aktualny przydział i zasady: [tasks/CC-A5-Execution-Reset.md](tasks/CC-A5-Execution-Reset.md). Użytkownik potwierdził niedostępność oryginalnej odmowy A3: zakończyć jej analizę, nie żądać ponownie dokumentu i nie traktować jej jako ogólnej blokady niezależnych działań. Faktycznie odrzuconych operacji nie powtarzać ani nie obchodzić, nie zakładać ich odblokowania. Wykonawcy samodzielnie rozwiązują własne bieżące problemy, realizują wszystkie dostępne istotne kroki i zapisują checkpointy podczas tury; nie kończą jej po pojedynczej czynności, jeżeli istnieje dalsza dozwolona praca. Limit 15 minut nie jest obowiązkiem sztucznego przedłużania odpowiedzi. Eskalować tylko konkretną niezbędną interwencję. Gdy rzeczywisty bloker nie ma obecnie rozwiązania, jawnie oznaczyć zakres BLOCKED_UNRESOLVED i przejść do niezależnego pakietu, jeśli istnieje. Nie wymuszać obejścia ograniczeń ani powtórzeń testów. Parallel First: A5 jedyny integrator i właściciel wdrożenia, C2 adapter, D2 niezależny odbiór.

**Najnowsza decyzja użytkownika — A4 FULL PROJECT AUTONOMY:** CC-A4 dziedziczy pełny mandat A3 w AST Command Center, jest nadrzędny technicznie wobec Dyrygenta CC-3 i może samodzielnie podejmować decyzje, kierować pracami, instalować, modyfikować i przeładowywać rozszerzenia CC, testować oraz integrować dostawy bez dodatkowych zgód organizacyjnych. CC-3 wspiera i dokumentuje. Obowiązuje aktualny [handoff A4](tasks/CC-A4-Handoff.md), najnowszy README.md, AGENTS.md i CONDUCTORS.md; starsze przydziały A3 i bramki zgody Dyrygenta są historyczne. Nie zmienia to faktycznych uprawnień narzędzi, ograniczeń platformy, zasad ochrony danych i PWG v3 ani wymogu rzetelnej weryfikacji.

**Decyzja użytkownika — FOUNDATION_FIRST (2026-12-01).** Osiem rozszerzeń z sekcji README.md „Późniejsze rozszerzenia — DEFERRED / POST_FOUNDATION” (priorytety, zakleszczenia, zaawansowane ograniczanie częstotliwości, zapętlenia, panel decyzji, statystyki, harmonogram, raport zbiorczy) jest odłożonych do czasu rzeczywistego odbioru fundamentów i odrębnego przydziału. Nie delegować ani nie implementować ich obecnie; nie rozbudowywać zabezpieczeń kosztem niedziałającego transportu. DEC-012 i podstawowe obowiązujące warunki bezpiecznego transportu oraz limit 6 przed autonomicznym pilotażem pozostają bez zmian. Najpierw działający podstawowy cykl, potem rozszerzenia.

**Aktualizacja użytkownika — kolejka Testera (2026-12-01).** Docelowo Wykonawcy samodzielnie rejestrują gotowe zlecenia testowe i otrzymują wyniki przez istniejący routing CC i kolejkę projektu, zgodnie z README.md §5. Jeden Tester, Batch Testing First, bez zbędnych zgód Dyrygenta na rutynowe testy w dozwolonym zakresie; zachować dokładne piny, uprawnienia, deduplikację, wynik per scenariusz i końcowy odbiór Dyrygenta. To wymaganie planu po odbiorze transportu, nie zmiana DEC-012 ani wdrożona funkcja.

**Aktualizacja wymagań użytkownika (2026-12-01) — profilaktyka kontekstu, ciągłość zespołu i awaryjne następstwo.** Obowiązuje docelowy kontrakt README.md, sekcja „Ciągłość operacyjna i profilaktyka kontekstu”. Zachować limit 6 aktywnych tur CC, brak automatycznego monitorowania prywatnych chatów, CHAT-ONLY i istniejącą kolejkę. Nadzorca pozostaje niezależny; wyjątek: jedno kontrolowane powiadomienie awaryjne o utracie Dyrygenta, z możliwością czasowego przejęcia jego jedynego miejsca i przekazania go następcy. Nie traktować limitów usługi jak limitu długości rozmowy; nowy chat służy wyłącznie zachowaniu ciągłości przy wyczerpaniu kontekstu lub potwierdzonej awarii rozmowy, nigdy obchodzeniu ograniczeń usługi. Aktualizacja planu, nie gotowa funkcja ani nowe polecenie wykonawcze; DEC-012 bez zmian, realizacja po odbiorze transportu.

**Aktualizacja decyzji użytkownika (2026-12-01):** obowiązuje globalny limit 6 aktywnych tur (1 Dyrygent, maks. 4 Wykonawców, 1 Tester), wspólny dla projektów zarządzanych przez CC, bez niezależnych ręcznych rozmów użytkownika. Nadzorca poza rutynowym routingiem, wyjątek awaryjny w README.md §4.D. Szczegóły w README.md i AGENTS.md; stary dashboard 42 miejsc nie jest wymaganiem. Wdrożenie strażnika przed autonomicznym pilotażem, bez zmiany bieżącego DEC-012. Nie jest to oficjalny limit OpenAI ani potwierdzenie wdrożenia.

## Przejęcie odpowiedzialności
CC-3 przejmuje pełną odpowiedzialność od CC-2. Jeden aktywny Dyrygent; CC-2 kończy koordynację. Najpierw aktualne AGENTS.md (autonomia DEC-011B), CONDUCTORS.md (§7), README.md, niniejsza sekcja, ostatnie wpisy PROGRESS.md oraz tasks/CC-DEC-012.md na main. Starsze wpisy są historyczne; nie wczytuj wszystkich raportów ani logów bez potrzeby. Aktualny stan weryfikuj przez rzeczywiste GitHub refs, diffs i dowody. Nie rozpoczynaj pracy od nowa.

## Stan i ścieżka krytyczna
- T03 S->R: ONE_WAY_PASS_SCOPED niezależnie zaakceptowany. A3 report feddb3434d4529c01bd0d42672c53853303e01b8; implementation 4d84304113c20f39c135f84c99a6b322b56ae7fa; contract d170946e8f4d59f184d118c94203cdea001d8678; original ReMCP PID 15732 actual background=true, compositionAttempted=true, sendInvoked=true, exit 0. Receiver receipt/ACK on independent branch and matching nonce verified. T01/T02 retired. Do not repeat T03 forward.
- T03 reverse R->S: NOT_RUN at last inspected refs. Existing sender/receiver proof branch heads 2cb1e22ae7000f03503c028ae53fda50980d6e0d / 84c9a3cd3f60f538e7035039793746b8e5e86135; no reverse files. GitHub ACK is NOT reverse delivery.
- Continuous OS focus invariant not measured in T03 sr, consumed extension/local config/bearer removal pending/unverified. No physical input according to scoped evidence. No global host audit.
- Production MANUAL_ONLY; autonomous readiness UNKNOWN_BLOCKED. User-armed exact isolated target is not general unattended readiness. No automatic release of unknown chats, no bypass, output/history extraction or private API.

## Active executors — do not reassign prematurely
| Agent | Branch / observed pin | Status and next |
|---|---|---|
| CC-A3 | work/cc-a3-transport-poc / 0a94c945a489ddd561239ff280b21399f137396c | ROUNDTRIP_AND_TARGET_BINDING IN_PROGRESS. Six new files in transports/mv3_roundtrip/ since forward report, no final report at inspection. Owns worker/bridge. Prioritize actual R->S and exact registered binding; then provide minimal generic Queue prompt command + final authorization binding for C2. |
| CC-C2 | work/cc-c2-mv3-integration / 0baec5e17d864661269e541fc4205131d2960d5d | MV3_CC_BRIDGE ACCEPTED_OFFLINE_SCOPED, 17/17 actual Windows CI 46668337669/job 142716322374 on 56df997a3505829ceecfa884d20bba115ea8f84e; actual worker wiring pending. R reverse sender when A3 prepares safe exact target; preserve proof branch. |
| CC-D2 | work/cc-d2-transport-verification / c302dad417b4f3b4dfd79e7126af468401019e8f | T03_INDEPENDENT_ACCEPTANCE ACCEPTED_SCOPED; next independently verify actual reverse, then assembled bridge once ready. No repeat sr or new regression before candidate. |

C2 delivery: tasks/CC-C2-DEC-012-Delivery.md and tasks/CC-C2-DEC-012-Interface.md at its pin. D2 delivery: tasks/CC-D2-DEC-012-T03-Acceptance.md at its pin. No merges of DEC-012 worker branches yet. Accepted main base contains 332/332 Windows regression + HTTP/worker fixture checks; not live transport. Older cutover d12267641e219279fb29421a1a19077b2d1a2d7e and operator workflow ba78b920ddc30b66204c946860045085fb3b4f91 accepted offline but integration deferred. Do not reopen these until transport gate. Bonus dashboard remains in README/reference, not MVP gate.

## Next decisions
1. Fetch current A3/C2/D2 refs and T03 proof branches; if new final evidence, verify and accept actual result, do not merely ask user to forward report. If A3 still working, preserve its autonomy. C2 acts as reverse sender only under prepared binding and finished A3 receiver turn.
2. Actual reciprocal proof (fresh reverse nonce, pinned contract, source action and independent receipt) -> D2 independent verdict. No auto retry of uncertain effect.
3. Minimal assembled integration with existing Queue, no second dispatcher/registry. C2 adapter fake-command tests passed; A3 actual command and generic Queue prompt/authorization still missing. Preserve UNKNOWN observation, exact claim, one-shot arm, pause/uncertainty/reconcile. D2 verifies integrated candidate and necessary regression only. Merge accepted deltas using exact head pins; not live deployment.
4. Controlled operational pilot after reciprocal and assembled acceptance, isolated registered targets, minimal user setup and explicit actual readiness limitations. Only then assess wider PWG use. Do not claim autonomy from one-shot armed proof.

## Operating rules / lessons from CC-2
- User wants fastest functional result, not speculative infrastructure. TRANSPORT_FIRST. Avoid repeating accepted tests and asking for ordinary permissions; DEC-011B grants bounded isolated test autonomy. Real tool authorization, target verification, security, physical desktop and shared resource boundaries remain binding.
- CHAT-ONLY (ordinary ChatGPT + GitHub/ReMCP), no Codex/Work/model API. Background First/Parallel First, no PWG/UE interference. No invented access or evidence. Verify actual commit, exact CI log/tested SHA and relevant diff. Do not fabricate context percentage.
- 15-minute project checkpoint maximum; ordinary checkpoint does not require conductor report. Final delivery or actual blocker only. Keep concise Polish prompts, separate code block per agent, actual commits on GitHub. Review context risk after each delivery, proactively rotate after long/complex assignments. Previous A2/C/D retired; do not reactivate. Do not reassign A3/C2/D2 without reason or overlap.
- CC-2 handoff is GitHub-only, no local process/slot or deployment by CC-2 in this turn. Current executor-owned local state and cleanup require verification by owner if relevant. No claims of background monitoring after response.
- User correction: CC-2 previously over-prioritized infrastructure and required needless authorizations, and failed proactive context rotation. Do not repeat these errors. A real forward delivery now proves feasibility, not finished product.

Checkpoint detail: PROGRESS.md commit b46bae0c243bfae275c37de51bc6d2f663fd123b. Decision: tasks/CC-DEC-012.md at 51e20853d1dada79001e3a4dd7958b152d53ac04. Earlier handoffs below are historical.

---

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
