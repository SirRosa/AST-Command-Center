# CC-A — Delivery — 2026-11-30

**Status: PASS_SCOPED (implementacja i fixture); BLOCKED (rzeczywisty autonomiczny cykl); NOT_RUN (inferencja, produkcja).**

## Wynik

- Odczytano wszystkie dokumenty wejściowe CC-A, w tym protokół zdarzeń, pulpitu, POC-LIVE-02 i diff ab8c07d. Aktualny main przy przydziale: 5b3b95ec59f7a84457a3d51afe8423b9d13c1e44. Oddzielny klon CC-A w LOCALAPPDATA, wspólny checkout pozostawiono na ab8c07d, bez zmian. Port 8765 był wolny; nie używano go. Nie odblokowano starego POC i nie przejęto pulpitu.
- NOT_SENT w historycznym POC nie daje diagnozy przyczyny. ab8c07d dodał do kolejki i JS rozróżnienie BUSY, DRAFT_PRESENT, URL_MISMATCH, EDITOR_NOT_EDITABLE, TAB_NOT_READY itd. W izolowanym Chrome potwierdzono poprawne kody BUSY, DRAFT_PRESENT, URL_MISMATCH. Nie odtwarzano historycznych prób na prawdziwym ChatGPT. Brak dowodu blokady konta lub konkretnego selektora.
- Zablokowano automatyczny transport zwykłego ChatGPT w zakresie CC-A: background.js obsługuje wyłącznie fixture; transport.js odrzuca nielokalne adresy przed dostępem do DOM; manifest 0.1.1 nie ma host permission ChatGPT; live_poc.py kończy się kodem 2 przed odczytem mapowania, bazy lub startem serwera. Stare zainstalowane rozszerzenie **nie zostało przeładowane** (nie wolno użyć starego live POC). Rdzeń command_center.py pozostaje własnością CC-B; Dyrygent powinien dopilnować, aby produkcyjna konfiguracja nie dopuszczała --live dla starego adaptera.
- Oficjalnie wspierany transport: Codex CLI exec/SDK/app-server. Na rzeczywistym PC: codex-cli 0.116.0, status "Logged in using ChatGPT". Nie jest to API istniejących rozmów zwykłego ChatGPT. Brak założeń o dostępności pluginów GitHub lub ReMCP wewnątrz Codex; adapter testowy wyłącza skonfigurowane integracje i notify na poziomie procesu, nie zmienia konfiguracji/logowania, usuwa typowe zmienne API key/base URL z procesu, korzysta z read-only sandbox i jawnego limitu czasowego. PowerShell wrapper .ps1 był zablokowany przez politykę systemu; użyto istniejącego native codex.exe bez zmiany polityki.
- Adapter transports/codex_exec.py: potwierdzenie istniejącej autoryzacji, oficjalny odczyt limitów app-server (stdio), fail-closed przed uruchomieniem modelu, JSONL zakończenia, brak automatycznych ponowień, niepewność przy przerwaniu/błędzie. transports/poc.py: jawna próba dwóch oddzielnych efemerycznych ról W/C, rzeczywiste GitHub task/report/release na własnej gałęzi przez zaufany host Git, osobne commity dokumentów i zdarzeń, unikalne korelacje i walidacja release. Nie jest to jeszcze zintegrowany dispatcher ani trwałe sesje z pamięcią.
- Pierwsze probe app-server nie odpowiadało. Lokalna diagnostyka bez inferencji wykazała błąd składni override mcp_servers; poprawiono klucze w commit d9a19f435e9eab632b813fb85bd98dfcafcfdc41. Ponowny **rzeczywisty** oficjalny odczyt limitów zakończył się wynikiem: `BLOCKED: included Codex usage at or above safety margin: [0, 100]`, proces exit 2. Jedno okno wykorzystane w 100%; nie rozpoczęto żadnej tury modelu, nie kupiono kredytów, nie użyto API billing. Próg 90% to konserwatywny własny warunek adaptera, ale rzeczywisty wynik 100% jest niezależnym blockerem. To nie jest dowód błędu Codex exec ani blokady konta.

## Dowody testowe

