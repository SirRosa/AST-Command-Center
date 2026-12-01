# CC-SAMEWINDOW-AB-V016 — finite actual A/B exchange
Repozytorium: SirRosa/AST-Command-Center. Gałąź dowodów: cc-samewindow-ab-v016. Zadanie AB.
To wydzielony, jednorazowy test trzech faktycznych wiadomości przez istniejącą kolejkę i rozszerzenie Chrome; agent nie obsługuje przeglądarki ani nie oczekuje w pętli. Nie wykonuj zadań produkcyjnych. Nie kontaktuj się z użytkownikiem. Wykonaj tylko rolę określoną w faktycznie otrzymanej wiadomości, używając GitHub. Nie fałszuj odbioru. Każdy zapis w tej gałęzi wykonaj rzeczywistym commitem; zweryfikuj commit przed zakończeniem. Żadnego ręcznego przekazywania wiadomości, żadnego ponawiania wysyłki, żadnej kolejnej tury poza trzema określonymi wiadomościami. W razie ograniczenia usługi lub braku dostępu zakończ bez prób obejścia.

## Wspólny format potwierdzenia odbioru
Tylko po rzeczywistym nowym wejściu w swoim czacie, najpierw zapisz w `tests/cc-samewindow-ab-v016/receipt-<etap>.json` obiekt JSON dokładnie z polami:
project_id="CC-SAMEWINDOW-AB-V016", task_id="AB", event_id (z odebranego wejścia), correlation_id (z odebranego wejścia), sender, recipient, document={"repository":"SirRosa/AST-Command-Center","commit":pełny SHA dokumentu wskazanego w wiadomości,"path":dokładna ścieżka wskazana w wiadomości}, receipt_source="NEW_CHAT_INPUT", manual_relay=false, attempt=1. Bez dodatkowych pól. Nie wpisuj własnego SHA dowodu w document.commit; to SHA dokumentu z wejścia. Etapy: start, ab, ba.

## A — wejście v016-start (CONTROL -> A, v016-start-turn)
1. Odczytaj ten dokument z przypiętego commitu. Zapisz receipt-start.json zgodnie z formatem, przed następnymi czynnościami.
2. Utwórz `tests/cc-samewindow-ab-v016/task-b.md`: zadanie B to policzyć 13+29 i podać wynik, potwierdzając nonce AB-V016-SAME-WINDOW. W dokumencie wpisz pełny SHA tego kontraktu z otrzymanej wiadomości oraz polecenie B, aby odczytał kontrakt i wykonał tylko rolę B opisaną poniżej. Zapisz SHA własnego receipt-start.
3. Utwórz `tests/cc-samewindow-ab-v016/event-ab.json` dokładnie wg schematu 2 poniżej, wskazując rzeczywisty commit task-b.md. Zakończ turę; nie wysyłaj w interfejsie i nie nasłuchuj. Controller odczyta zdarzenie z GitHub i przekaże je B przez rozszerzenie.

## B — wejście v016-ab (A -> B, v016-ab-turn)
1. Zapisz receipt-ab.json zgodnie z formatem, używając SHA dokumentu task-b.md z faktycznego wejścia. Odczytaj przypięty task-b.md i kontrakt wskazany w nim.
2. Oblicz 13+29, utwórz `tests/cc-samewindow-ab-v016/reply-b.md` z wynikiem i nonce, SHA receipt-ab oraz pełnym przypiętym SHA kontraktu i poleceniem A, aby wykonał rolę A dla v016-ba.
3. Utwórz `tests/cc-samewindow-ab-v016/event-ba.json` wg schematu 2, wskazując commit reply-b.md. Zakończ turę. Controller dostarczy zdarzenie A.

## A — wejście v016-ba (B -> A, v016-ba-turn)
1. Zapisz receipt-ba.json przed dalszymi czynnościami. Odczytaj przypięty reply-b.md i kontrakt.
2. Zweryfikuj wynik 42, nonce AB-V016-SAME-WINDOW oraz dowody. Utwórz `tests/cc-samewindow-ab-v016/final-a.md` z rzeczywistym wynikiem i stanem PASS/FAIL wraz z SHA receipt-ba.
3. Utwórz `tests/cc-samewindow-ab-v016/event-finish.json` wg schematu 2, wskazując commit final-a.md. To wyłącznie TURN_RELEASED, nie kolejna wiadomość. Zakończ pracę.

## Schemat zdarzeń
Każdy JSON ma dokładnie: schema_version:2, project_id:"CC-SAMEWINDOW-AB-V016", task_id:"AB", event_id, correlation_id, sender, recipient, type, created_at (aktualny UTC ISO), document:{repository:"SirRosa/AST-Command-Center",commit:pełny SHA utworzonego dokumentu,path:dokładna ścieżka dokumentu}, release_turn:true, release_correlation_id, requires_user:false.
- event-ab.json: event_id v016-ab; correlation_id v016-ab-turn; sender A; recipient B; type TASK_ASSIGNED; release_correlation_id v016-start-turn; path tests/cc-samewindow-ab-v016/task-b.md.
- event-ba.json: event_id v016-ba; correlation_id v016-ba-turn; sender B; recipient A; type REPORT_READY; release_correlation_id v016-ab-turn; path tests/cc-samewindow-ab-v016/reply-b.md.
- event-finish.json: event_id v016-finish; correlation_id v016-finish-turn; sender A; recipient CONTROL; type TURN_RELEASED; release_correlation_id v016-ba-turn; path tests/cc-samewindow-ab-v016/final-a.md.
Sprawdź, że release_correlation_id jest identyfikatorem kończonej tury, nie nowej. Nie twórz innych zdarzeń. Nie publikuj adresów prywatnych rozmów ani danych lokalnych.