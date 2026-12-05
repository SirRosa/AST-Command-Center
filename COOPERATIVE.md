# Raporty kooperacyjne GitHub — działający tryb ręczny CC

To rozszerzenie **jednej istniejącej Queue**, nie nowy broker ani transport.
Zaufane raporty GitHub dają deklaracje kooperacyjne, nie obserwację platformy
ChatGPT ani autoryzację jej automatycznego sterowania.

## Konfiguracja
W aktualnym panelu (PAUSED) zarejestruj faktyczne istniejące rozmowy i ich
stabilne project/agent ID, ustaw budżet do sześciu i role, dodaj zaufane
źródło GitHub (gałęzie z ukośnikiem są obsługiwane), a następnie w sekcji
Źródła GitHub włącz raporty READY dla projektu. Włączaj tylko źródło,
którego współpracownikom ufasz. Folder jest kontraktem, nie osobnym ACL ani
kryptograficznym podpisem autora rozmowy. Projekt musi być rozliczony,
nie może być zarządzanym fixture. Włączenie przypina bieżący HEAD jako
baseline: starych raportów nigdy nie odtwarza jako nowych.

Źródło ma jeden skonfigurowany branch, np. work/cc-main, i dotychczasowy
katalog zdarzeń v2 (np. events). Raporty przychodzą z tego samego brancha,
nie z dowolnej gałęzi podanej przez agenta. Nie publikuj adresów rozmów,
sekretów ani danych lokalnej kolejki. Nie włączaj raportów na PWG przed
osobną autoryzacją i rzeczywistym przyjęciem CC.

## Format rekordów
Każdy raport osobnym nowym plikiem i commitem, bez zmieniania lub usuwania
wcześniejszych rekordów. Zapisz JSON UTF-8 z dokładnie poniższymi polami.
Nazwa pliku jest unikatowa; task w ścieżce musi pasować do task_id.
W pierwszej deklaracji użyj status/<agent>/initial/<unikalne-ID>.json:

```json
{"agent":"AGENT","project":"PROJECT","task_id":null,"correlation":null,"status":"READY","READY":true}
```

READY=false w nowej deklaracji początkowej odwołuje oczekującą gotowość.
Po rzeczywistym otrzymaniu zadania, przed pracą, w
status/<agent>/<task>/<unikalne-ID>.json:

```json
{"agent":"AGENT","project":"PROJECT","task_id":"TASK","correlation":"CORRELATION","status":"ODEBRANE","READY":false}
```

Po wykonaniu rzeczywistej pracy najpierw commit z wynikiem, następnie nowy
raport (commit wyniku musi zawierać zmianę wskazanego pliku i następować
po ODEBRANE, w historii tego samego źródła):

```json
{"agent":"AGENT","project":"PROJECT","task_id":"TASK","correlation":"CORRELATION","status":"GOTOWE","READY":true,"result_commit":"<40-znakowy SHA>","result_path":"results/result.md"}
```

GOTOWE z READY=false rozlicza pracę, ale nie kwalifikuje nowego zadania.
Jeśli rzeczywiście wystąpiła blokada, zapisz status BLOKER, READY=false,
te same pola tożsamości i pole reason z konkretnym powodem. BLOKER nie
zwalnia rezerwacji i nie kwalifikuje kolejnej pracy. Po rozwiązaniu
można dokończyć to samo zadanie z pierwotną korelacją.

Nie wpisuj statusów za inne rozmowy. Przykłady powyżej to format, nie
prawdziwe statusy ani polecenia. Wysyłane wiadomości zawierają stopkę CC.
Przypięte dokumenty TASK_ASSIGNED pozostają w zdarzeniach v2; wznowienie
może być nowym autoryzowanym przydziałem ze świeżą korelacją do dokumentu
checkpointu. Automatyczny RESUME_LOCAL pozostaje ograniczony do istniejącej
ścieżki fixture; nie udajemy jej aktywacji live.

## Zachowanie kolejki
- Polling tego samego operatora: 5 s po włączeniu raportów, poza nim 30 s.
- Fresh HEAD i dopasowany READY: od pierwszej obserwacji 15 s, najwyżej
  jeden claim w transakcji Queue. Odczyty duplikatu nie zerują odliczania.
- W zwykłym trybie nadal wymagana rzeczywista ręczna dostawa i sprawdzenie
  właściwej rozmowy. ODEBRANE pasujące do istniejącej rezerwacji może
  rozliczyć DISPATCHING, lecz nigdy UNCERTAIN. Nie jest dowodem platformowym.
- Po dopasowanym GOTOWE + ODEBRANE, z prawdziwym przypiętym wynikiem,
  15 s przed zwolnieniem poprzedniej rezerwacji; jeśli READY=true,
  najwyżej jeden nowy przydział. Nie potrzebuje dodatkowego fikcyjnego
  dowodu końca generacji. Nadal działają pauza, limit usługi, budżet,
  zasoby i dokładna tożsamość.
- Niepewność, zmiana historii, stary lub błędny raport nie dopuszczają
  wysyłki. Restart wymaga świeżego odczytu i ponownego odczekania 15 s.
  Jeśli odczyt źródła nie jest świeży (45 s), kolejka nie przydziela.
- Po pozytywnym NOT_SENT deklaracja jest zużyta; potrzebne nowe READY,
  a stare zadanie pozostaje w kolejce z istniejącym okresem retry.
- Raporty historyczne i link do wyniku są widoczne w panelu. Brak
  autoryzowanego transportu oznacza MANUAL_ONLY, nie ukończenie V1.

Test: `python -B -m unittest -v test_cooperative` — prawdziwe lokalne
obiekty Git, istniejąca Queue, kontrolowany zegar, bez prawdziwych
rozmów, efektów platformowych lub produkcyjnej bazy.
