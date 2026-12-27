<!-- IMPL-REVIEW-REPORT -->

# Implementation Review: Wejście z linku

- **Plan**: context/changes/access-link/plan.md
- **Scope**: Full plan
- **Reviewed phases**: 1, 2, 3
- **Date**: 2026-12-27
- **Verdict**: APPROVED
- **Findings**: 0 critical, 1 warning, 3 observations

Przegląd wykonał ten sam agent, który pisał kod, bez osobnych agentów przeglądu. Zakres: commity po 51ec3ed do 7704298.

## Verdicts

| Dimension           | Verdict |
| ------------------- | ------- |
| Plan Adherence      | PASS    |
| Scope Discipline    | PASS    |
| Safety & Quality    | PASS    |
| Architecture        | PASS    |
| Pattern Consistency | PASS    |
| Success Criteria    | WARNING |

## Sprawdzenia

- Testy szybkie (1063) i z bazą (414): wszystkie przechodzą. Przy równoczesnych testach strony dwa z szybkich raz nie przeszły (F1). `ruff check` i `ruff format --check`: bez uwag.
- Strona: kontrola typów, lint, 162 testy i 324 testy w przeglądarce przechodzą, a strona się buduje.
- Działający serwer na zły, pusty i uszkodzony kod odpowiada odmową, na żądanie bez adresu strony kodem 403, a kod nie trafia do logu.
- Migrację na nowej i istniejącej bazie sprawdzają testy. Na prawdziwej bazie nie była powtarzana.
- Limit 5 rozmów przy równych startach, jednorazowe zaliczenie i odmowa przed płatnymi usługami są zgodne z planem.
- Poza planem powstały `web/src/conversation/trial.ts` i `GET /api/staff/session`. Pierwszy trzyma kod strony klienta poza panelem, drugi pozwala sprawdzić logowanie przed prośbą o mikrofon. Obie zmiany są uzasadnione.
- Krok 3.8 nie jest potwierdzony: w bazie nie ma żadnej rozmowy próbnej z panelu. W planie nie jest odhaczony.

## Findings

### F1 — Test zegara rozmowy zależy od obciążenia komputera

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Success Criteria
- **Location**: tests/test_time_limit.py:7
- **Detail**: W czasie przeglądu nie przeszedł `test_warning_waits_until_the_agent_answers`, bo komputer robił równocześnie testy strony. Test daje zegarowi 80 ms na znalezienie ciszy. Wstrzymanie programu na 60 ms zmienia wynik, a na 30 ms nie. Sam zegar rozmowy ma w tym miejscu 20 sekund i działa poprawnie. Drugi test, który wtedy nie przeszedł, nie został rozpoznany, bo skrócony zapis pominął jego nazwę. Powtórka wszystkich testów była czysta.
- **Fix**: Wydłużyć w teście czekanie na ciszę i odsunąć koniec rozmowy, żeby krótkie przestoje nie zmieniały wyniku.
- **Decision**: FIXED

### F2 — Start rozmowy może czekać bez końca

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Pattern Consistency
- **Location**: web/src/conversation/access.ts:127
- **Detail**: Sprawdzenie linku i zapytania panelu mają limit czasu, a prośba o rozpoczęcie rozmowy nie. Gdy serwer przyjmie prośbę i nie odpowie, strona zostaje na „Łączę”, aż klient sam zakończy. Wniosek pochodzi z kodu, nie z próby na żywo.
- **Fix**: Dodać ten sam limit 10 sekund. Potem strona pokaże zwykły błąd połączenia.
- **Decision**: FIXED

### F3 — Błąd plików zużywa rozmowę klienta

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: voice_agent/main.py:162, voice_agent/main.py:194
- **Detail**: Agent zalicza rozmowę, a dopiero potem czyta ustawienia i listę zdjęć. Gdy któregoś pliku brakuje albo jest uszkodzony, klient widzi błąd, a z linku znika jedna rozmowa. Pięć prób zużywa cały link. Wniosek pochodzi z kodu, nie z próby na żywo.
- **Fix**: Wczytać ustawienia i zdjęcia przed zaliczeniem. Nie uruchamia to niczego płatnego.
- **Decision**: FIXED

### F4 — Skrypt próby panelu nie mówi, gdzie zacząć rozmowę

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Plan Adherence
- **Location**: probe/conversation-script.md:37
- **Detail**: Kroki 2 i 4–6 każą zacząć rozmowę, ale nie wspominają o „Rozmowie próbnej”. Sam adres strony już jej nie zaczyna, więc osoba testująca trafi na odmowę.
- **Fix**: Dopisać w kroku 2, że rozmowę zaczyna się w panelu przyciskiem „Rozmowa próbna”.
- **Decision**: FIXED
