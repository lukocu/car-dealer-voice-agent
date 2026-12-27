# Wejście z linku — Plan Brief

> Full plan: `context/changes/access-link/plan.md`

## What & Why

Klient zaczyna rozmowę tylko z linku z kodem. Limit liczby i długości rozmów chroni budżet, gdy ktoś prześle link dalej.

## Starting Point

Dziś rozmowę może zacząć każdy, kto otworzy stronę. Nie ma licznika, a rozmowa może trwać bez końca. Panel z PIN-em już działa.

## Desired End State

Pracownik tworzy link w panelu i go wysyła. Klient ma 5 rozmów przez 14 dni, każdą do 15 minut. Gdy link nie działa, widzi dlaczego. Pracownik testuje z panelu bez zużywania linków.

## Key Decisions Made

| Decision | Choice | Why | Source |
|---|---|---|---|
| Limit linku | 5 rozmów, 14 dni od utworzenia | Zasada z wymagań | PRD |
| Tworzenie | W panelu | Bez terminala, także na telefonie | Użytkownik |
| Kiedy się liczy | Gdy asystent dołączy | Awaria nie zabiera rozmowy | Użytkownik |
| Długość | 15 minut z zapowiedzią | Jedna rozmowa nie zużyje budżetu | Użytkownik |
| Własne próby | Po zalogowaniu do panelu | Nie zużywają linków | Użytkownik |
| Kopiowanie | Tylko zaraz po utworzeniu | Baza nie zna działających kodów | Użytkownik |
| Ochrona limitu | Rezerwacja na serwerze, zaliczenie przez agenta | Tokenu nie da się użyć drugi raz | Plan |
| Trwająca rozmowa | Kończy się normalnie, gdy link wygaśnie | Klient nie zostaje przerwany | Plan |

## Scope

**In scope:** limit 15 minut, linki w panelu, sprawdzanie kodu, licznik, komunikaty dla klienta, rozmowa próbna, usuwanie starych linków.

**Out of scope:** publikacja strony, wysyłanie linków, wspólny miesięczny limit kosztów, zmiana limitów dla jednego linku, nazwa linku przy rozmowie.

## Architecture / Approach

```text
Panel -> link (w bazie tylko skrót kodu)
Klient -> strona sprawdza kod -> serwer rezerwuje miejsce i wydaje token
       -> agent zalicza rozmowę -> powitanie -> koniec do 15 minut
```

## Phases at a Glance

| Phase | What it delivers | Key risk |
|---|---|---|
| 1. Limit 15 minut | Zapowiedź, pożegnanie i powód końca | Koniec w trakcie zapisywania jazdy |
| 2. Linki w panelu | Tworzenie, kopiowanie, wyłączanie | Kod trafi do bazy lub logu |
| 3. Wejście tylko z linku | Kod, licznik i rozmowa próbna | Kilka startów naraz przekroczy limit |

**Prerequisites:** działający panel z PIN-em i baza. Nowe konta ani klucze nie są potrzebne.

**Estimated effort:** trzy etapy, wielkość średnia.

## Open Risks & Assumptions

- Aplikacja działa na komputerze użytkownika. Osoba z zewnątrz nie otworzy linku, dopóki strona nie zostanie opublikowana.
- Kilka linków razem nadal może przekroczyć miesięczny budżet. Pracownik ogranicza to liczbą linków i wyłączaniem.
- Po nieudanym połączeniu miejsce wraca do 4 minut.
- Zgubiony link trzeba zastąpić nowym.

## Success Criteria (Summary)

- Bez ważnego linku lub sesji panelu rozmowa się nie zaczyna.
- Z jednego linku nie da się odbyć więcej niż 5 rozmów, także przy startach naraz.
- Żadna rozmowa w przeglądarce nie trwa dłużej niż 15 minut i 30 sekund.
