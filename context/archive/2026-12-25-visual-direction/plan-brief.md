# Kierunek wyglądu — Plan Brief

> Full plan: `context/changes/visual-direction/plan.md`
> Research: `context/changes/visual-direction/research.md`

## What & Why

Wybieramy wygląd ekranu rozmowy i karty auta na klikalnych makietach. Robimy to przed budową aplikacji, żeby nie przerabiać później gotowego ekranu.

## Starting Point

Agent mówi po polsku, ale nie ma żadnego ekranu. Mamy przegląd najlepszych aplikacji i dane 50 aut bez zdjęć.

## Desired End State

Użytkownik otwiera jeden plik i widzi wybrany ekran ze wszystkimi stanami, na komputerze i w widoku telefonu. Krótkie zasady mówią, jak zbudować go w S-01.

## Key Decisions Made

| Decision | Choice | Why (1 sentence) | Source |
| --- | --- | --- | --- |
| Styl | Jasny premium, jeden akcent | Wybór użytkownika, zgodny z Porsche Finder i Rivian. | Plan |
| Forma | Strona HTML, React dopiero w S-01 | Szybko widać efekt bez budowania aplikacji. | Plan |
| Układ | Dwie wersje, użytkownik wybiera | Oba wzory są sprawdzone, a wybór łatwiejszy na żywo. | Plan |
| Zdjęcia | Wolne licencje z autorem i podpisem „zdjęcie poglądowe” | Można ich użyć legalnie i uczciwie wobec klienta. | Plan |
| Stan rozmowy | Zawsze słowami, nie samą animacją | Tak robią najlepsze ekrany głosowe. | Research |
| Komputer | Rozmowa w panelu, auta obok | Układ znany w Polsce z Otomoto. | Research |

## Scope

**In scope:**

- kolory, czcionka, odstępy i trzy zdjęcia
- dwa układy z tą samą scenką rozmowy
- wszystkie stany wybranego ekranu
- zasady dla S-01

**Out of scope:**

- React, mikrofon i prawdziwa rozmowa
- zdjęcia do wszystkich 50 aut
- umawianie jazdy i panel pracownika
- logo i tryb ciemny

## Architecture / Approach

Wspólne tokeny, karta i scenka → układ A oraz układ B → wybór → stany i zasady → S-01. Zwykłe pliki w `design/`, bez instalowania pakietów i bez internetu.

## Phases at a Glance

| Phase | What it delivers | Key risk |
| --- | --- | --- |
| 1. Podstawy | Kolory, czcionka, trzy podpisane zdjęcia | Trudno o ładne wolne zdjęcie właściwej generacji auta |
| 2. Dwa układy | Makiety A i B oraz wybór | Ocenianie szczegółów zamiast układu |
| 3. Dopracowanie i zasady | Wszystkie stany i opis dla S-01 | Rozrost poza ekran rozmowy i kartę |

**Prerequisites:** brak, inspiracje są zebrane.
**Estimated effort:** 3 fazy, każda z przystankiem na sprawdzenie przez użytkownika.

## Open Risks & Assumptions

- Jeśli zabraknie dobrego wolnego zdjęcia któregoś auta, zamieniamy auto na inne pasujące z listy.
- Makieta nie sprawdza prawdziwego opóźnienia rozmowy, zrobi to S-01.
- Kolejność danych na karcie to nasza ocena, a nie wynik badań z klientami.

## Success Criteria (Summary)

- Użytkownik wybiera układ i akceptuje jego stany na komputerze i w widoku telefonu.
- Tekst jest czytelny, a każde zdjęcie ma autora i licencję.
- S-01 może ruszyć bez dalszych decyzji o wyglądzie.
