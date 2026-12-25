<!-- IMPL-REVIEW-REPORT -->

# Implementation Review: Kierunek wyglądu ekranu rozmowy i karty auta

- **Plan**: context/changes/visual-direction/plan.md
- **Scope**: Full plan
- **Reviewed phases**: 1, 2, 3
- **Date**: 2026-12-25
- **Verdict**: APPROVED
- **Findings**: 0 critical, 3 warnings, 5 observations

Przegląd wykonał ten sam agent, który budował makiety, bez osobnych agentów przeglądu. Projekt nie ma git, więc zakres zmian ustalono z plików wymienionych w planie i z zawartości folderów, a nie z historii.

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

- `pytest`: 195 testów przechodzi. `ruff check` i `ruff format --check`: bez uwag.
- Przeglądarka, 12 stanów przy 1440x900 i 390x844: nic nie wychodzi poza ekran, każdy przycisk jest osiągalny klawiszem Tab i ma nazwę, brak błędów w konsoli i połączeń z internetem.
- Dodatkowo, poza planem: telefon poziomo (844x390), powiększenie strony 200% (720x450), większy tekst (150%), niski laptop (1366x650) i długa wypowiedź asystenta.
- Dane trzech aut zgadzają się z `cars_50.csv`.
- Dodatki poza planem, nieszkodliwe: stan `muted`, wspólny plik `design/screen.css` i strona `design/preview.html`.
- Nie sprawdzono: prawdziwy telefon i prawdziwy czytnik ekranu.

## Po poprawkach

- `pytest`: 198 testów przechodzi, `ruff` bez uwag.
- Przeglądarka: 12 stanów w siedmiu rozmiarach ekranu, w tym telefon poziomo 667x375, 844x390 i 932x430. Nic nie wychodzi poza ekran, przyciski mają co najmniej 44x44.
- Obrót telefonu w trakcie rozmowy zachowuje karty i napisy. Wypowiadane słowo było widoczne przez całą scenkę.
- Przy okazji poprawiono przewijanie do karty, które zatrzymywało się 16 pikseli za nisko.

## Findings

### F1 — Na telefonie trzymanym poziomo nie widać aut

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — prawdziwy wybór, warto się zatrzymać
- **Dimension**: Safety & Quality
- **Location**: design/layout-a.html:42, design/layout-a.html:66
- **Detail**: Układ zależy tylko od szerokości. Przy 844x390 pasek rozmowy zajmuje 264 z 390 pikseli, a na karty zostaje 16. Przy powiększeniu strony 200% (720x450) zostają 64. Plan wymagał tylko 390 i 1440, a PRD wymaga działania kart na telefonie. Pasek makiety zabiera 52 piksele, ale bez niego kart też prawie nie widać.
- **Fix**: Na niskim i szerokim ekranie użyć układu z komputera w ciaśniejszej wersji: rozmowa po lewej, auta po prawej. Dopisać regułę do README.
  - Strength: Korzysta z gotowego układu, nie tworzy trzeciego.
  - Tradeoff: Jeszcze jeden warunek w stylach i kolejności klawisza Tab.
  - Confidence: MEDIUM — trzeba sprawdzić, czy panel rozmowy zmieści się przy 390 pikselach wysokości.
  - Blind spot: Prawdziwy telefon z paskami przeglądarki ma jeszcze mniej miejsca.
- **Decision**: FIXED. Telefon w poziomie (szerokość od 600, wysokość do 500 pikseli) ma ciaśniejszy układ z komputera. Przy 844x390 widać dwa auta z ceną i przyciskiem.

### F2 — Karta nie podaje koloru, a dwa zdjęcia mają inny kolor niż auto

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: design/card.js:91
- **Detail**: Asystent mówi „czarna Kia” i „czarny Mitsubishi”, a zdjęcia pokazują srebrną Kię i brązowe Mitsubishi. Kolor jest w danych, ale nie ma go na karcie, więc klient nie wie, co jest prawdą. Podpis „zdjęcie poglądowe” tego nie wyjaśnia. Plan nie wymienił koloru w kolejności danych. Przy 50 autach takich przypadków będzie więcej.
- **Fix**: Dopisać kolor na karcie obok roku i przebiegu oraz w README.
- **Decision**: FIXED. Kolor jest na karcie i w README, pilnuje tego test.

### F3 — Na telefonie początek długiej wypowiedzi znika, zanim padnie

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Safety & Quality
- **Location**: design/demo.js:98
- **Detail**: Napisy od razu przewijają się na koniec, a słowa pojawiają się po kolei. Przy próbnej wypowiedzi z kilku zdań, przy szerokości 390, pole napisów było puste, gdy asystent mówił pierwsze słowa. Wypowiedzi w scence są krótkie, więc tego nie widać.
- **Fix**: Przewijać napisy do właśnie wypowiadanego słowa, dodać długą wypowiedź do sprawdzenia i zapisać regułę w README.
- **Decision**: FIXED. Napisy idą za wypowiadanym słowem, a ręczne przewinięcie je wstrzymuje. Scenka ma teraz dłuższą wypowiedź.

