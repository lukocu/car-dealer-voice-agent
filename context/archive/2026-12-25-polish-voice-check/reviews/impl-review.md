<!-- IMPL-REVIEW-REPORT -->

# Implementation Review: Próba rozmowy po polsku

- **Plan**: context/changes/polish-voice-check/plan.md
- **Scope**: Full plan
- **Reviewed phases**: 1, 2, 3, 4
- **Date**: 2026-12-25
- **Verdict**: APPROVED
- **Findings**: 0 critical, 2 warnings, 4 observations

Przegląd wykonał ten sam agent, który pisał kod, bez osobnych agentów przeglądu. Projekt nie ma git, więc zakres zmian ustalono z plików wymienionych w planie i z zawartości folderów, a nie z historii.

## Verdicts

| Dimension           | Verdict |
| ------------------- | ------- |
| Plan Adherence      | PASS    |
| Scope Discipline    | PASS    |
| Safety & Quality    | WARNING |
| Architecture        | PASS    |
| Pattern Consistency | PASS    |
| Success Criteria    | PASS    |

## Sprawdzenia

- `pytest`: 156 testów przechodzi. `ruff check` i `ruff format --check`: bez uwag. `probe.summarize`: 40 odpowiedzi, kod 0.
- Nie powtórzono płatnych poleceń: `check_services`, `make_audio`, `run_stt`. Przeszły we wcześniejszych fazach.
- Klucze z `.env` i `secrets/` nie występują w innych plikach projektu (poza `.venv`, której nie skanowano). Nie ma nagrań rozmów.
- Lista aut w kodzie zgadza się z `cars_50.csv`.
- Odstępstwa od planu: numer czytany trójkami i dodatkowy `speech.py` (prośba użytkownika, opisane w `results.md`) oraz konsola Pythona zamiast `lk` (dopuszczona w planie).

## Po poprawkach

- `pytest`: 165 testów przechodzi, `ruff` bez uwag. Celowe zepsucie każdej poprawki w kopii projektu psuło testy.
- 30 pisanych rozmów z prawdziwym Gemini (6 sytuacji po 5 razy): wszystkie dały poprawne dane. Nie powtórzono rozmowy głosem.

## Findings

### F1 — Agent przyjmuje godzinę, która już minęła

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: voice_agent/agent.py:45, voice_agent/prompt.py:67
- **Detail**: Sprawdzany jest tylko dzień. O 20:27 `parse_details` przyjęło termin na ten sam dzień o 00:01. Model AI dostaje w instrukcji datę, ale nie godzinę, więc sam tego nie wychwyci ani nie policzy „za dwie godziny”.
- **Fix**: Przekazać bieżącą datę z godziną do instrukcji i do `parse_details`, odrzucać minione terminy i dodać test.
- **Decision**: FIXED. Agent odrzuca miniony termin i zna godzinę rozpoczęcia rozmowy. Pierwsza wersja poprawki błędnie odrzuciła „za dwie godziny”, więc instrukcja dostała przeliczony przykład.

### F2 — Żaden test nie pilnuje, że tekst rozmowy domyślnie nie trafia na dysk

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: voice_agent/main.py:45, tests/test_main.py:33
- **Detail**: Kod działa dobrze. Po celowym odwróceniu warunku `PROBE_SAVE_TRANSCRIPT` w kopii projektu testy `test_main.py` i `test_metrics.py` nadal przechodziły, więc przypadkowa zmiana zaczęłaby zapisywać rozmowy bez ostrzeżenia.
- **Fix**: Dodać test `entrypoint` bez zmiennej i z wartością `1`.
- **Decision**: FIXED. Testy sprawdzają brak zmiennej, `0` i `1`; odwrócenie warunku teraz je psuje.

### F3 — Odrzucony Flux nadal jest w kodzie agenta

- **Severity**: 👁 OBSERVATION
- **Impact**: 🔎 MEDIUM — warto się zatrzymać, jest prawdziwy kompromis
- **Dimension**: Architecture
- **Location**: voice_agent/services.py:46, probe/check_services.py:114
- **Detail**: Dla Flux kod podmienia prywatną funkcję wtyczki Deepgram przy każdym starcie. `check_services` zgłasza też błąd, gdy zawiedzie Flux, choć agent go nie używa.
- **Fix**: Usunąć wariant Flux na początku S-01.
  - Strength: mniej kodu i brak zależności od prywatnej funkcji biblioteki.
  - Tradeoff: ponowne porównanie z Flux wymaga przywrócenia kodu, a projekt nie ma jeszcze git.
  - Confidence: HIGH — Flux nie osiągnął progu w żadnej kategorii.
  - Blind spot: przyszła wersja Flux może lepiej znać polski.
- **Decision**: DEFERRED do początku S-01.

### F4 — Potwierdzenia danych pilnuje tylko instrukcja modelu

- **Severity**: 👁 OBSERVATION
- **Impact**: 🔎 MEDIUM — warto się zatrzymać, jest prawdziwy kompromis
- **Dimension**: Safety & Quality
- **Location**: voice_agent/agent.py:66
- **Detail**: `save_details` nie sprawdza, czy rozmówca potwierdził dane. W próbie wystarcza, bo nic nie jest rezerwowane. Zgodne z planem.
- **Fix**: W S-04 dodać kontrolę w programie przed zapisem prawdziwej jazdy.
  - Strength: pomyłka modelu nie utworzy rezerwacji.
  - Tradeoff: dodatkowy krok w logice rozmowy.
  - Confidence: MEDIUM — sposób zależy od projektu S-04.
  - Blind spot: nie zmierzono, jak często model pomija potwierdzenie.
- **Decision**: DEFERRED do S-04.

### F5 — Zła nazwa STT_VARIANT daje długi techniczny błąd

- **Severity**: 👁 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: voice_agent/main.py:42
- **Detail**: Wartość jest sprawdzana dopiero po starcie rozmowy. Inne błędy ustawień dają jedną czytelną linię przed startem.
- **Fix**: Sprawdzić wartość przed startem albo usunąć ją razem z Flux (F3).
- **Decision**: FIXED. Wartość jest sprawdzana przed startem i daje jedną czytelną linię.

### F6 — README opisuje stary stan projektu

- **Severity**: 👁 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Pattern Consistency
- **Location**: README.md:5
- **Detail**: Tekst mówi o szkielecie i połączeniach z usługami, a próbna rozmowa już działa.
- **Fix**: Zaktualizować linię „Stan”.
- **Decision**: FIXED.
