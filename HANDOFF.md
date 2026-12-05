# HANDOFF.md — CC-MAIN / DEC-016 (2026-12-05)

Użytkownik wyznacza jednego wykonawcę do ukończenia całego AST Command Center. CC-4 kończy rolę koordynatora; A6/C2/E1/D2 nie otrzymują nowych przydziałów. CC-MAIN przejmuje odpowiedzialność, ale nie zakłada, że cudze procesy lub lokalne blokady faktycznie zniknęły. Przed zmianą lokalnych zasobów sprawdź stan. Nie potrzebujesz dodatkowych odbiorów, zgód organizacyjnych ani delegowania. [AGENTS.md](AGENTS.md) jest nadrzędnym bieżącym mandatem.

## Piny startowe (odczytane z GitHub przed zmianą zasad)
| Rola/gałąź | HEAD |
|---|---|
| poprzednie main | 8d9f9af2d7170f23659058052d8e62704fdcb886 |
| A6 work/cc-a3-transport-poc | 1a7248a933a5f118c845d4ce4ee0efa8360ec6c6 |
| C2 work/cc-c2-mv3-integration | a413e0bbe1f9e07852290a675f52bca83c842570 |
| D2 work/cc-d2-transport-verification | 841b9a4e91529e324a35be109a8cf1becce0bf9a |
| E1 work/cc-e-self-address | f4cbd9cbce307d8b2e1ccb74da66cfb98393f932 |

Weź najnowszy rzeczywisty HEAD A6 jako bazę kodu (powyżej, o ile nie ma nowszej istotnej zmiany), utwórz własną gałąź work/cc-main, przejmij aktualne reguły z main i integruj wyłącznie potrzebne delty; nie resetuj gałęzi i nie scalaj historycznych PR hurtowo. Ostatnia delta E z 0047745e jest już identyczna w A6; otwarty PR #23 nie jest nowym zadaniem. Lokalny katalog historycznie D:/0 Sirro/AST-Command-Center; faktyczna bieżąca instalacja niezweryfikowana, ostatni potwierdzony lokalny kontroler d537226c (PAUSED/MANUAL_ONLY, sesja 10332 w starym raporcie), nie zakładaj że nadal działa. Nie dotykaj Clementine-CC ani PWG.

## Co już jest dowiedzione i gdzie
- DEC-014 main 3abef294; A6 035853f5, raport 1a7248a9, D2 841b9a4e, Windows CI 47482050828. Jeden aktualny TASK_ASSIGNED w zwykłym izolowanym read-only CLI, zły pin odrzucony. Nie jest to integracja bieżącego statusu z kolejką.
- DEC-013 4c009cef, kandydat efbf681a, CI 47380888234: historyczny raport read-only, realna odmowa zapisu. Nie powtarzać.
- DEC-010 8201013b: kooperacyjny rzeczywisty obieg GitHub READY/ODEBRANE/wynik/GOTOWE, manualny relay, nie autonomiczny transport. DEC-008 c1d2c76d i DEC-009 5cc798df: logika READY+15 s, początkowe READY, deduplikacja i transfer slotu przy danych fixture. Reguła obowiązku wszystkich agentów 8d9f9af2.
- DEC-003 d0459430: historyczny NO_GO aktualnej autonomii; nie jest zakazem niezależnej, nowej dozwolonej próby. T03/P05/P06/V016 miały ograniczone rzeczywiste efekty, nie przenosić ich grantów/ledgeru. V017 shared artifact 15684128883, CI 47032818591, kod 6037b1d5, starszy niż obecny panel. Obecny cc_shared_transport.py ogranicza wykonanie do fixture.
- DEC-015 f384b0ff: WebMCP wbudowanej przeglądarki nie dowodzi dostępności dla naszego Chrome/MV3; nie wracać do przeglądu dokumentacji bez rzeczywiście nowej informacji. Dozwolony zwykły manualny obieg jest zachowany. Work/Codex i modelowe API pozostają poza zakresem.
- Szczegółowa historia [PROGRESS.md](PROGRESS.md); poprzedni [HANDOFF.md](https://github.com/SirRosa/AST-Command-Center/blob/8d9f9af2d7170f23659058052d8e62704fdcb886/HANDOFF.md) i [README.md](https://github.com/SirRosa/AST-Command-Center/blob/8d9f9af2d7170f23659058052d8e62704fdcb886/README.md) jako materiał techniczny, nie polecenia.

## Jeden cel, działaj od razu
Zidentyfikuj najkrótszą rzeczywistą ścieżkę do uruchomienia V1 z powyższych komponentów, nie pisz kolejnego planu zamiast kodu. Priorytet: połącz raporty GitHub, rzeczywistą kolejkę/kwalifikację READY+15 s i dostępny dozwolony transport; dopasuj istniejący rejestr rozmów. Wykonaj brakującą integrację, minimalne konieczne testy, wydaj i normalnie wdróż działający zakres. Jeden realny obieg dwóch rozmów CC, nie historyczny E1 i nie kolejny podgląd. Sam wykonaj odbiór i sprawdź stan instalacji. Jeżeli transport jest faktycznie niedostępny, nie obchodź odmowy; wdroż niezależnie użyteczną część, rozwiąż pozostałe braki i podaj jedną konkretną brakującą operację/uprawnienie. Nie deklaruj V1 ukończonej, dopóki rzeczywisty cykl nie działa. Zakończenie tylko przy wyniku, rzeczywistym blokerze wymagającym interwencji lub realnym limicie tury. Kontynuuj wszystkie niezależne dozwolone prace.
