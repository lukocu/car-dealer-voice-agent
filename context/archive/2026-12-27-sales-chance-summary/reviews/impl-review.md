<!-- IMPL-REVIEW-REPORT -->

# Implementation Review: Ocena szansy na sprzedaż

- **Plan**: context/changes/sales-chance-summary/plan.md
- **Scope**: Full plan
- **Reviewed phases**: 1, 2, 3
- **Date**: 2026-12-27
- **Verdict**: APPROVED
- **Findings**: 0 critical, 2 warnings, 4 observations

Przegląd wykonał ten sam agent, który pisał kod, bez osobnych agentów przeglądu. Zakres: commity od c59162f do 84cd777.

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

- Testy szybkie (920) i z bazą (282): wszystkie przechodzą. `ruff check` i `ruff format --check`: bez uwag.
- Strona: `npm run check` i 225 testów w przeglądarce, wszystkie przechodzą.
- Pełny pomiar trafności nie był powtarzany w przeglądzie. Ostatni wynik na tym samym kodzie: 105 z 105 ocen i co najmniej 103 ze 105 powodów w każdym z trzech przebiegów.
- 18 nowych zmyślonych rozmów z prawdziwym modelem, razem 100 ocen. Pierwsze 8 rozmów po 5 razy: wszystkie oceny zgodne, polecenia ukryte w rozmowie nie działają, zdrowie i dochody klienta nie trafiają do zdań. Pozostałe 10 po 6 razy pokazało F1 i F2.
- Oceny wymagają zalogowania, a lista nie zawiera zdań o kliencie. Zapytania do bazy mają parametry, migracja tylko dodaje tabelę.
- Zasady odpowiedzi AI są w osobnym `app/rating_model.py` zamiast w `app/rating.py`. Dzięki temu panel nie ładuje bibliotek AI. To nieszkodliwa różnica względem planu.
- Numer telefonu wypowiedziany słowami trafia do Google bez ukrycia. README mówi wprost, że ukrywane są tylko cyfry.
- Kroki ręczne 3.7 i 3.8 czekają na rozmowę głosową. W planie nie są odhaczone.

## Findings

### F1 — Rozmowa z budżetem podanym potocznie nigdy nie dostaje oceny

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — warto chwilę pomyśleć, bo kontrola kwot chroni przed zmyśloną ceną
- **Dimension**: Safety & Quality
- **Location**: app/rating_model.py:174
- **Detail**: Kontrola uznaje poprawną kwotę za zmyśloną, gdy klient powie „do osiemdziesięciu”, „do pięćdziesiątki”, „mam sto dwadzieścia”, „rata do 800” albo „półtora tysiąca”. W próbie odrzuciła 30 z 30 takich ocen. Kolejne próby dają to samo, więc po piątej rozmowa zostaje na stałe z napisem „nie udało się jeszcze ocenić”. „Do 80” i „40-50 tysięcy” działają. Wszystkie dotychczasowe prawdziwe rozmowy mają oceny.
- **Fix**: Rozpoznawać kwoty mówione bez słowa „tysięcy”, formy typu „pięćdziesiątka” i „półtora” oraz samą liczbę jako ratę. Dodać te zdania do testów i pomiaru.
  - Strength: usuwa przyczynę, a zmyślone kwoty nadal są odrzucane.
  - Tradeoff: więcej liczb z rozmowy uchodzi za znane kwoty.
  - Confidence: HIGH, błąd powtarza się za każdym razem.
  - Blind spot: jak rozpoznawanie mowy zapisze te słowa na żywo.
- **Decision**: FIXED

### F2 — Awaria kalendarza wygląda w panelu jak decyzja klienta

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: app/rating_model.py:55
- **Detail**: Klient chciał jazdy, ale zapis lub kalendarz nie zadziałał. W 17 próbach powód był inny niż awaria 11 razy: „Brak pasującego terminu” 6 razy, „Nie podano powodu” 3 razy i „Rozmowa się urwała” 2 razy. Ocena „Gorący” była zawsze poprawna, ale pracownik może nie zauważyć, że zawiódł system.
- **Fix**: Dopisać do instrukcji, że nieudany zapis lub kalendarz to „Inny powód” ze zdaniem o problemie technicznym. Dodać takie rozmowy do pomiaru.
- **Decision**: FIXED

