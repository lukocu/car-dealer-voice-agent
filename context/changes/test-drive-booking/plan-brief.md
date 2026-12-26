# Umówienie jazdy próbnej głosem — Plan Brief

> Full plan: `context/changes/test-drive-booking/plan.md`

## What & Why

Klient umawia jazdę próbną w tej samej rozmowie, w której wybrał auto. Bez tego agent tylko opowiada o ofercie, a salon nie ma z rozmowy konkretnego spotkania.

## Starting Point

Agent zna ofertę i pokazuje karty, ale nie zna dzisiejszej daty i ma zakaz umawiania jazd. W bazie są tylko auta. Przycisk „Umów jazdę” jest ukryty.

## Desired End State

Klient mówi, że chce się umówić, albo klika przycisk. Wybiera dzień i godzinę, podaje imię i numer, sprawdza dane głosem i na ekranie, a po „tak” jazda jest w bazie.

## Key Decisions Made

| Decision | Choice | Why (1 sentence) | Source |
|---|---|---|---|
| Proponowanie terminu | Najpierw dzień, potem 2-3 wolne godziny | Rozmowa brzmi naturalnie i szybko trafia w potrzebę. | Plan |
| „Umów jazdę” | Zaczyna umawianie głosem | Od razu wiadomo, o które auto chodzi. | Plan |
| Ekran | Podsumowanie z całym numerem, potem „Jazda umówiona” | Błąd w numerze łatwiej zobaczyć niż usłyszeć. | Plan |
| Święta | Salon zamknięty w dni ustawowo wolne | Klient nie przyjedzie pod zamknięte drzwi. | Plan |
| Limit | Dwie nadchodzące jazdy na numer | Można porównać dwa auta, a jedna osoba nie zajmie kalendarza. | Plan |
| Zgoda | Sprawdza ją program, nie tylko model | Bez jasnego „tak” po podsumowaniu zapis jest niemożliwy. | F-01 (F4) |
| Zdania z terminem | Układa je program | Model nie może zmienić godziny ani cyfry. | Plan |
| Podwójna jazda | Blokuje ją sam zapis w bazie | Dwie rozmowy mogą trwać równocześnie. | Roadmap |
| Jazdy i oferta | Jazda pamięta nazwę auta, bez powiązania tabel | Ponowne wczytanie oferty nie kasuje jazd. | Plan |

## Scope

**In scope:**

- wolne terminy, święta, limit i zapis jazd
- umawianie głosem z potwierdzeniem i poprawkami
- blokada zmyślonych terminów i naturalna wymowa dat
- przycisk, podsumowanie i wynik na ekranie
- usuwanie danych 7 dni po jeździe, także gdy nikt nie rozmawia
- pomiar numerów i terminów na żywo

**Out of scope:**

- zmiana i odwołanie jazdy głosem, SMS-y
- kalendarz pracownika (S-08), panel (S-05), prośba o kontakt (S-06)
- formularz na stronie i dane inne niż imię i numer

## Architecture / Approach

Model AI rozumie klienta i wybiera jedno z trzech narzędzi: wolne godziny, sprawdzenie danych, zapis. Zwykły kod liczy terminy, układa zdania z datą, sprawdza zgodę i zapisuje jazdę w PostgreSQL. Strona dostaje podsumowanie tą samą drogą co karty, a kliknięcie przycisku wraca do agenta.

## Phases at a Glance

| Phase | What it delivers | Key risk |
|---|---|---|
| 1. Kalendarz i zapis w bazie | Wolne terminy, zapis bez podwójnych jazd, sprzątanie | Dwa zapisy w tej samej chwili |
| 2. Agent umawia jazdę | Cała rozmowa z potwierdzeniem | Nowe zasady mogą pogorszyć szukanie aut |
| 3. Ekran umawiania | Przycisk, podsumowanie i wynik | Mało miejsca na telefonie |
| 4. Próba głosem | 10 rozmów, pomiary i raport | Numery i daty w prawdziwej mowie |

**Prerequisites:** działająca baza w Dockerze i usługi głosu z S-01. Część 4 wymaga czasu użytkownika przy komputerze.
**Estimated effort:** 4 osobne części. Trzy pierwsze nie wymagają prób przy komputerze, tylko odsłuchania próbki i obejrzenia zrzutów.

## Open Risks & Assumptions

- Próby na żywo z S-01 są odłożone. Ich wynik może jeszcze zmienić rozmowę, na której opiera się ta zmiana.
- Sprawdzanie zgody jest celowo ostrożne. Nietypowa odpowiedź może oznaczać jedno dodatkowe pytanie, ale nigdy zapis bez zgody.
- Numery i daty z syntezatora rozpoznawały się bezbłędnie. Prawdziwy głos sprawdzi dopiero część 4.
- Program nie sprawdza, czy numer należy do klienta.

## Success Criteria (Summary)

- Co najmniej 9 z 10 rozmów kończy się poprawnie, a zapisane dane są takie, jak potwierdził klient.
- Ani razu nie pada zmyślony termin i nic nie zapisuje się bez zgody.
- Dwie osoby nie umówią tego samego auta na tę samą godzinę.
