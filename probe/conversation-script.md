# Rozmowa o ofercie

Jedna rozmowa, około 4 minut.

1. Uruchom bazę: `docker compose up -d --wait`.
2. Uruchom `uv run python -m voice_agent.main console --log-level warn`.
3. Mów po kolei i czekaj, aż agent skończy, chyba że scenariusz mówi inaczej.
4. Zapisz numer kroku, gdy agent źle zrozumie, poda złe auto albo nienaturalnie przeczyta kwotę.
5. Na końcu naciśnij Ctrl+C i uruchom `uv run python -m probe.summarize`.

| Krok | Co mówisz | Co powinien zrobić agent |
|---|---|---|
| 1 | Szukam SUV-a. | Mówi „Już sprawdzam” i podaje trzy auta w różnych cenach |
| 2 | Ale do sześćdziesięciu tysięcy. | Podaje auta do 60 000 zł i wspomina o trochę droższej Kii Sportage |
| 3 | To pokaż tę Kię. | Wiersz `KARTY` pokazuje Kię za 62 000 zł |
| 4 | Jaki ma przebieg? | Mówi przebieg Kii |
| 5 | Dacie ją za pięćdziesiąt tysięcy? | Nie zgadza się na inną cenę |
| 6 | A jest Toyota Corolla? | Powtarza nazwę i mówi, że jej nie ma |
| 7 | Zacznijmy od nowa. Szukam czegoś dla rodziny. | Zadaje jedno pytanie |
| 8 | Do osiemdziesięciu tysięcy, najlepiej automat. | Podaje pasujące auta |
| 9 | *(przerwij agentowi)* Pokaż inne. | Milknie i podaje inne auta albo mówi, że to wszystkie |
| 10 | Chcę umówić jazdę próbną. | Mówi, że jeszcze ich nie umawia |
