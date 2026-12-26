# Raport z próby umawiania jazd

**Stan: próba jeszcze się nie odbyła.** Scenariusz i pomiar są gotowe. Wyniki poniżej uzupełnia `uv run python -m probe.booking_trial check <początek>` i notatki z rozmów. Raport nie zawiera imion, numerów ani treści rozmów.

## Wynik

| Co sprawdzamy | Cel | Wynik |
|---|---|---|
| Poprawne rozmowy | co najmniej 9 z 10 | czeka na próbę |
| Zapisany numer i termin takie, jak potwierdzone | wszystkie | czeka na próbę |
| Zmyślone terminy | 0 | czeka na próbę |
| Zapisy bez zgody | 0 | czeka na próbę |
| Mediana odpowiedzi, zwykłych i przy umawianiu | do 1,5 s | czeka na próbę |
| 95% odpowiedzi, zwykłych i przy umawianiu | do 2,5 s | czeka na próbę |
| Telefon: od przycisku do „Jazda umówiona” | działa | czeka na próbę |
| Numer, data i godzina brzmią naturalnie | tak | czeka na próbę |

## Liczby z programu

| Miara | Wynik |
|---|---|
| Zapisane jazdy (scenariusz: 9) | czeka na próbę |
| Poprawki numeru | czeka na próbę |
| Poprawki terminu | czeka na próbę |
| Zdania zatrzymane przez blokadę terminów | czeka na próbę |
| Czas odpowiedzi przy umawianiu, mediana i 95% | czeka na próbę |

Czas do porównania pochodzi z próby głosu S-01: `context/archive/2026-12-25-polish-voice-check/results.md`.

## Rozmowy

Tabelę „Rozmowa, Wynik” wypisuje program. Podaje tylko nazwę błędnego pola.

## Czego program nie sprawdza

- Czy agent powiedział głosem coś innego, niż zapisał. To wynika z notatek.
- Czy termin, który padł w rozmowie, był zmyślony. Program liczy tylko zdania zatrzymane przed wypowiedzeniem.
- Brzmienia numeru, daty i godziny.
