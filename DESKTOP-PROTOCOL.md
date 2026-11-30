# Protokół przekazywania pulpitu — lokalne narzędzie

Status: implementacja i testy jednostkowe PASS; rzeczywisty odsłuch oraz integracja z każdym agentem pozostają do sprawdzenia.

Właściciel pulpitu jest niezależny od właściciela slotu UE. Narzędzie nie steruje fizycznym wejściem, nie aktywuje okien, nie nadaje uprawnień systemowych i nie wysyła wiadomości do czatów. Agenci korzystający z fizycznego wejścia muszą respektować ten sam lokalny rejestr.

Z katalogu repozytorium (Python 3.11):

~~~powershell
python desktop_control.py status
python desktop_control.py request PWGv3 GP-020-A
# Zachowaj session z wyniku; RESERVED oznacza wykonany komunikat,
# nie zgodę na pominięcie sprawdzenia użytkownika i fokusu.
python desktop_control.py progress SESSION test-1 "test kolizji" "test wspinaczki" --stage 1 --total 3
# Dopiero po faktycznym zatrzymaniu wszystkich własnych wejść:
python desktop_control.py release SESSION --input-stopped
~~~

Podstaw `SESSION` otrzymanym lokalnie identyfikatorem. Nie publikuj go w repozytorium. `--periodic` ogranicza meldunki okresowe do co najmniej 300 sekund od ostatniego udanego komunikatu; ważne zakończenie etapu może być zgłoszone wcześniej. Identyfikator meldunku jest deduplikowany w obrębie sesji.

- Przed użyciem wejścia: przydział slotu, skuteczny DESKTOP_REQUEST, chwila na zwolnienie wejścia, sprawdzenie rzeczywistego fokusu i braku kolizji z użytkownikiem. Wynik programu nie jest dowodem słyszalności.
- Po zakończeniu fizycznego wejścia: DESKTOP_RELEASE. Raport GitHub ani restart nie zwalniają pulpitu.
- Niepowodzenie głosu lub przerwanie procesu pozostawia rezerwację w niepewnym stanie. Nie przejmuj wejścia i nie ogłaszaj pełnego zwolnienia. Po rzeczywistym sprawdzeniu, że poprzedni proces głosowy oraz wszystkie wejścia zostały zatrzymane, operator może uruchomić `python desktop_control.py recover SESSION --input-stopped`. Nie jest to automatyczny reset blokady.
- Domyślna ścieżka lokalnego Clementine: `D:/Clementine-Voice/project/notify.py`. Potwierdzono obecność skryptu i obsługę `controls`, `release`, `--agent-id`, `--message` przez CLI. Identyfikatory mogą używać fallbacku TTS zgodnie z polityką aktywnego banku. Dynamiczne komunikaty wykorzystują systemowy TTS bez generowania nowych głosów ani zmiany głośności systemowej.
- Testy: `python -B -m unittest -v test_desktop_control test_command_center test_resources test_recovery` — 35/35 PASS, w tym 11 testów protokołu, z podstawionym odtwarzaczem. Nie odtwarzano dźwięku testowego w trakcie pracy użytkownika. Lokalny `status` zwrócił null (pulpit niezarezerwowany).

Nie uruchamiać trybu automatycznego transportu do ChatGPT na podstawie tych testów. Nie instalowano dodatkowych zależności i nie przejmowano fokusu.
