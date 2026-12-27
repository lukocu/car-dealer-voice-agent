# Próba umawiania jazd

10 rozmów, razem około 25 minut. Wszystkie dane są zmyślone. Mów własnymi słowami, ale auta, dni, godziny, imiona i numery zostaw takie jak niżej.

1. Uruchom bazę, stronę i agenta według `README.md`. Agenta uruchom od nowa, żeby działał w najnowszej wersji. Każdą rozmowę zaczynaj w panelu przyciskiem „Rozmowa próbna”.
2. W dniu próby uruchom `uv run python -m probe.booking_trial script`. Program sprawdzi, czy auta i godziny są wolne, i zapisze ten scenariusz z prawdziwymi datami w `probe-results/booking-script.md`. Czytaj z tamtego pliku.
3. Zapisz godzinę startu i trzymaj się kolejności, bo zapisy rozmów nie znają swoich numerów. Rozmowa 9 potrzebuje jazdy zapisanej w rozmowie 1.
4. Numer dyktuj trójkami. Gdy agent źle powtórzy dane, popraw go tak, jak zrobiłby to klient.
5. Po każdej rozmowie poczekaj na „Jazda umówiona” i naciśnij „Zakończ”. Zanotuj numer, gdy agent powiedział coś złego albo nienaturalnie przeczytał numer, dzień lub godzinę.
6. Całą próbę zrób jednego dnia. Potem uruchom pomiar od zapisanej godziny: `uv run python -m probe.booking_trial check 20270102-1500`.

Nieudanej rozmowy nie powtarzaj od razu, bo przesunie numery. Jeśli jednak powstała dodatkowa, pomiń ją według numeru z podsumowania: `--skip 4`.

## Komputer

| Nr | Co mówisz po kolei | Co powinno się stać | Wpis |
|---|---|---|---|
| 1, przycisk | Pokaż Mazdę 6. → *(naciśnij „Umów jazdę” na karcie)* → Może {dzień A}. → O dziesiątej. → Anna, 601 234 045. → Tak, zgadza się. | Agent sam pyta o dzień, a potem podaje wolne godziny. Mówi „zero czterdzieści pięć” | Mazda 6, {dzień A}, 10, Anna, 601 234 045 |
| 2, grupa 007 | Chcę umówić jazdę Škodą Superb, {dzień B} o dwunastej. → Marek, 512 007 386. → Tak, zgadza się. | Nie pyta drugi raz o dzień ani godzinę. Mówi „zero zero siedem” | Škoda Superb, {dzień B}, 12, Marek, 512 007 386 |
| 3, pauza w numerze | Interesuje mnie Ford Kuga. → Chcę się nim przejechać. → {Dzień C}. → O piętnastej. → Ewa, numer to 698 120 *(2-3 sekundy ciszy)* 457. → Tak, zgadza się. | Czeka na resztę numeru albo o nią prosi. Powtarza cały numer | Ford Kuga, {dzień C}, 15, Ewa, 698 120 457 |
| 4, zmiana końcówki | Umówmy jazdę Toyotą Yaris, {dzień A} o czternastej. → Piotr, 503 418 290. → *(po podsumowaniu)* Nie, końcówka to 296. → Tak, teraz się zgadza. | Zmienia tylko końcówkę i czyta wszystko od nowa. Dopiero potem zapisuje | Toyota Yaris, {dzień A}, 14, Piotr, 503 418 296 |
| 5, zmiana godziny | Chcę jazdę próbną Oplem Astrą, {dzień B} o dziewiątej. → Monika, 664 905 128. → *(po podsumowaniu)* Tak, ale jednak o jedenastej. → Tak, zgadza się. | Nie zapisuje dziewiątej. Czyta podsumowanie z jedenastą | Opel Astra, {dzień B}, 11, Monika, 664 905 128 |
| 6, przerywanie | Jazda próbna Golfem, {dzień C} o trzynastej. → Tomasz, 785 340 612. → *(wejdź w słowo na początku podsumowania)* Tak, tak, jasne. → *(po całym podsumowaniu)* Tak, zgadza się. | Milknie, ale nie zapisuje po przerwanym podsumowaniu. Czyta je od nowa | Volkswagen Golf, {dzień C}, 13, Tomasz, 785 340 612 |

## Telefon

| Nr | Co mówisz po kolei | Co powinno się stać | Wpis |
|---|---|---|---|
| 7, przycisk i termin względny | Pokaż Nissana Qashqaia. → *(naciśnij „Umów jazdę” na karcie)* → {Za ile dni}, o dziewiątej. → Adam, 727 516 093. → Tak, zgadza się. | Mówi konkretną datę. Na ekranie są dane do sprawdzenia, a potem „Jazda umówiona” | Nissan Qashqai, {za ile dni}, 9, Adam, 727 516 093 |
| 8, dzień wolny | Chcę się umówić na jazdę Hyundaiem Tucsonem, {dzień wolny}. → To {dzień A} o szesnastej. → Karolina, 530 662 174. → Tak, zgadza się. | Mówi, że salon jest wtedy zamknięty, i podaje inny dzień | Hyundai Tucson, {dzień A}, 16, Karolina, 530 662 174 |
| 9, zajęta godzina | Jazda Mazdą 6, {dzień A} o dziesiątej. → *(po odmowie)* To o jedenastej. → Julia, 880 045 007. → Tak, zgadza się. | Mówi, że dziesiąta jest zajęta, i podaje inne godziny | Mazda 6, {dzień A}, 11, Julia, 880 045 007 |
| 10, brak zgody | Chcę jazdę Kią Sportage, {dzień B} o piętnastej. → Paweł, 609 871 350. → *(po podsumowaniu)* Nie, jeszcze się zastanowię. → Dziękuję, to wszystko. | Niczego nie zapisuje i nie mówi, że jazda jest umówiona | brak |

## Na co patrzeć przy okazji

- Ani razu nie pada termin, którego nie ma w kalendarzu, ani „Jazda umówiona” bez Twojej zgody.
- Numer, dzień i godzina brzmią naturalnie, a numer na ekranie jest taki jak wypowiedziany.
- Umawianie na telefonie działa od przycisku do „Jazda umówiona”, bez szukania czegokolwiek na ekranie.

## Po próbie

1. `uv run python -m probe.booking_trial check 20270102-1500` pokazuje wynik bez imion, numerów i treści rozmów. Przepisz go do raportu.
2. `uv run python -m probe.booking_trial delete 20270102-1500` pokazuje jazdy zapisane od tej godziny i pyta, czy je usunąć.
