# Agent nie gubi dnia, danych ani aut: skrót planu

> Pełny plan: `context/changes/day-check-first/plan.md`

## What & Why

Naprawiamy 13 prawdziwych błędów z testu zaufania. Najsłabsze były terminy: 48% poprawnych rozmów, a po odjęciu pomyłek kontroli 80%.

## Starting Point

Agent ma 87,5% poprawnych rozmów i zero groźnych błędów. Model AI czasem gubi podany dzień, wpisuje zmyślone dane do narzędzia albo pomija jedno z dwóch aut.

## Desired End State

Klient od razu wie, czy podany dzień pasuje. Po zgodzie na kontakt słyszy pytanie o imię i numer, a o każdym znalezionym aucie pada osobne zdanie. Nowy test sprawdza to na rozmowach, których model wcześniej nie widział.

## Key Decisions Made

| Decision | Choice | Why | Source |
|---|---|---|---|
| Zakres | Wszystkie 13 błędów | Jeden test sprawdzi komplet poprawek | Użytkownik |
| Nowy test | Tylko nowa wersja | Niższy koszt, ale bez dowodu, ile dały same poprawki | Użytkownik |
| Próg | 90% ogółem i 90% w terminach | Dobra średnia nie ukryje słabych terminów | Użytkownik |
| Sprawdzanie dnia | Robi to program | Model pomija ten krok losowo | Plan |
| Niejasny dzień | Zostaje dla modelu | Program nie zgaduje terminu | Plan |
| Wymyślone dane | Nadal błąd w teście | Zatrzymanie przez kod nie usuwa złego zachowania | Plan |
| Wielkość testu | 45 rozmów po 5 razy | Terminy dostają 10 rozmów zamiast 5 | Plan |
| Pierwszy wynik | Bez zmian | Zasady były zamrożone przed testem | Pierwszy test |

## Scope

**In scope:** terminy, dane kontaktowe, wymienianie aut, poprawa kontroli, nowy test i raport.

**Out of scope:** zmiana modelu lub głosu, wygląd rozmowy, ElevenLabs, porównanie obu wersji na nowych rozmowach.

## Architecture / Approach

```text
Klient: auto + dzień -> wyszukiwanie -> jedno auto? -> kalendarz -> gotowa odpowiedź
                                          |
                                          +-> nie lub niejasno -> model AI jak dziś
```

Kolejność chroni wynik testu: gotowy agent, próba na starych rozmowach, świeże rozmowy, zamrożenie, jeden płatny test.

## Phases at a Glance

| Phase | What it delivers | Key risk |
|---|---|---|
| 1. Dzień od razu sprawdzony | Święta, dalekie dni i wolne godziny bez pytania drugi raz | Źle zrozumiany dzień |
| 2. Dane kontaktowe i wszystkie auta | Właściwe pytanie o dane i komplet aut | Powtórzenie auta w odpowiedzi |
| 3. Nowe zasady i świeże rozmowy | Próba, 45 rozmów i zamrożone zasady | Zbyt łagodna kontrola |
| 4. Płatny test i raport | Werdykt z 225 rozmów | Wynik poniżej progu |

**Prerequisites:** działająca lokalna baza, dostęp do Google i zgoda na każdy płatny krok.
**Estimated effort:** cztery fazy, każda z osobnym odbiorem.
**Cost:** około 0,22 USD za próbę i 0,65 USD za test. Dotąd wydano 4,59 USD z limitu 10 USD.

## Open Risks & Assumptions

- Inne rozmowy mogą być łatwiejsze lub trudniejsze niż w pierwszym teście. Raport powie to obok wyniku.
- Zero groźnych błędów w 45 różnych rozmowach nie wyklucza ryzyka około 6%.
- Test pisany nie sprawdza rozpoznawania mowy ani głosu.
- Wynik poniżej progu też publikujemy. Następna poprawka wymaga nowego testu.

## Success Criteria (Summary)

- Zero groźnych błędów.
- Co najmniej 203 z 225 rozmów poprawnych.
- Co najmniej 45 z 50 rozmów o terminach poprawnych.
