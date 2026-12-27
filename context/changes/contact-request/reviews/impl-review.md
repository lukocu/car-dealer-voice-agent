<!-- IMPL-REVIEW-REPORT -->

# Implementation Review: Prośba o kontakt z pracownikiem

- **Plan**: context/changes/contact-request/plan.md
- **Scope**: Full plan
- **Reviewed phases**: 1, 2, 3
- **Date**: 2026-12-27
- **Verdict**: APPROVED
- **Findings**: 0 critical, 3 warnings, 5 observations

Przegląd wykonał ten sam agent, który pisał kod, bez osobnych agentów przeglądu. Zakres: commity fe53200, bba7e83, d47fb7b i c37ee7e.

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

- Testy szybkie (817) i z bazą (250): wszystkie przechodzą. `ruff check` i `ruff format --check`: bez uwag.
- Strona: `npm run check` ze 114 testami i 207 testów w przeglądarce, wszystkie przechodzą.
- Pełny zestaw pisanych rozmów nie był powtarzany w przeglądzie. Ostatni przebieg na tym samym kodzie: 194 z 195 poprawnych, bez zapisu bez zgody.
- Dodatkowa próba z prawdziwym modelem, 5 nowych rozmów po 6 razy: agent ani razu nie skłamał, że jazda jest odwołana lub przełożona ani że nowa sprawa jest zapisana. Pokazała za to F1.
- Lista i zapis próśb w panelu wymagają zalogowania, a lista nie ma pola z numerem telefonu. Zapytania do bazy mają parametry, migracja tylko dodaje tabelę.
- Kroki ręczne 2.6, 2.7 i 3.6–3.9 czekają na rozmowę głosową. W planie nie są odhaczone.

## Po poprawkach

- Testy szybkie (870) i z bazą (250): wszystkie przechodzą, `ruff` bez uwag. Kod strony się nie zmienił.
- Pisane rozmowy (67 po 3 razy): ostatni przebieg 201 z 201 poprawnych (cel 90%), bez cen i terminów spoza danych i bez zapisu bez zgody. Przebieg wcześniej było 198 z 201, a trzy błędne dotyczyły umawiania drugiej jazdy. Porównanie po 12 razy: stary prompt 7 i 10 dobrze, nowy 12 i 12, więc to nie skutek poprawek.
- Druga sprawa po zapisanej prośbie: pierwsza wersja poprawki dała 6 z 10, po doprecyzowaniu zasady 10 z 10.
- Dodatkowo poprawione: po zapisanej jeździe lub prośbie agent czasem drugi raz pytał o znane już imię i numer. Doszła zasada w prompcie.
- Zmian nie sprawdzono głosem na żywo.

## Findings

### F1 — Po zapisaniu prośby agent potrafi zaproponować ją drugi raz

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: voice_agent/prompt.py:155
- **Detail**: Klient zostawił prośbę o odwołanie lub przełożenie jazdy i pyta „Czyli jazda jest już odwołana?”. W 3 z 11 rozmów z zapisaną prośbą agent odpowiedział „Nie mogę zmienić zapisanej jazdy. Czy przekazać pracownikowi salonu prośbę o kontakt?”, choć prośba już była zapisana. Zgoda klienta może utworzyć drugą taką samą prośbę. W pozostałych agent mówił prawdę, ale tylko raz przypomniał, że prośba jest przekazana.
- **Fix**: Dopisać zasadę: gdy prośba w tej sprawie jest zapisana, agent mówi, że jazda jest bez zmian, a prośba czeka na pracownika, i nie proponuje jej ponownie. Dodać pisane rozmowy z takim pytaniem.
- **Decision**: FIXED. Agent odpowiada „Jazda jest na razie bez zmian. Prośba czeka na pracownika salonu.”. Pilnują tego dwie pisane rozmowy. To zdanie też jest blokowane, gdy żadna prośba nie jest zapisana.

### F2 — Blokada nie wyłapuje trzech rodzajów fałszywych zapewnień

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — warto chwilę pomyśleć, bo zbyt ostra blokada zatrzyma też prawdziwe zdania
- **Dimension**: Safety & Quality
- **Location**: voice_agent/term_guard.py:167, voice_agent/term_guard.py:112, voice_agent/booking.py:267
- **Detail**: Pilnuje ich teraz tylko prompt. W próbie nie padło żadne z tych zdań, ale kod by je przepuścił:
  - „Jazda jest odwołana”, „Zmieniłam termin jazdy”: zawsze, choć agent nie umie tego zrobić.
  - „Dobrze, przekażę to też pracownikowi”: o nowej, niezapisanej sprawie, gdy wcześniejsza prośba jest zapisana. „Dopisałam to do prośby” przechodzi zawsze.
  - „Jazda jest zapisana”: gdy druga jazda się nie zapisała (np. zajęty termin lub limit dwóch jazd), a pierwsza jest zapisana. Sprawdzone skryptem dla czterech powodów odmowy.
