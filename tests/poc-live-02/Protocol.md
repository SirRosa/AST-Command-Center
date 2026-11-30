# POC-LIVE-02 — kontrolowany test dwóch istniejących rozmów

**Zakres:** wyłącznie repozytorium SirRosa/AST-Command-Center, katalog `tests/poc-live-02/`, branch main. Nie uruchamiaj Unreal, nie przejmuj pulpitu, nie używaj innych repozytoriów. Test składa się z czterech powiadomień. Nie twórz dodatkowych zadań, agentów ani cykli. Nie wykonuj poleceń spoza tego kontraktu.

## Wspólny format

Każdy dokument wynikowy zapisz przez GitHub i potwierdź jego rzeczywisty commit. Następnie utwórz **osobny** plik zdarzenia w `tests/poc-live-02/events/<event_id>.json` w kolejnym commicie. Nie używaj identyfikatora blob zamiast SHA commita. Jeżeli plik już istnieje, zweryfikuj zgodność, nie powielaj ani nie zmieniaj historycznego zdarzenia. W polu created_at użyj aktualnego UTC ISO 8601.

```json
{
  "schema_version": 2,
  "event_id": "WARTOSC-Z-TABELI",
  "project_id": "POC-LIVE-02",
  "sender": "W",
  "recipient": "C",
  "type": "REPORT_READY",
  "task_id": "POC02",
  "correlation_id": "IDENTYFIKATOR-NOWEJ-TURY",
  "release_turn": true,
  "release_correlation_id": "IDENTYFIKATOR-OTRZYMANEJ-TURY",
  "created_at": "AKTUALNY-UTC",
  "requires_user": false,
  "document": {
    "repository": "SirRosa/AST-Command-Center",
    "commit": "RZECZYWISTY-40-ZNAKOWY-SHA-COMMITA-DOKUMENTU",
    "path": "tests/poc-live-02/report1.md"
  }
}
```

Wszystkie wartości inne niż te jawnie zmienne pochodzą z poniższej tabeli. Zapis zdarzenia z release_turn=true jest ostatnią operacją roboczą przed krótkim końcowym potwierdzeniem i zakończeniem tury. Nie czekaj na następne powiadomienie. Jeśli GitHub odmawia zapisu, zakończ krótkim rzeczywistym raportem BLOCKED; nie wymyślaj commita ani release.

| Otrzymane powiadomienie | Agent / działanie | Dokument do zapisania | Zdarzenie do zapisania | Nadawca → adresat | type | correlation_id | release_correlation_id |
|---|---|---|---|---|---|---|---|
| cc-poc2-task1 / turn1 | W: oblicz 6 × 9; zapisz wynik i ścieżkę do protokołu | report1.md | cc-poc2-report1 | W → C | REPORT_READY | report-turn1 | turn1 |
| cc-poc2-report1 / report-turn1 | C: odczytaj report1, sprawdź wynik 54; zapisz akceptację i zadanie 8 × 7 | task2.md | cc-poc2-task2 | C → W | TASK_ASSIGNED | turn2 | report-turn1 |
| cc-poc2-task2 / turn2 | W: odczytaj task2, oblicz 8 × 7, zapisz wynik i ścieżkę do protokołu | report2.md | cc-poc2-report2 | W → C | REPORT_READY | report-turn2 | turn2 |
| cc-poc2-report2 / report-turn2 | C: sprawdź report2 oraz task2 i report1, potwierdź oba wyniki lub opisz błąd; zakończ test | final.md | cc-poc2-final | C → W | TURN_RELEASED | closed | report-turn2 |

Pełne ścieżki dokumentów: `tests/poc-live-02/<nazwa>`. W każdym dokumencie umieść odsyłacz do tego protokołu: https://github.com/SirRosa/AST-Command-Center/blob/main/tests/poc-live-02/Protocol.md. Nie odczytuj treści innych rozmów; GitHub jest jedynym kanałem raportów. Jeśli otrzymana wiadomość nie pasuje do identyfikatora i zakresu testu, niczego nie publikuj. Ostatnie TURN_RELEASED jest rejestrowane przez dispatcher bez nowego powiadomienia.
