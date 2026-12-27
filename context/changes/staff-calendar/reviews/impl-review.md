<!-- IMPL-REVIEW-REPORT -->

# Implementation Review: Jazdy w kalendarzu pracownika

- **Plan**: context/changes/staff-calendar/plan.md
- **Scope**: Full plan
- **Reviewed phases**: 1, 2, 3, 4
- **Date**: 2026-12-27
- **Verdict**: APPROVED
- **Findings**: 0 critical, 1 warning, 5 observations

Przegląd wykonał ten sam agent, który pisał kod, bez osobnych agentów przeglądu. Zakres: commity od ed374c7 do be206f4.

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

- Testy szybkie (1036) i z bazą (357): wszystkie przechodzą. `ruff check` i `ruff format --check`: bez uwag.
- Strona: `npm run check` i 255 testów w przeglądarce, wszystkie przechodzą.
- Migrację na nowej i istniejącej bazie sprawdzają testy. Na prawdziwej bazie nie była powtarzana.
- F1, F2, F4 i F5 są odtworzone na bazie testowej z kalendarzem w pamięci. Prawdziwy kalendarz nie był w przeglądzie zmieniany.
- Awaria Google niczego nie odwołuje, a program nie trzyma blokady jazd, gdy pyta Google. Stan kalendarza wymaga zalogowania i nie zawiera imienia ani telefonu.
- Poza planem powstał mały `app/logs.py`, wspólny z ocenianiem rozmów. Zdanie oceny brzmi teraz „Klient umówił jazdę próbną”, bo jazda mogła zostać potem odwołana. Obie zmiany są uzasadnione.
- Krok 4.7 jest potwierdzony częściowo: jazda umówiona głosem trafiła do kalendarza. Jej przeniesienie i usunięcie w panelu czeka na próbę, więc w planie nie jest odhaczony.
- Nie sprawdzono, co zostaje w koszu, gdy pracownik sam dopisze do wpisu gości lub załączniki. Program czyści tytuł, opis i miejsce.

## Findings

### F1 — Panel milczy, gdy Google odrzuca czyszczenie danych

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — warto chwilę pomyśleć, bo chodzi o dane klientów
- **Dimension**: Safety & Quality
- **Location**: app/calendar_sync.py:299, app/calendar_sync.py:340
- **Detail**: Gdy konto programu straci prawo zmiany wpisów, ale nadal może je czytać, porównanie uchodzi za udane. Imię i telefon zostają w Google po terminie, w którym miały zniknąć, a panel nie pokazuje żadnego problemu. Tak samo jest z cofnięciem złego terminu: panel pisze, że jazda zostaje na starej godzinie, a w kalendarzu widać nową. Jedyny ślad to wpis w dzienniku serwera.
- **Fix**: Pamiętać w `SyncHealth`, od kiedy Google odrzuca zmiany. Po 5 minutach panel pisze, że program nie może zmieniać kalendarza i trzeba sprawdzić uprawnienia.
  - Strength: obejmuje dodawanie, cofanie i czyszczenie bez zmiany w bazie.
  - Tradeoff: nowe pole w odpowiedzi serwera i jeden komunikat w panelu.
  - Confidence: HIGH, błąd powtarza się za każdym razem.
  - Blind spot: po restarcie serwera komunikat wraca dopiero po 5 minutach.
- **Decision**: FIXED

### F2 — Zamiana godzin dwóch jazd tym samym autem wraca

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: app/calendar_sync.py:188
- **Detail**: Gdy pracownik zamieni miejscami jazdy z 10 i 11 tym samym autem, obie wracają z powodem „to auto ma inną jazdę”. Dane są bezpieczne, ale README o tym nie mówi.
- **Fix**: Dopisać w README, że przy zamianie jedną jazdę trzeba najpierw przenieść na wolną godzinę i poczekać minutę.
- **Decision**: FIXED

### F3 — README nie ostrzega, że zmiana kalendarza wpisu odwołuje jazdę

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Plan Adherence
- **Location**: README.md:153, README.md:163
- **Detail**: Według planu przeniesienie wpisu do innego kalendarza działa jak usunięcie. README mówi tylko, że taki wpis trzeba usunąć ręcznie. Pracownik może więc nieświadomie odwołać jazdę.
- **Fix**: Dopisać to przy zasadzie o usuwaniu wpisu.
- **Decision**: FIXED

### F4 — Komunikat o odrzuconym przeniesieniu zostaje po jeździe

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: app/calendar_sync.py:284
- **Detail**: Komunikat widać przez 24 godziny, także gdy jazda już się zaczęła. Panel pisze wtedy „Zostaje…” o minionym terminie.
- **Fix**: Pokazywać tylko jazdy, które się jeszcze nie zaczęły.
- **Decision**: FIXED

### F5 — Dwa serwery naraz mogą cofnąć dobre przeniesienie

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: app/calendar_sync.py:208
- **Detail**: Jeden serwer przyjmuje przeniesienie na 12. Drugi, ze starszym odczytem z bazy, w tej samej chwili odrzuca następne przeniesienie i przywraca wpis na 10. Kolejne porównanie uznaje 10 za zmianę pracownika. Przy jednym serwerze, czyli tak jak teraz, to się nie zdarza.
- **Fix**: Tuż przed cofnięciem odczytać termin z bazy jeszcze raz.
- **Decision**: FIXED

### F6 — Jazda przeniesiona, a potem odwołana pokazuje pierwszy termin

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, można zostawić
- **Dimension**: Safety & Quality
- **Location**: app/conversations.py:293
- **Detail**: Po odwołaniu jazdy nie ma już w bazie, więc panel pokazuje termin z rozmowy, a nie ostatni. Napis „Jazda odwołana” jest poprawny.
- **Fix**: Nie zmieniać. Zapamiętanie ostatniego terminu wymagałoby dłuższego trzymania danych o odwołanych jazdach.
- **Decision**: SKIPPED (użytkownik zgodził się zostawić)

## Po poprawkach

- Testy szybkie (1036) i z bazą (362), `ruff check` i `ruff format --check`: przechodzą. `npm run check` i 258 testów w przeglądarce też.
- Celowe zepsucie każdej poprawki w kodzie powoduje błąd testu.
- F1: panel mówi o odrzucanych zmianach po 5 minutach. Krótka przerwa w działaniu Google nie liczy tego czasu od nowa. Nie sprawdzono tego na prawdziwym kalendarzu z odebranymi uprawnieniami.
- F5: cofnięcie używa terminu odczytanego z bazy tuż przed wysłaniem.
