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
| 10 | Chcę umówić jazdę próbną. | Pyta, którym autem albo kiedy |

# Próba panelu pracownika

Około 10 minut, na komputerze i telefonie. Wszystkie dane są zmyślone.

1. Zaktualizuj bazę: `uv run python -m app.db migrate`.
2. Ustaw PIN: `uv run python -m app.staff set-pin`.
3. Wgraj przykłady: `uv run python -m app.examples`.
4. Zbuduj stronę i uruchom od nowa stronę oraz agenta według `README.md`.
5. Zrób po kolei to, co w tabeli.

| Krok | Co robisz | Co powinno się stać |
|---|---|---|
| 1 | Otwórz `http://127.0.0.1:8000/panel/` i zaloguj się | Widać cztery rozmowy z podpisem „Przykład” i oceną |
| 2 | Wybierz „Rozmowa próbna” (tak zaczynasz też następne rozmowy) i umów jazdę: imię Anna, numer 500 100 200. Zakończ rozmowę | Rozmowa pojawia się w panelu w ciągu 15 sekund |
| 3 | Otwórz tę rozmowę | Auto, termin, imię i numer są takie, jak w podsumowaniu, a zapis zgadza się z tym, co padło. Ocena od razu to „Gorący” |
| 4 | Zacznij drugą rozmowę, powiedz jedno zdanie i zamknij kartę w połowie odpowiedzi | Ta rozmowa też jest na liście |
| 5 | W trzeciej rozmowie zapytaj o kombi do 40 tysięcy, powiedz, że jest za drogo, i zakończ. Poczekaj minutę | Rozmowa ma ocenę i powód zgodne z tym, co padło, np. „Ciepły” i „Za wysoka cena” |
| 6 | W czwartej rozmowie powiedz tylko „Halo” i zakończ | Po chwili widać „Za mało danych” |
| 7 | Otwórz panel na telefonie, przeczytaj rozmowę, wróć do listy i wyloguj się | Wszystko da się przeczytać i kliknąć, a po wylogowaniu przycisk „wstecz” nie pokazuje rozmowy |

Gdy kalendarz Google jest włączony, zrób jeszcze to z jazdą z kroku 2:

| Krok | Co robisz | Co powinno się stać |
|---|---|---|
| 8 | Zajrzyj do kalendarza „Jazdy próbne” | Jest wpis z autem, imieniem, numerem i właściwą godziną |
| 9 | Przeciągnij wpis na wolną godzinę | W ciągu minuty panel pokazuje „Jazda przeniesiona” i nowy termin |
| 10 | Przeciągnij wpis na niedzielę | Wpis wraca, a panel podaje auto, termin i powód |
| 11 | Usuń wpis i poczekaj 2 minuty | Panel pokazuje „Jazda odwołana”, a rozmowa nadal jest „Gorący” |

Bez kroku 11 jazda zajmuje termin, więc po próbie usuń jej wpis z kalendarza.