### F3 — Wyłącznik działa tylko z wartością 0

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: voice_agent/config.py:74
- **Detail**: Wpis `false`, `nie` lub `off` w `RATE_CONVERSATIONS` zostawia ocenianie włączone, więc rozmowy dalej trafiają do Google bez ostrzeżenia. README podaje poprawną wartość.
- **Fix**: Włączać tylko przy pustym wpisie lub `1`. Każda inna wartość wyłącza ocenianie.
- **Decision**: FIXED

### F4 — Imię może trafić do zdania oceny

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: app/rating_model.py:163, app/rating_model.py:62
- **Detail**: Kontrola nie rozpoznaje części odmian, np. Ewa i „Ewy”, Marek i „Marka”, Paweł i „Pawła”. Imion osób trzecich nie sprawdza wcale: raz na 5 prób AI napisała „z mężem Bogumiłem”. W jednej próbie napisała też „Klientka”, zgadując płeć. Zdania widzi tylko zalogowany pracownik, który i tak ma przed sobą zapis rozmowy.
- **Fix**: Rozpoznawać te odmiany. W instrukcji zakazać też imion bliskich i kazać zawsze pisać „klient”.
- **Decision**: FIXED

### F5 — Zużycia AI nie widać w dzienniku serwera

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Plan Adherence
- **Location**: app/rater.py:69
- **Detail**: Plan przewiduje liczbę tokenów w logu. Kod ją zapisuje, ale na poziomie, którego serwer domyślnie nie pokazuje. Test tego nie wykrył, bo sam włącza ten poziom.
- **Fix**: Włączyć pokazywanie tych wpisów dla samego oceniania.
- **Decision**: FIXED

### F6 — Zwykła liczba z rozmowy może uchodzić za kwotę

- **Severity**: 👀 OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: app/rating_model.py:174
- **Detail**: Gdy klient powie „150 koni”, kontrola przepuści też zdanie „budżet 150 000 zł”. To cena za rozumienie „do 80” jako 80 tysięcy. AI nie pomyliła tak liczb ani razu, także w 6 próbach z mocą, rocznikiem i przebiegiem.
- **Fix**: Nie zmieniać. Obserwować.
- **Decision**: SKIPPED (użytkownik zgodził się obserwować)

## Po poprawkach

- Testy szybkie (949) i z bazą (283), `ruff check` i `ruff format --check`: przechodzą. `npm run check` i 225 testów strony też, a kod strony się nie zmienił.
- Pomiar z prawdziwym modelem ma teraz 43 rozmowy, w tym 8 nowych dla F1, F2 i F4. Trzy przebiegi końcowej wersji: 386 z 387 ocen i 382 z 387 powodów zgodnych, żadnej zamiany gorącego z zimnym, żadnej odrzuconej odpowiedzi. Koszt bez zmian: około 0,0006 USD za ocenę.
- Najczęściej myli się powód przy rozmowie urwanej po podaniu budżetu („Nie podano powodu” zamiast „Rozmowa się urwała”, 3 z 9) i przy kliencie, który może tylko w niedzielę („Inny powód” zamiast „Brak pasującego terminu”, 2 z 9). Zdanie z wyjaśnieniem w drugim przypadku jest prawidłowe.
- Pierwsza wersja poprawki F2 pogorszyła rozpoznawanie klientów, którzy rezygnują z zakupu, a jedna z następnych raz oceniła klienta po awarii jako zimnego. Obie rzeczy wykrył pomiar i są poprawione.
- Test ponawiania oceny kończył się czasem przed wpisem do dziennika. Teraz czeka na ten wpis.
- Rozmowa głosowa na żywo (3.7 i 3.8) nadal czeka.
