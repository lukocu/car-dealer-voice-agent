# Próba rozmowy po polsku — Plan Brief

> Full plan: `context/changes/polish-voice-check/plan.md`

## What & Why

Budujemy małego agenta, z którym da się porozmawiać po polsku w terminalu, i mierzymy jego jakość, szybkość i koszt. Chcemy wiedzieć, czy wybrane usługi się nadają, zanim powstanie rozmowa z kartami aut.

## Starting Point

Działa tylko szkielet backendu z adresem `/health`. Użytkownik ma Google Cloud z płatnościami i Google AI Studio, a konto Deepgram trzeba założyć.

## Desired End State

Użytkownik rozmawia z agentem po polsku, a agent powtarza numer i termin do potwierdzenia. Raport mówi jasno, których usług używamy i na jakiej podstawie.

## Key Decisions Made

| Decision | Choice | Why (1 sentence) | Source |
| --- | --- | --- | --- |
| Test mowy | Zdania z syntezatora, też z szumem, plus rozmowa na żywo | Użytkownik wybrał syntezator, a żywy głos sprawdza, czy wynik nie jest zawyżony. | Plan |
| Próg jakości | 90% w każdej kategorii i potwierdzanie danych | Realny próg z zabezpieczeniem w rozmowie. | Plan |
| Rozpoznawanie | Porównanie Nova-3 i Flux 1.5 | Oba mają polski, a Flux sam wykrywa koniec wypowiedzi. | Research |
| Koniec wypowiedzi | Cisza dla Nova-3, model dla Flux | Domyślny wykrywacz LiveKit nie obsługuje polskiego. | Research |
| Model AI | Gemini 3.5 Flash-Lite przez Google Cloud | Jedno konto na model i głos, bez darmowego planu używającego treści. | Plan |
| Kod | `voice_agent/` zostaje, `probe/` jest tymczasowe | Nie piszemy agenta dwa razy. | Plan |

## Scope

**In scope:**

- połączenia z usługami
- test 40 zdań w 4 wersjach
- krótka rozmowa w terminalu
- pomiar czasu i kosztu, raport

**Out of scope:**

- oferta aut, baza, kalendarz
- strona i wygląd
- wdrożenie
- nagrywanie rozmów
- trzeci dostawca mowy

## Architecture / Approach

Mikrofon → Deepgram (tekst) → Gemini (odpowiedź) → Google Chirp 3 HD (głos) → głośnik. LiveKit Agents łączy te kroki i mierzy czas. Agent i test korzystają z tej samej konfiguracji.

## Phases at a Glance

| Phase | What it delivers | Key risk |
| --- | --- | --- |
| 1. Konta i połączenia | Każda usługa odpowiada po polsku | Uprawnienia i region w Google Cloud |
| 2. Test rozpoznawania | Porównanie Nova-3 i Flux | Syntezator jest łatwiejszy niż żywa mowa |
| 3. Próbna rozmowa | Agent, z którym można rozmawiać | Przerywanie podczas dyktowania numeru |
| 4. Pomiar i decyzja | Raport z wyborem usług | Czas odpowiedzi powyżej celu |

**Prerequisites:** konto Deepgram, konto usługi Google Cloud, mikrofon i głośnik lub słuchawki.
**Estimated effort:** 4 fazy, każda z przystankiem na sprawdzenie przez użytkownika.

## Open Risks & Assumptions

- LiveKit nie wymienia polskiego dla Flux w swojej dokumentacji, więc działanie wersji 1.5 potwierdzi faza 1.
- Koszt miesięczny zakłada 100 rozmów po 5 minut.
- Pomiar w terminalu nie obejmuje przeglądarki i sieci, więc S-01 go powtórzy.

## Success Criteria (Summary)

- Co najmniej 90% numerów, dat i aut zapisanych bez błędu, liczone osobno.
- Typowa odpowiedź do 1,5 s, a 95% do 2,5 s.
- Koszt miesięczny do 10 USD i decyzja zaakceptowana przez użytkownika.
