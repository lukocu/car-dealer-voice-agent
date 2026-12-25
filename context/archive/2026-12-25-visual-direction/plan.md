# Kierunek wyglądu ekranu rozmowy i karty auta: plan wdrożenia

## Overview

Wybieramy wygląd ekranu rozmowy i karty auta, zanim powstanie prawdziwa aplikacja. Budujemy dwie klikalne makiety w stylu „jasny premium”, użytkownik wybiera jedną, a wynik spisujemy w krótkich zasadach dla S-01.

## Current State Analysis

- Projekt ma backend i agenta głosowego (`app/`, `voice_agent/`), nie ma żadnego ekranu.
- Inspiracje i 12 zasad są w `context/changes/visual-direction/research.md`.
- Dane 50 aut leżą w `D:\Repos\car-sale-ads\salon\cars_50.csv`. Nie mają zdjęć.
- Projekt nie jest repozytorium git, więc Progress pozostanie bez identyfikatorów commitów, dopóki użytkownik go nie założy.

## Desired End State

W folderze `design/` jest makieta wybranego ekranu ze wszystkimi stanami, działająca po otwarciu pliku `design/index.html` na komputerze i w widoku telefonu. Obok są tokeny, trzy podpisane zdjęcia i zasady, z których S-01 zbuduje ekran w React.

### Key Discoveries:

- Otomoto ma już układ z asystentem obok listy aut, ale tylko pisany (`research.md`, „Asystent AI obok treści”).
- Najlepsze ekrany głosowe pokazują stan słowami i stale informują o AI (`research.md`, „Ekran głosowy”).
- LiveKit ma gotowe, dające się przestylować elementy do React ([Agents UI](https://docs.livekit.io/frontends/agents-ui/)), dlatego makieta ustala wygląd, a nie kod połączenia.

## What We're NOT Doing

- React, połączenie z agentem, mikrofon i prawdziwy dźwięk (S-01)
- zdjęcia dla wszystkich 50 aut (S-01)
- umawianie jazdy próbnej, panel pracownika i kalendarz (S-04, S-05, S-08)
- logo, nazwa salonu, tryb ciemny i wersje językowe
- kopiowanie do projektu zrzutów i zdjęć z Mobbin lub stron producentów

## Implementation Approach

Zwykły HTML, CSS i JavaScript bez instalowania pakietów. Oba układy korzystają z tych samych tokenów, karty i scenki, więc różni je tylko układ. Do S-01 przechodzą tokeny, zdjęcia i zasady, a kod makiety służy jako wzór.

## Critical Implementation Details

- **User experience spec**: karty pojawiają się w chwili, gdy agent zaczyna o nich mówić, i nie przesuwają tekstu, który klient właśnie czyta.
- **State sequencing**: napis o asystencie AI jest widoczny od pierwszego ekranu, przed zgodą na mikrofon.

## Phase 1: Podstawy

### Overview

Powstają wspólne kolory, czcionka, odstępy, dane i zdjęcia, z których korzystają oba układy.

### Changes Required:

#### 1. Wartości wyglądu

**File**: `design/tokens.css`

**Intent**: Jedno miejsce na kolory, czcionkę, odstępy, zaokrąglenia i cienie, które S-01 przeniesie bez zmian.

**Contract**: Zmienne CSS nazwane według roli (np. `--color-surface`, `--color-text`, `--color-accent`), a nie według barwy. Jasny styl, jeden akcent bez fioletowo-niebieskiego gradientu. Komentarz podaje, z którego wzoru w `research.md` wynika wybór.

#### 2. Czcionka

**File**: `design/fonts/`

**Intent**: Czcionka działa bez internetu i ma wszystkie polskie znaki.

**Contract**: Jedna rodzina na wolnej licencji (np. OFL), pliki `woff2` i tekst licencji w tym samym folderze.

#### 3. Zdjęcia i ich opis

**File**: `design/photos/`, `design/photos.json`

**Intent**: Trzy zdjęcia aut z zachowanym prawem do użycia.

**Contract**: Dla każdego zdjęcia: `file`, `car_id`, `title`, `author`, `license`, `license_url`, `source_url`, `changes`. Tylko licencje pozwalające na użycie komercyjne i przeróbki. Kadr 16:10. Model i generacja zgodne z autem, kolor w miarę możliwości, tablice rejestracyjne i twarze niewidoczne lub zamazane.

#### 4. Dane scenki

**File**: `design/demo-data.js`

**Intent**: Obie makiety pokazują tę samą rozmowę i te same auta.

**Contract**: Zwykły skrypt bez `fetch`, żeby strona działała po dwukrotnym kliknięciu. Prośba: rodzinny SUV na benzynę do 80 tys. zł. Auta z `cars_50.csv`: 95 Nissan Qashqai, 90 Mitsubishi Outlander, 70 Kia Sportage. Wartości przepisane bez zmian.

#### 5. Testy podstaw

**File**: `tests/test_design.py`

**Intent**: Automat pilnuje czytelności i podpisów zdjęć.

**Contract**: Sama biblioteka standardowa i pytest. Kontrast liczony wzorem WCAG dla par tekst i tło: co najmniej 4,5:1, dla dużego tekstu i granic kontrolek 3:1. Sprawdzenie kompletu pól i istnienia plików zdjęć. Oczekiwane dane trzech aut zapisane w teście, bo `cars_50.csv` leży poza projektem.

### Success Criteria:

#### Automated Verification:

- Testy podstaw przechodzą: `uv run pytest tests/test_design.py`
- Wszystkie testy projektu przechodzą: `uv run pytest`
- Kod w Pythonie jest czysty: `uv run ruff check . && uv run ruff format --check .`
- Dane trzech aut zgadzają się z `cars_50.csv` (jednorazowe porównanie skryptem)

#### Manual Verification:

- Użytkownik akceptuje kolory, czcionkę i trzy zdjęcia pokazane na jednej stronie podglądu

**Implementation Note**: po tej fazie i zielonych sprawdzeniach zatrzymaj się i poczekaj na potwierdzenie użytkownika.

---

## Phase 2: Dwa układy

### Overview

Użytkownik ogląda dwie wersje tej samej rozmowy i wybiera jedną.

### Changes Required:

#### 1. Karta auta

**File**: `design/card.css`, `design/card.js`

**Intent**: Jedna karta wspólna dla obu układów, żeby porównywać układ, a nie kartę.

**Contract**: Kolejność: zdjęcie z etykietą „zdjęcie poglądowe”, marka i model, rok i przebieg, paliwo, moc i skrzynia, cena. Autor i licencja z linkiem dostępne na karcie. Główny przycisk „Umów jazdę” jest makietą.

#### 2. Układ A

**File**: `design/layout-a.html`

**Intent**: Auta na pierwszym planie, wzór Otomoto i Porsche Finder.

**Contract**: Komputer: węższy panel rozmowy po lewej, karty po prawej. Telefon: karty i pasek głosu przypięty na dole. Stały napis „Rozmawiasz z asystentem AI”, stan słowami, napisy klienta i agenta, podpisane przyciski mikrofon, napisy, zakończ.

#### 3. Układ B

**File**: `design/layout-b.html`

**Intent**: Głos na pierwszym planie, wzór Google i Meta AI.

**Contract**: Te same dane, karta i przyciski co w A. Duży znak głosu i napisy w centrum, karty pojawiają się pod nim na telefonie i obok na komputerze.

#### 4. Scenka i strona startowa

**File**: `design/demo.js`, `design/index.html`

**Intent**: Rozmowa odgrywa się sama, żeby było widać kolejność i ruch.

**Contract**: Kolejne stany: start, słucha, myśli, mówi i pokazuje karty. Przyciski „Odtwórz” i „Dalej”. Bez mikrofonu, dźwięku i połączeń z internetem. `index.html` prowadzi do A i B. Przy ustawieniu ograniczonego ruchu animacje są wyłączone.

#### 5. Zapis wyboru

**File**: `context/changes/visual-direction/decision.md`

**Intent**: Zostaje ślad, który układ wygrał i dlaczego.

**Contract**: Wybrany układ, powód, uwagi użytkownika i elementy przejęte z drugiej wersji.

### Success Criteria:

#### Automated Verification:

- Testy projektu przechodzą: `uv run pytest`
- Obie strony mają napis o AI, trzy karty i podpis każdego zdjęcia (test w przeglądarce)
- Przy szerokości 390 i 1440 pikseli nic nie wychodzi poza ekran w poziomie
- Scenka przechodzi do końca bez błędów w konsoli i bez połączeń z internetem

#### Manual Verification:

- Użytkownik ogląda A i B na komputerze i w widoku telefonu
- Użytkownik wybiera jeden układ, a wybór jest zapisany w `decision.md`

**Implementation Note**: po tej fazie i zielonych sprawdzeniach zatrzymaj się i poczekaj na potwierdzenie użytkownika.

---

## Phase 3: Dopracowanie i zasady

### Overview

Wybrany układ dostaje wszystkie stany i krótkie zasady, według których S-01 zbuduje prawdziwy ekran.

### Changes Required:

#### 1. Wszystkie stany

**File**: wybrany design/layout-*.html, `design/demo.js`, `design/card.css`

**Intent**: S-01 nie musi wymyślać, jak wygląda sytuacja nietypowa.

**Contract**: Stany ekranu: start z trzema przykładami wypowiedzi, łączenie, słucha, myśli, mówi, brak zgody na mikrofon, błąd połączenia, koniec. Stany karty: zwykła, wskazana, zaznaczona klawiaturą, wczytywana, bez zdjęcia. Przełącznik stanów widoczny tylko w makiecie.

#### 2. Dostępność

**File**: te same pliki

**Intent**: Ekran da się obsłużyć klawiaturą i odczytać czytnikiem.

**Contract**: Widoczne zaznaczenie, kolejność klawisza Tab zgodna z ekranem, zmiana stanu ogłaszana przez `aria-live="polite"`, pola dotyku co najmniej 44 na 44 piksele. Kolor nigdy nie jest jedyną informacją.

#### 3. Zasady dla S-01

**File**: `design/README.md`

**Intent**: Krótki opis do przeniesienia do React.

**Contract**: Do około 80 linii: styl, tokeny, karta, układ na telefon i komputer, tabela stanów z tekstami, ruch, zdjęcia i licencje, czego nie robić. Link do `research.md` i `decision.md`.

#### 4. Porządek

**File**: `design/index.html`

**Intent**: Wiadomo, która wersja obowiązuje.

**Contract**: Strona startowa wskazuje wybrany układ, a drugi oznacza jako odrzucony. Pliku odrzuconego nie usuwamy.

### Success Criteria:

#### Automated Verification:

- Testy projektu przechodzą: `uv run pytest`
- Każdy stan z listy otwiera się bez błędów w konsoli i bez wychodzenia poza ekran przy 390 i 1440 pikselach
- Wszystkie przyciski są osiągalne klawiszem Tab i mają nazwę
- `design/README.md` opisuje każdy stan obecny w makiecie

#### Manual Verification:

- Użytkownik akceptuje wszystkie stany wybranego ekranu
- Użytkownik potwierdza, że zasady w `design/README.md` oddają oczekiwany styl

**Implementation Note**: po tej fazie i zielonych sprawdzeniach zatrzymaj się i poczekaj na potwierdzenie użytkownika.

---

## Testing Strategy

### Unit Tests:

- kontrast par kolorów, komplet podpisów zdjęć, dane trzech aut

### Integration Tests:

- sprawdzenie w przeglądarce obu szerokości, wszystkich stanów, konsoli i klawiatury

### Manual Testing Steps:

1. Otwórz `design/index.html` i odtwórz scenkę w układzie A i B.
2. Zwęź okno do szerokości telefonu i powtórz.
3. W wybranym układzie przejdź przez wszystkie stany.
4. Otwórz podpis zdjęcia i sprawdź autora oraz licencję.

## References

- Inspiracje: `context/changes/visual-direction/research.md`
- Wymagania: `context/foundation/prd.md` (FR-003, wymagania dotyczące telefonu i komputera)
- Roadmapa: `context/foundation/roadmap.md` (F-02)

## Progress

> Convention: `- [ ]` pending, `- [x]` done. Append ` — <commit sha>` when a step lands. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: Podstawy

#### Automated

- [x] 1.1 Testy podstaw przechodzą: `uv run pytest tests/test_design.py`
- [x] 1.2 Wszystkie testy projektu przechodzą: `uv run pytest`
- [x] 1.3 Kod w Pythonie jest czysty: `uv run ruff check . && uv run ruff format --check .`
- [x] 1.4 Dane trzech aut zgadzają się z `cars_50.csv` (jednorazowe porównanie skryptem)

#### Manual

- [x] 1.5 Użytkownik akceptuje kolory, czcionkę i trzy zdjęcia pokazane na jednej stronie podglądu

### Phase 2: Dwa układy

#### Automated

- [x] 2.1 Testy projektu przechodzą: `uv run pytest`
- [x] 2.2 Obie strony mają napis o AI, trzy karty i podpis każdego zdjęcia (test w przeglądarce)
- [x] 2.3 Przy szerokości 390 i 1440 pikseli nic nie wychodzi poza ekran w poziomie
- [x] 2.4 Scenka przechodzi do końca bez błędów w konsoli i bez połączeń z internetem

#### Manual

- [x] 2.5 Użytkownik ogląda A i B na komputerze i w widoku telefonu
- [x] 2.6 Użytkownik wybiera jeden układ, a wybór jest zapisany w `decision.md`

### Phase 3: Dopracowanie i zasady

#### Automated

- [x] 3.1 Testy projektu przechodzą: `uv run pytest`
- [x] 3.2 Każdy stan z listy otwiera się bez błędów w konsoli i bez wychodzenia poza ekran przy 390 i 1440 pikselach
- [x] 3.3 Wszystkie przyciski są osiągalne klawiszem Tab i mają nazwę
- [x] 3.4 `design/README.md` opisuje każdy stan obecny w makiecie

#### Manual

- [x] 3.5 Użytkownik akceptuje wszystkie stany wybranego ekranu
- [x] 3.6 Użytkownik potwierdza, że zasady w `design/README.md` oddają oczekiwany styl