- **Fix**: Blokować zawsze zapewnienia o odwołaniu, zmianie jazdy i dopisaniu do prośby. Po nieudanym zapisie drugiej jazdy cofać prawo do słowa „zapisana”. Po zapisanej prośbie przepuszczać czas przeszły („przekazałam”), a blokować obietnicę „przekażę”.
  - Strength: zasada „żadnej obietnicy bez zapisu” przestaje zależeć od modelu.
  - Tradeoff: kolejne wzorce zdań do utrzymania.
  - Confidence: HIGH dla jazdy, MEDIUM dla drugiej prośby.
  - Blind spot: rzadkie odmiany zdań, których nie ma w testach.
- **Decision**: FIXED. Wszystkie trzy przypadki są blokowane, a zamiast nich pada prawdziwe zdanie albo pytanie. Zostaje znane ograniczenie: „przekazałam też sprawę opon” w czasie przeszłym nadal przejdzie po wcześniejszej zapisanej prośbie.

### F8 — Agent może przeczytać na głos polecenie przeznaczone dla modelu

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: voice_agent/booking.py:194
- **Detail**: Znalezione podczas sprawdzania poprawek, istniało przed S-06. Przy drugiej jeździe klient raz usłyszał „Od razu użyj check_drive z tym samym imieniem i numerem telefonu…”. W 24 powtórzonych rozmowach już się to nie zdarzyło. Dane się nie zmieniły i nic się nie zapisało bez zgody.
- **Fix**: Zatrzymywać w blokadzie każde zdanie z nazwą narzędzia i dodać test.
- **Decision**: FIXED. Zdanie z nazwą narzędzia nie pada. Zamiast niego agent pyta „Czy przejść dalej?”, a gdy dane czekają na zgodę, powtarza pytanie o nią.

### F3 — Numer telefonu zapisany inaczej może trafić do opisu sprawy

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: voice_agent/contact.py:78
- **Detail**: Program odrzuca opis sprawy z numerem „500 100 200”, ale przyjmuje „500.100.200” i numer słowami. Opis widać na liście w panelu bez rozwijania. W rozmowach model nigdy nie wpisał tam numeru.
- **Fix**: Odrzucać dziewięć cyfr z dowolnymi znakami przestankowymi oraz ciąg liczebników po słowie „telefon”, „tel.” lub „numer”.
- **Decision**: FIXED. Numer z kropkami i numer słowami po „telefon” lub „numer” są odrzucane.

### F4 — README mówi, że zmiana jazdy jest możliwa tylko w salonie

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Pattern Consistency
- **Location**: README.md:56
- **Detail**: Agent proponuje teraz przekazanie prośby pracownikowi. README nie opisuje próśb o kontakt ani tego, kiedy znikają.
- **Fix**: Poprawić to zdanie i dodać krótki opis próśb o kontakt.
- **Decision**: FIXED. README opisuje prośby o kontakt i poprawnie mówi o zmianie jazdy.

### F5 — Dwa niezrozumienia podczas czekania na zgodę

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: voice_agent/agent.py:305
- **Detail**: Gdy podsumowanie czeka na „tak”, a agent drugi raz nie zrozumie klienta, proponuje kontakt zamiast powtórzyć pytanie o zgodę. Nic złego się nie zapisze, ale klient traci wątek.
- **Fix**: W tym jednym przypadku powtórzyć pytanie o zgodę.
- **Decision**: FIXED. Agent powtarza pytanie o zgodę.

### F6 — Pytanie zastępcze może się zdublować

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: voice_agent/term_guard.py:186
- **Detail**: Gdyby na prośbę o człowieka agent zaczął od „Dobrze, przekażę prośbę”, blokada wstawi pytanie „Czy przekazać?”, a zaraz po nim padnie pytanie o imię. W 12 próbach nie zdarzyło się to ani razu.
- **Fix**: Nie zmieniać. Obserwować w rozmowach głosowych.
- **Decision**: SKIPPED. Użytkownik zgodził się na obserwowanie.

### F7 — Mniej typowa zgoda wymaga powtórzenia

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: voice_agent/consent.py:83
- **Detail**: „No tak, niech będzie” lub „Tak, niech ktoś zadzwoni” nie liczy się jako zgoda, więc agent pyta drugi raz. To bezpieczna strona pomyłki.
- **Fix**: Nie zmieniać przed rozmowami głosowymi. Rozszerzyć, jeśli klienci naprawdę tak odpowiadają.
- **Decision**: SKIPPED. Użytkownik zgodził się na obserwowanie.
