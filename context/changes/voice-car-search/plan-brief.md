# Rozmowa z kartami aut — Plan Brief

> Full plan: `context/changes/voice-car-search/plan.md`

## What & Why

Klient mówi, czego szuka, słyszy 2-3 pasujące auta i widzi ich karty. To najważniejszy element projektu, bo sprawdza naraz polską rozmowę, prawdziwość cen i wygląd.

## Starting Point

Agent rozmawia po polsku tylko w oknie poleceń i nie zna oferty. Wygląd jest zatwierdzony jako makieta. Nie ma jeszcze bazy ani strony.

## Desired End State

Rozmowa działa w przeglądarce na komputerze i telefonie użytkownika. Karty zmieniają się w trakcie rozmowy, a każda podana cena pochodzi z oferty.

## Key Decisions Made

| Decision | Choice | Why (1 sentence) | Source |
|---|---|---|---|
| Wybór 2-3 aut | Tańsze, średnie i droższe | Klient od razu widzi rozpiętość oferty. | Plan |
| Budżet | Karty tylko w budżecie, wzmianka o jednym aucie do 5% droższym | Agent zachowuje się jak dobry sprzedawca, ale nie miesza wyników. | Plan |
| Ogólna prośba | Jedno pytanie, potem auta | Lepsze trafienie bez przesłuchiwania. | Plan |
| Zdjęcia | Wszystkie 50 aut | Każda rozmowa wygląda dobrze w portfolio. | Plan |
| „Umów jazdę” | Ukryty do S-04 | Strona nie obiecuje tego, czego nie robi. | Plan |
| Ceny | Program sprawdza każdą kwotę przed głosem i napisem | Sama instrukcja dla modelu nie daje pewności. | Plan |
| Przerwane połączenie | Krótka przerwa nie kończy rozmowy, odświeżenie zaczyna nową | To proste i nie wymaga zapisywania rozmów. | Plan |
| Usługi głosu | LiveKit, Deepgram Nova-3, Gemini, głos Aoede | Wygrały w próbie F-01. | Research |
| Dane oferty | Poza publicznym repozytorium | Licencja zbioru ogłoszeń nie jest potwierdzona. | Plan |

## Scope

**In scope:**

- baza z 50 autami i automatyczne testy
- szukanie aut i blokada cen spoza oferty
- strona rozmowy na komputer i telefon
- zdjęcia z autorem i licencją
- pomiar czasu, kosztu i poprawności

**Out of scope:**

- umawianie jazd (S-04) i kody dostępu (S-02)
- ustalanie, z czego klient może zrezygnować (S-03)
- zapis rozmów i panel pracownika (S-05)
- publiczny adres strony i nagrania dźwięku

## Architecture / Approach

Przeglądarka łączy się z agentem przez LiveKit Cloud. Model AI zamienia słowa na kryteria, a zwykły kod wybiera auta z bazy PostgreSQL. Agent mówi o autach i wysyła ich karty na stronę. Strona ma też testową wersję rozmowy, więc jej testy działają bez mikrofonu i kosztów.

## Phases at a Glance

| Phase | What it delivers | Key risk |
|---|---|---|
| 1. Baza z ofertą | 50 aut w bazie, testy na GitHubie | Docker musi działać na komputerze |
| 2. Szukanie aut | Pewne reguły wyboru i budżetu | Reguły dają wyniki dziwne dla klienta |
| 3. Agent zna ofertę | Rozmowa o prawdziwych autach, blokada cen | Szukanie wydłuża odpowiedź ponad 1,5 s |
| 4. Rozmowa w przeglądarce | Głos i dane aut na prostej stronie | Połączenie i zgoda na mikrofon |
| 5. Ekran i karty | Zatwierdzony wygląd i wszystkie stany | Najsłabiej znany użytkownikowi język |
| 6. Zdjęcia 50 aut | Galeria z podpisami | Brak dobrych zdjęć na wolnej licencji |
| 7. Próba całości | Pomiary i raport | Telefon, głośnik i przerywanie |

**Prerequisites:** uruchomiony Docker przed częścią 1, konto LiveKit Cloud przed częścią 4, Tailscale na telefonie przed częścią 7.
**Estimated effort:** 7 osobnych części, każda kończy się sprawdzeniem.

## Open Risks & Assumptions

- Koszt 100 rozmów po 5 minut wyniósł w próbie około 5 USD z darmowym limitem głosu i około 13,50 USD bez niego. Część 7 liczy go od nowa.
- Darmowy plan LiveKit wystarcza na próby, bo daje 5000 minut połączeń miesięcznie.
- Dla części aut może nie być dobrego zdjęcia. Karta pokaże wtedy „Brak zdjęcia”.
- Numery telefonu i terminy zmierzymy dopiero w S-04, bo tutaj agent ich nie zbiera.

## Success Criteria (Summary)

- Co najmniej 9 z 10 rozmów kończy się poprawnie i żadna cena nie jest zmyślona.
- Agent odpowiada zwykle w 1,5 s, a w 95% przypadków w 2,5 s.
- Rozmowa i karty działają na komputerze i telefonie użytkownika.
