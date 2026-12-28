# Lista innych aut — Plan Brief

> Full plan: `context/changes/other-cars-list/plan.md`

## What & Why

Pod kartami od asystenta pojawia się lista innych aut z oferty, które mogą zainteresować klienta. Klient widzi większy wybór i może od razu zapytać o auto albo umówić nim jazdę.

## Starting Point

Dziś klient widzi tylko karty aut, o których mówi asystent. Asystent zna wyłącznie te auta, więc nie umówiłby jazdy żadnym innym.

## Desired End State

Po pierwszych kartach pod spodem jest do 6 podobnych aut. „Zapytaj”, „Umów jazdę” i pytanie głosem działają dla każdego z nich. Wybrane auto dostaje dużą kartę obok obecnych.

## Key Decisions Made

| Decision | Choice | Why | Source |
|---|---|---|---|
| Kiedy widać listę | Po pierwszych kartach | Początek rozmowy zostaje spokojny | Użytkownik |
| Dobór | Podobne do pokazanych, w budżecie | Lista ma pasować do potrzeb klienta | Użytkownik |
| Obsługa | „Zapytaj” i „Umów jazdę”, także głosem | Działa, gdy trudno wymówić nazwę | Użytkownik |
| Nagłówek | „Posiadamy również:” | Zwykła informacja o ofercie, bez zachwalania | Użytkownik |
| Długość | Do 6, nowa po każdym szukaniu | Krótka i zgodna z rozmową | Użytkownik |
| Granica budżetu | Najwyżej 5% ponad | Ta sama zasada co przy kartach | Plan |
| Wybrane auto | Dodatkowa karta, pozostałe zostają | Klient nie traci poprzednich aut | Użytkownik |
| Wiedza asystenta | Pobiera listę dopiero, gdy klient pyta | Nie czyta jej sam i nie zwalnia | Plan |
| Przesyłanie | Razem z kartami, w jednej wiadomości | Lista zawsze pasuje do kart | Plan |

## Scope

**In scope:** dobór aut, przycisk „Zapytaj”, jazda autem z listy, pytania głosem, wygląd na komputerze i telefonie.

**Out of scope:** cała oferta na stronie, filtry, porównywanie aut, lista w panelu pracownika, zmiany w bazie.

## Architecture / Approach

```text
Szukanie -> karty + do 6 podobnych aut -> jedna wiadomość do strony
Strona   -> karty po kolei za głosem -> lista po ostatniej karcie
Klient   -> „Zapytaj” / „Umów jazdę” / głos -> auto dostaje kartę -> asystent odpowiada
```

## Phases at a Glance

| Phase | What it delivers | Key risk |
|---|---|---|
| 1. Dobór aut | Lista podobnych aut gotowa dla strony | Auta nie będą miały sensu dla klienta |
| 2. Rozmowa o aucie z listy | „Zapytaj”, jazda i pytania głosem | Pomylenie „pierwszej karty” z „pierwszym z listy” |
| 3. Lista na ekranie | Gotowa lista na komputerze i telefonie | Karty znikną albo ekran będzie skakał |

**Prerequisites:** działające karty i umawianie jazd. Nowe konta ani klucze nie są potrzebne.

**Estimated effort:** trzy etapy, wielkość średnia.

## Open Risks & Assumptions

- Przy niskim budżecie lista może mieć mniej niż 6 aut albo wcale się nie pojawić.
- Rzadkie paliwa, np. elektryczne, mają w ofercie jedno lub dwa auta, więc lista pokaże też inne paliwa.
- Próba na telefonie może poczekać na odłożone próby S-01.

## Success Criteria (Summary)

- Klient pyta o auto z listy i słyszy jego prawdziwą cenę, a poprzednie karty zostają.
- Asystent nie wspomina o liście, dopóki klient o nią nie zapyta.
- Lista nie zasłania kart i nie opóźnia odpowiedzi.
