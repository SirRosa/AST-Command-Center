# Kontrakt zdarzeń v2

Obowiązuje nowe zadania; wersja 1 pozostaje obsługiwana dla istniejących zdarzeń.

- Każde powiadomienie ma własny, unikalny w projekcie identyfikator tury odbiorcy: `correlation_id`.
- `release_turn=true` wymaga pola `release_correlation_id` równego identyfikatorowi tury aktualnie kończonej przez nadawcę, nie identyfikatorowi tury odbiorcy. Przy `release_turn=false` pole to musi być null.
- Dyrygent może jednym zdarzeniem przekazać kolejne zadanie i zwolnić poprzednią turę. Przykład: otrzymał report-turn1, wysyła turn2, release_correlation_id=report-turn1.
- `TURN_RELEASED` w v2 ma release_turn=true i requires_user=false. Nie jest wiadomością: dispatcher rejestruje je jako RECORDED, nie tworzy kolejnej tury.
- Po ostatnim commicie zdarzenia zwalniającego turę agent kończy odpowiedź. Nie wykonuje aktywnego nasłuchiwania. Raport GitHub nie zwalnia fizycznego slotu pulpitu.
- Pliki zdarzeń są niezmienne i mają unikalne event_id. Document.commit wskazuje pełny SHA wcześniejszego commita dokumentu w zaufanej gałęzi. Nie publikuj adresów czatów, kluczy ani lokalnej konfiguracji.
- `max_deliveries` (opcjonalna lokalna konfiguracja) ogranicza łączną liczbę dostaw DELIVERED/DISPATCHING/UNCERTAIN. `allowed_event_ids` w źródle Git zawęża dozwolone zdarzenia. Test używa osobnego katalogu, projektu i bazy, czterech dostaw i pięciu jawnych ID. Nie mieszać z produkcją.
