# Wyniki: próba rozmowy po polsku

Stan na 2026-12-25. **Decyzja: bierzemy** wariant Nova-3. Użytkownik zaakceptował usługi i koszt około 5 USD miesięcznie z darmowym limitem głosu.

## Progi

| Co mierzymy | Próg | Wynik | Źródło | Ocena |
| --- | --- | --- | --- | --- |
| Numery telefonu bez błędu | ≥ 90% | 100% (60/60) | syntezator | spełniony wstępnie |
| Daty i godziny bez błędu | ≥ 90% | 100% (40/40) | syntezator | spełniony wstępnie |
| Marki i modele bez błędu | ≥ 90% | 86,7% (52/60) sam zapis mowy, 96,7% (58/60) po dopasowaniu do listy przez Gemini | syntezator | spełniony wstępnie po dopasowaniu |
| Mediana czasu odpowiedzi | ≤ 1,5 s | 1,16 s | rozmowy na żywo | spełniony |
| 95% odpowiedzi | ≤ 2,5 s | 1,86 s | rozmowy na żywo | spełniony |
| Koszt miesiąca (100 rozmów po 5 minut) | ≤ 10 USD | 5,16 USD po darmowym limicie głosu, 13,47 USD według cennika | zużycie z rozmów | spełniony tylko z darmowym limitem |

Użytkownik ocenił rozmowy na żywo: agent nie pomylił żadnego numeru, terminu ani auta. To ocena ze słuchu, bez liczenia prób w każdej kategorii.

## Liczba prób

- Mowa z syntezatora: 160 nagrań na wariant.
- Rozmowy na żywo: 40 zmierzonych odpowiedzi, 0 błędów usług.
  - 31 odpowiedzi z 3 zapisanych rozmów po przygotowaniu scenariusza (8, 12 i 11). Same dają medianę 1,16 s, 95% do 1,86 s, 5,19 USD po limicie i 14,04 USD według cennika.
  - 9 odpowiedzi z wcześniejszej próby, sprzed zmiany czytania numeru.
- Użytkownik zgłosił 4 rozmowy według scenariusza. Na dysku są 3 zapisy, czwartego brakuje.

## Wybrany wariant i ustawienia

- Rozpoznawanie mowy: Deepgram Nova-3, polski, z listą marek i modeli.
- Model AI: Gemini 3.5 Flash-Lite przez Vertex AI, region `eu`.
- Głos: Google `pl-PL-Chirp3-HD-Aoede`.
- Koniec wypowiedzi: cisza 0,8 s. To największa część czasu odpowiedzi.
- Numer telefonu jest czytany grupami po trzy cyfry, słowami. Zmiana względem planu (cyfra po cyfrze) po uwadze użytkownika.
- Flux odpadł w teście rozpoznawania: numery 80%, daty 70%, auta 65%. Nie był sprawdzany w rozmowie.

## Ograniczenia pomiaru

- Treść rozmów nie jest zapisywana, więc poprawności na żywo nie da się policzyć z plików.
- W 3 zapisanych rozmowach 11 z 34 wypowiedzi agenta zostało przerwanych (0, 5 i 6), a scenariusz przewiduje 2 przerwania na 4 rozmowy. Użytkownik potwierdził, że sam wiele razy wchodził agentowi w słowo i że agent dobrze sobie z tym radził.
- Rozmowa w terminalu nie obejmuje przeglądarki i sieci LiveKit.
- Mówiła jedna osoba, na jednym komputerze.
- Część kosztu dotycząca modelu AI jest przeliczona z krótkich rozmów. Dłuższe mogą być trochę droższe.

## Do powtórzenia w S-01

1. Czas odpowiedzi w przeglądarce przez LiveKit.
2. Poprawność numerów, terminów i aut na żywo, liczona osobno dla każdej kategorii.
3. Przerwania: słuchawki i głośnik osobno. Początek wypowiedzi wchodzącej w słowo może zginąć.
4. Auto spoza listy: dziś zapisuje się jako „inne auto”, bez nazwy.
5. Koszt przy rozmowach trwających około 5 minut.