### F4 — Zasady nie mówią, co z kartami po kolejnym wyszukiwaniu

- **Severity**: 👁️ OBSERVATION
- **Impact**: 🔎 MEDIUM — prawdziwy wybór, warto się zatrzymać
- **Dimension**: Plan Adherence
- **Location**: design/README.md:23, design/demo.js:127
- **Detail**: Scenka zawsze dokłada kartę na końcu. README nie opisuje, co się dzieje, gdy klient zmieni wymagania albo asystent wróci do auta, które już jest na ekranie. S-01 trafi na to w pierwszej zwykłej rozmowie.
- **Fix**: Dopisać do README: nowe wyszukiwanie zastępuje karty, a powrót do auta przenosi ramkę na istniejącą kartę.
  - Strength: Na ekranie są tylko auta, o których jest rozmowa.
  - Tradeoff: Klient traci z oczu wcześniejsze propozycje, zostają tylko w napisach.
  - Confidence: MEDIUM — zgodne z zasadą 2-3 aut z PRD, ale niesprawdzone z klientami.
  - Blind spot: Porównywanie aut z dwóch wyszukiwań.
- **Decision**: FIXED. Reguła jest w README. Scenka nie dokłada drugiej karty tego samego auta.

### F5 — Czytnik ekranu może mówić równocześnie z asystentem

- **Severity**: 👁️ OBSERVATION
- **Impact**: 🔎 MEDIUM — prawdziwy wybór, warto się zatrzymać
- **Dimension**: Safety & Quality
- **Location**: design/README.md:64
- **Detail**: Zgodnie z planem ogłaszana jest każda zmiana stanu, także „Mówię” i „Słucham” przy każdej wypowiedzi. W prawdziwej rozmowie taki komunikat może zagłuszyć asystenta albo trafić do mikrofonu. To ryzyko samego planu, niesprawdzone, bo makieta nie ma dźwięku.
- **Fix**: Zapisać w README, że S-01 sprawdza to z prawdziwym czytnikiem ekranu i w razie kłopotu ogłasza tylko łączenie, wyłączony mikrofon, problemy i koniec.
  - Strength: Decyzja zapada na prawdziwym dźwięku, a nie na domysłach.
  - Tradeoff: Jedno sprawdzenie więcej w S-01.
  - Confidence: MEDIUM — ryzyko wynika z działania czytników, nie z próby.
  - Blind spot: Zachowanie na słuchawkach i na głośniku może być różne.
- **Decision**: FIXED. Sprawdzenie z czytnikiem ekranu zapisane w README jako zadanie S-01.

### F6 — Kilku używanych wartości nie ma w tokens.css

- **Severity**: 👁️ OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Pattern Consistency
- **Location**: design/layout-a.html, design/screen.css:409, design/README.md
- **Detail**: README zabrania S-01 wpisywać rozmiary poza `tokens.css`, a makieta sama używa rozmiaru 2,25 rem w trzech miejscach, 1,125 rem na karcie i wpisanych odstępów liter.
- **Fix**: Dodać brakujące rozmiary i odstępy liter do `tokens.css` i użyć ich w makiecie.
- **Decision**: FIXED. Rozmiary i odstępy liter są w `tokens.css`, pilnuje tego test.

### F7 — Strona z kolorami zapowiada układ, który już powstał

- **Severity**: 👁️ OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Pattern Consistency
- **Location**: design/preview.html:46
- **Detail**: Zostało zdanie „Układ ekranu rozmowy powstanie w następnym kroku”.
- **Fix**: Usunąć zdanie i dodać link do przeglądu.
- **Decision**: FIXED. Zdanie zastąpił link do ekranu rozmowy.

### F8 — Sprawdzeń w przeglądarce nie da się powtórzyć jednym poleceniem

- **Severity**: 👁️ OBSERVATION
- **Impact**: 🏃 LOW — szybka decyzja, poprawka jest oczywista
- **Dimension**: Success Criteria
- **Location**: tests/test_design.py
- **Detail**: Testy w projekcie czytają pliki, ale nie otwierają strony. Wychodzenie poza ekran, klawisz Tab i błędy sprawdzały jednorazowe skrypty, których nie ma w projekcie.
- **Fix**: Nie dodawać ich do makiety. Zapisać w README, że S-01 ma mieć stałe testy w przeglądarce dla prawdziwego ekranu, z telefonem poziomo i długą wypowiedzią.
- **Decision**: FIXED. Wymaganie stałych testów w przeglądarce zapisane w README dla S-01.
