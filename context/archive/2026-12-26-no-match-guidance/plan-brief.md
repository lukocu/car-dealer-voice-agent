# Rozmowa, gdy żadne auto nie pasuje — Plan Brief

> Full plan: `context/changes/no-match-guidance/plan.md`

## What & Why

Gdy nic nie pasuje, klient słyszy to wprost i dostaje najwyżej dwie propozycje prawdziwych aut z informacją, czym się różnią. Dziś agent zgaduje, z czego warto zrezygnować, i czasem radzi zmianę, która nic nie daje.

## Starting Point

Wyszukiwanie zwraca pusty wynik bez powodu, a model dostaje tylko polecenie, żeby poprosić o zmianę wymagań. Agent uczciwie mówi o braku auta, ale podpowiada w ciemno i dopytuje dalej po odmowie.

## Desired End State

Na prośbę „SUV, diesel, automat, 4x4, do 50 tysięcy” klient słyszy, że takiego auta nie ma, ale bez 4x4 jest Peugeot 3008 za 47 900 zł, a z 4x4 Ford Kuga za 57 000 zł. Oba auta widzi na ekranie i od razu może umówić jazdę.

## Key Decisions Made

| Decision | Choice | Why (1 sentence) | Source |
|---|---|---|---|
| Podpowiedź | Dwie pewne zmiany z autem, ceną i kartą | Klient wybiera między prawdziwymi autami. | Plan |
| Kolejność | Najpierw w budżecie, potem wyższa cena | Agent nie naciąga na droższe auto. | Plan |
| Odmowa | Agent przyjmuje ją i pyta, czy pomóc w czymś innym | Uczciwie i bez nacisku. | Plan |
| Kto szuka zmiany | Program, a nie model | Przy pustym wyniku model najłatwiej zmyśla. | Roadmap |
| Marka lub model | Zmiana dopiero, gdy nic innego nie pomaga | Kto pyta o Superba, chce Superba. | Plan |
| Jedna zmiana nie wystarcza | Jedno najbliższe auto z podanymi różnicami | Lepsze konkretne auto niż długa lista ustępstw. | Plan |

## Scope

**In scope:**

- wybór najbliższych aut i opis różnicy
- wypowiedź agenta, karty, „pokaż inne” i odmowa
- naprawa zdania o braku auta zastępowanego przez blokadę cen
- testy i pisane rozmowy

**Out of scope:**

- kontakt z pracownikiem (S-06)
- wygląd strony i kart
- zapamiętywanie, czego klient szukał
- modele spoza listy, bo to już działa

## Architecture / Approach

```
wymagania ──► szukanie ──► są auta ──► jak dotąd
                  │
                  └──► pusto ──► czego brakuje każdemu autu ──► 1-2 najbliższe
                                                                    │
                                            agent mówi różnicę ◄────┴────► karty
```

Warunki wymagań są w jednym miejscu i służą do szukania oraz do ustalania różnic. Model dostaje gotowe auta i gotowy opis.

## Phases at a Glance

| Phase | What it delivers | Key risk |
|---|---|---|
| 1. Szukanie najbliższych aut | Najwyżej dwa prawdziwe auta z listą różnic | Propozycja formalnie bliska, a dla klienta bez sensu |
| 2. Rozmowa o tym, z czego zrezygnować | Wypowiedź, karty, odmowa i pisane rozmowy | Zbyt długa wypowiedź albo podpowiedź od siebie |

**Prerequisites:** działająca rozmowa z kartami (S-01), baza z ofertą, dostęp do Google
**Estimated effort:** dwie krótkie sesje, po jednej na część

## Open Risks & Assumptions

- Kolejność rezygnacji jest stała. Dla części klientów kolor będzie ważniejszy niż napęd, ale zawsze mogą to powiedzieć.
- Auto droższe o ponad połowę budżetu pojawia się tylko wtedy, gdy nie ma innej propozycji. Agent podaje cenę, więc klient sam to ocenia.
- Próby głosem dołączą do odłożonych prób z S-01, S-04 i S-05.

## Success Criteria (Summary)

- Klient zawsze słyszy wprost, że takiego auta nie ma.
- Każda propozycja istnieje i różni się dokładnie tym, co mówi agent.
- Odmowa kończy temat bez nacisku.
