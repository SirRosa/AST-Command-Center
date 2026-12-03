# CC: kolejka czeka na gotowość zgłoszoną w GitHubie

Decyzja kierunkowa Pawła, 2026-12-03. Kontrakt do zaprojektowania i odbioru offline. Nie uruchamia wysyłki, nie zmienia produkcyjnej kolejki ani nie otwiera ponownie DEC-003 dla obecnej instalacji.

1. Przydział pozostaje w istniejącej kolejce, przypisany do konkretnego odbiorcy. Bez jego świeżej deklaracji gotowości CC nic nie wysyła. Stan GitHuba jest źródłem deklaracji odbiorcy, nie odczytem stanu platformy.
2. Odbiorca zapisuje `ODEBRANE` przed pracą, a po ukończeniu zapisuje `GOTOWE` dla tego samego ID. Gdy w tym raporcie zgłasza także gotowość do następnego przydziału, pasujący `GOTOWE` wyzwala rozpatrzenie pierwszego oczekującego zadania do tego odbiorcy. Początkowa gotowość bez poprzedniego zadania wymaga jawnego zgłoszenia. Samo `ODEBRANE`, `BLOKER`, stary lub obcy raport, ani `GOTOWE` bez gotowości do następnego zadania nie zwalniają kolejki.
3. Porównaj odbiorcę, ID rozliczanego zadania i aktualne przypisanie rozmowy. Jedna deklaracja może zwolnić najwyżej jeden nowy przydział. Ponowne zobaczenie tego samego raportu nie wyzwala kolejnej wysyłki; po niepewnym skutku nie ponawiaj automatycznie.
4. Raport może pojawić się, gdy rozmowa jeszcze kończy odpowiedź. Przed wysyłką nadal obowiązują: potwierdzona aktualna rozmowa, możliwość przyjęcia wiadomości, aktywny slot i dopuszczona ścieżka dostarczenia. Przy braku potwierdzenia zadanie zostaje w kolejce. Sam raport nie jest niezależnym dowodem końca tury i nie zastępuje wymogów DEC-003.
5. Odbiór offline na fikcyjnych danych: dopasowane świeże `GOTOWE` z gotowością zwalnia najwyżej jedno zadanie przy spełnionych warunkach; brak gotowości, zgłoszenie blokady, inny odbiorca, zduplikowany lub spóźniony raport oraz niepewny stan pozostawiają zadanie w kolejce. Nie powtarzać zaliczonej próby samego `ODEBRANE` ani uruchamiać prób na rzeczywistych czatach w ramach tej notatki.

Wcześniejszy ręcznie dostarczony [pilotaż E1](https://github.com/SirRosa/AST-Command-Center/commit/0aca70a595912c6b670b0491172e29c2a2a1e71f) sprawdził kolejność zapisów; nie wykazał automatycznego transportu. To uzupełnienie projektu, nie dowód wdrożenia ani zgoda na jego uruchomienie.
