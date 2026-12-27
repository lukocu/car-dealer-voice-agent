# Jazdy w kalendarzu pracownika — Plan Brief

> Full plan: `context/changes/staff-calendar/plan.md`

## What & Why

Umówiona jazda sama trafia do Kalendarza Google pracownika. Pracownik może ją tam przenieść lub odwołać, bez drugiego miejsca do pilnowania.

## Starting Point

Jazdy są w bazie i w panelu przy rozmowie. Nikt nie może ich przenieść ani odwołać, a kalendarza jeszcze nie ma.

## Desired End State

Jazda pojawia się w kalendarzu „Jazdy próbne” zwykle w ciągu minuty. Przeciągnięcie wpisu zmienia termin, a usunięcie odwołuje jazdę i zwalnia godzinę dla innych klientów. 7 dni po jeździe dane znikają też z kalendarza i jego kosza.

## Key Decisions Made

| Decision | Choice | Why | Source |
|---|---|---|---|
| Kalendarz | Osobny „Jazdy próbne” | Program nie dotyka prywatnych spotkań | Użytkownik |
| Treść wpisu | Auto, imię i telefon | Pracownik może od razu zadzwonić | Użytkownik |
| Zmiany w kalendarzu | Przeniesienie i usunięcie działają w bazie | Jedno miejsce pracy | Użytkownik |
| Awaria | Ponowne próby i informacja w panelu | Zaległość nie ginie po cichu | Użytkownik |
| Niemożliwy termin | Wpis wraca, panel podaje powód | Dwie osoby nie dostaną tego samego miejsca | Plan, do potwierdzenia |
| Usunięcie | Działa po minucie | Jest czas na cofnięcie pomyłki | Plan, do potwierdzenia |
| Terminy pracownika | Godziny otwarcia, także dziś i dalej niż 14 dni | Limit 14 dni dotyczy klientów | Plan |
| Miejsce synchronizacji | Serwer strony, co 30 sekund | Rozmowa nie czeka na Google | Plan |

## Scope

**In scope:** dodawanie wpisów, przenoszenie, odwoływanie, usuwanie danych po 7 dniach, stan jazdy i komunikaty w panelu.

**Out of scope:** powiadamianie klienta, zmiany przez agenta, jazdy dodawane w kalendarzu, zaproszenia, przypomnienia, kalendarz w panelu.

## Architecture / Approach

```text
Rozmowa -> jazda w bazie <--> serwer strony (co 30 s) <--> Kalendarz Google
                |                    |
                v                    v
        wolne terminy agenta   stan i komunikaty w panelu
```

## Phases at a Glance

| Phase | What it delivers | Key risk |
|---|---|---|
| 1. Połączenie z kalendarzem | Dostęp i próba na zmyślonym wpisie | Google może nie dać dostępu kontu technicznemu |
| 2. Jazdy trafiają do kalendarza | Wpisy, ponowne próby i usuwanie danych | Podwójny wpis lub dane w koszu |
| 3. Zmiany działają w bazie | Przenoszenie i odwoływanie | Awaria pomylona z odwołaniem |
| 4. Panel i pełna próba | Stan jazdy i komunikaty | Panel pokaże stary termin |

**Prerequisites:** zgoda na włączenie Calendar API oraz kalendarz „Jazdy próbne” udostępniony kontu technicznemu.

**Estimated effort:** cztery etapy. Wielkość średnia do dużej, bo zmiany działają w obie strony.

## Open Risks & Assumptions

- Dostęp konta technicznego do zwykłego kalendarza i czyszczenie kosza nie są jeszcze sprawdzone na żywo. Robi to faza 1, zanim powstanie reszta.
- Imię i telefon trafiają do Google. Kalendarz należy udostępnić tylko pracownikom.
- Kopie wpisów i wpisy przeniesione do innego kalendarza trzeba usunąć ręcznie.
- Program nie informuje klienta o zmianie terminu.

## Success Criteria (Summary)

- Każda nadchodząca jazda ma dokładnie jeden wpis, także po awarii.
- Przeniesienie i odwołanie widać w panelu, a agent zna wolne godziny.
- Awaria kalendarza nie psuje umawiania i niczego nie odwołuje.
