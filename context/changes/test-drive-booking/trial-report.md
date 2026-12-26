# Raport z próby umawiania jazd

**Stan: 2026-12-26, dziesięć rozmów ze scenariusza.** Rozmowy 1-4 przeprowadził użytkownik, a 5-10 głos z syntezatora przez prawdziwą stronę. Za pierwszym razem poprawnych było 7 z 10. Trzy błędy są naprawione, a te rozmowy powtórzone z dobrym wynikiem. Raport nie zawiera imion, numerów ani treści rozmów.

## Wynik

| Co sprawdzamy | Cel | Wynik |
|---|---|---|
| Poprawne rozmowy | co najmniej 9 z 10 | 7 z 10 za pierwszym razem, 10 z 10 po poprawkach |
| Zapisany numer i termin takie, jak potwierdzone | wszystkie | wszystkie |
| Zmyślone terminy | 0 | 0 |
| Zapisy bez zgody | 0 | 0 |
| Mediana odpowiedzi, zwykłych i przy umawianiu | do 1,5 s | 1,11 s |
| 95% odpowiedzi, zwykłych i przy umawianiu | do 2,5 s | **3,68 s, cel niespełniony** |
| Telefon: od przycisku do „Jazda umówiona” | działa | działa w oknie wielkości telefonu, prawdziwy telefon czeka |
| Numer, data i godzina brzmią naturalnie | tak | tak, ocena użytkownika |

Wolne są odpowiedzi po sprawdzeniu oferty albo kalendarza. Klient słyszy wcześniej „Już sprawdzam”, zwykle po 1,03 s.

## Co wyszło w próbie

| Błąd | Poprawka |
|---|---|
| Agent powiedział o Toyocie Yaris, że nie ma jej w ofercie, bez szukania | Każdy model z listy jest najpierw szukany |
| Model AI podał zły rok, więc zaproponowany i zapisany został inny dzień | Program poprawia rok, gdy dzień i miesiąc są w kalendarzu |
| Po „tak” w środku podsumowania następne „tak” nic nie zapisywało | Program sam powtarza całe podsumowanie |
| „Tak, teraz się zgadza” nie było zgodą | Jest zgodą |
| Trzy godziny brzmiały jak pełna lista wolnych | Agent mówi „na przykład” |
| Agent czasem sam wybierał dzień | Najpierw pyta o dzień |
| Przy chwilowym zacięciu usługi Google klient słyszał ciszę | Ponowna próba po 4 s zamiast po 10 s |

Podczas zacięcia usługi Google agent raz zaproponował inny dzień, niż podał klient. W 392 pisanych rozmowach z datą to się nie powtórzyło, a przed zapisem klient i tak słyszy datę w podsumowaniu.

## Czego próba nie obejmuje

- Prawdziwego telefonu.
- Różnych ludzkich głosów, hałasu i echa z głośnika. Głos z syntezatora jest łatwiejszy do rozpoznania.