Testowany commit kodu: **5cb5b28f4332903bb7c6693eb29ac433bc29ac66**.
- `python -B -m unittest -v transports.test_codex_exec transports.test_poc`: 8/8 PASS, exit 0. Mock modelu + rzeczywisty izolowany lokalny bare Git remote: sześć rzeczywistych lokalnych commitów task/report/final i zdarzeń; weryfikacja SHA dokumentu, korelacji, release i HEAD remote; test braku publikacji/wywołania przy quota BLOCKED. **Nie są to commity GitHub i nie są dowodem inferencji.** Ostatni fixture HEAD lokalnego remote: 784dd69a420d0930f6a20517123b210cef706d37 (temporary directory usunięty przez test).
- `python -B test_service_worker.py`: PASS, rzeczywisty HTTP/SQLite + mock Chrome; dodatkowo blokada mode=live przed inject.
- `python -B test_chrome_fixture.py`: PASS, osobny headless Chrome z profilem tymczasowym i lokalnymi losowymi portami; blokady busy/draft/wrong URL, przyczyny, brak dostawy dla syntetycznego URL ChatGPT (bez nawigacji do domeny). Łączne uruchomienie z service worker zakończyło się exit 0 na dab764b1b396f4109c0fb1d812301f437cfca524; później zmieniano tylko transports/.
- `python -B live_poc.py run`: oczekiwany exit 2, LIVE_LAUNCHER_BLOCKED_PASS. Nie uruchomiono istniejącego live-poc-02.
- Lokalny GitHub push --dry-run na własnej gałęzi zakończył się exit 0; prawdziwego push z hosta dla raportu Codex nie wykonano z powodu limitu. Commity kodu potwierdzone przez GitHub connector, nie przez fixture.
- NOT_RUN: prawdziwe dwie tury Codex i cykl GitHub; resume, integracja z dispatcherem, produkcyjny transport, zainstalowane rozszerzenie 0.1.1, test realnych narzędzi GitHub/ReMCP w Codex, odsłuch powiadomienia.

## Dalszy krok / kontrakt dla Dyrygenta

Nie blokować CC-B i powrotu do PWG v3 w trybie ręcznym. Pozostawić zwykły ChatGPT w manual mode. Na nowo dostępnej kwocie Codex, w odseparowanym klonie **work/cc-a-transport** z aktualnym HEAD, dedykowanym pustym katalogiem poza repo i bez zmian konta: `python -B -m transports.poc --exe <native-codex.exe> --workspace <empty-dir>` (tylko preflight); dopiero gdy przejdzie, dodać `--live` dla jednego bounded testu dwóch tur. Nie ponawiać po rozpoczęciu run bez rekoncyliacji; istniejący katalog evidence blokuje kolejne uruchomienie. Nie uruchamiać na aktywnych projektach. W razie PASS zweryfikować remote commity i dopiero wtedy zdecydować o integracji z queue leases, persistent thread routing, pauzą i capability mapping. `run_turn(executable, workspace, prompt)` zwraca thread/message po potwierdzonym zakończeniu; Blocked oznacza stop przed turą, Uncertain nie upoważnia do ponowienia; samo zakończenie procesu nie oznacza release bez walidacji korelacji. PoC nie implementuje produkcyjnych blokad, odzyskiwania sesji, wieloagentowej trwałości i nie zmienia core.
 
## Oficjalne źródła (odczytane 2026-11-30)
- https://openai.com/policies/eu-terms-of-use/ — zakaz automatycznego pozyskiwania danych/outputu i obchodzenia zabezpieczeń/limitów; brak potwierdzenia wspieranego API do istniejących zwykłych rozmów, nie dowód zakazu wszelkiej automatyzacji wejścia.
- https://developers.openai.com/blog/codex-as-a-platform — oficjalne exec/SDK/app-server.
- https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan — logowanie przez ChatGPT, dostępność wg planu i limitów.
- https://help.openai.com/en/articles/20001625-understanding-chatgpt-and-codex-usage-limits — wspólna pula Plus/Pro/Business od grudnia, nie zakładać nielimitowanego transportu.
- https://developers.openai.com/codex/noninteractive — JSONL i ephemeral.
- https://developers.openai.com/codex/app-server — oficjalny odczyt account/rateLimits/read.
- https://raw.githubusercontent.com/openai/codex/rust-v0.116.0/codex-rs/app-server/README.md — protokół dla zainstalowanego wydania.

Zakres CC-B/main/PROGRESS/HANDOFF/PWG niezmieniony. Brak przejęcia pulpitu, nie zmieniano audio, nie ujawniono poświadczeń ani ID rozmów. Nie pozostawiono procesu modelowego.
