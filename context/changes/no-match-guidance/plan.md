# Rozmowa, gdy żadne auto nie pasuje Implementation Plan

## Overview

Gdy żadne auto nie spełnia wymagań, klient słyszy to wprost i dostaje najwyżej dwie propozycje prawdziwych aut z informacją, czym się różnią od tego, czego szukał. Które wymaganie przeszkadza, ustala program, a nie model. To element S-03 z roadmapy (US-02, FR-002).

## Current State Analysis

- `Offer.search` (`app/cars.py`) zwraca auta w budżecie i jedno do 5% droższe. Przy pustym wyniku nie mówi, dlaczego jest pusty.
- `search_cars` (`voice_agent/agent.py`) daje wtedy wskazówkę „Nic nie pasuje. Powiedz to wprost i poproś o zmianę wymagań.”. Model sam zgaduje, co zmienić.
- Próba z 2026-12-26 (6 rozmów po 2 przebiegi): agent zawsze uczciwie mówił o braku, ale przy „SUV, diesel, automat, 4x4, do 50 tysięcy” radził zmienić paliwo, co nic nie daje. Po „nic nie zmieniam” pytał dalej o zmiany. Raz zdanie o braku auta zastąpiła blokada cen: „Dokładne ceny są na kartach”.
- `probe/check_dialogs.py` ma jedną rozmowę bez żadnego pasującego auta i jedną z autem trochę droższym.

## Desired End State

Na prośbę „SUV, diesel, automat, 4x4, do 50 tysięcy” agent mówi, że takiego auta nie ma, i podaje Peugeota 3008 za 47 900 zł bez napędu 4x4 oraz Forda Kugę za 57 000 zł z tym napędem. Oba auta mają karty. Klient wybiera jedno, zmienia wymagania albo odmawia, a wtedy agent przyjmuje to bez nacisku. Każda propozycja naprawdę istnieje i różni się dokładnie tym, co mówi agent.

### Key Discoveries:

- Warunki wyszukiwania powstają w jednym miejscu w `Offer.search`. Te same warunki mogą posłużyć do sprawdzenia, których wymagań nie spełnia dane auto, więc nie trzeba drugiej wersji reguł.
- Oferta ma 50 aut, więc jedno dodatkowe zapytanie o wszystkie dostępne auta jest tanie. Potrzebne jest tylko przy pustym wyniku.
- `_show_cards` (`voice_agent/agent.py`) zapamiętuje pokazane auta, więc po nim działają bez zmian `show_car`, przycisk na karcie i umawianie jazdy.
- Blokada cen przepuszcza cenę auta nazwanego w tym samym zdaniu, dlatego każda propozycja musi być osobnym zdaniem z nazwą.
- Auto do 5% ponad budżet jest zarazem najtańszym autem ponad budżet. Przy pustym wyniku to ten sam kandydat, więc nie potrzebuje osobnej ścieżki.

## What We're NOT Doing

- Prośby o kontakt z pracownikiem i obiecywania kontaktu (S-06).
- Zapisywania, czego klient szukał, i powiadomień o nowych autach.
- Zmian wyglądu strony i kart, w tym oznaczenia „podobne auto”.
- Zmian, gdy choć jedno auto pasuje w budżecie. Wzmianka o trochę droższym działa tam jak dotąd.
- Modeli spoza listy, np. Toyoty Corolli. Agent już mówi, że ich nie ma, i proponuje podobne.
- Przepowiadania, z czego klient chętniej zrezygnuje. Kolejność jest stała.

## Implementation Approach

Przy pustym wyniku program sprawdza dla każdego dostępnego auta, których wymagań ono nie spełnia, i według stałych reguł wybiera najbliższe. Narzędzie podaje modelowi gotowe auta i gotowy opis różnicy, a model tylko układa z nich zdania.

### Reguły wyboru najbliższych aut

| Sytuacja | Zasada |
|---|---|
| Kiedy | Tylko gdy żadne auto nie mieści się w wymaganiach i budżecie. |
| Ile | Najwyżej dwa różne auta. |
| Pierwsza propozycja | Auto w budżecie, które nie spełnia jednego wymagania. Kolejność rezygnacji: najniższa cena, kolor, wyposażenie, rocznik, przebieg, moc, napęd, skrzynia, paliwo, nadwozie. |
| Druga propozycja | Najtańsze auto spełniające całą resztę, ale droższe niż budżet. Auto droższe o ponad połowę budżetu tylko wtedy, gdy nie ma innej propozycji. |
| Brak budżetu w wymaganiach albo brak auta droższego | Druga propozycja to następna rezygnacja z tej samej kolejności, z innym autem. |
| Które auto przy danej rezygnacji | Najbliższe wymaganiu: najnowsze, z najmniejszym przebiegiem, najmocniejsze, najdroższe poniżej dolnej ceny, z najmniejszym brakiem wyposażenia. W pozostałych przypadkach najtańsze. |
| Marka lub model | Rezygnacja z nich dopiero wtedy, gdy żadna inna jedna zmiana nie pomaga. „Superb do 60 tysięcy” daje tylko Superba za 82 900 zł. |
| Jedna zmiana nie wystarcza | Jedno auto z najmniejszą liczbą niespełnionych wymagań. Przy remisie najpierw marka i model klienta, potem auto droższe najwyżej o połowę budżetu, bo spełnia więcej życzeń, potem auto w budżecie, na końcu dużo droższe. W każdej grupie najtańsze. |
| „Pokaż inne” | Pomija propozycje już pokazane przy tych wymaganiach. Gdy nic nie zostaje, agent mówi, że to wszystkie podobne auta, i pyta, co jest najważniejsze. |
| Różnica | Gotowy tekst od programu, np. „napęd przedni zamiast 4x4”, „cena powyżej budżetu”, „bez wyposażenia: hak”. |

### Reguły rozmowy

| Sytuacja | Zasada |
|---|---|
| Początek | Najpierw jedno krótkie zdanie, że takiego auta nie ma. Bez wyliczania wszystkich wymagań. |
| Propozycje | O każdym aucie osobne zdanie z nazwą, ceną i różnicą. Na końcu jedno pytanie, np. „Co Państwu bardziej pasuje?”. |
| Klient z czegoś rezygnuje | Nowe szukanie z kompletem pozostałych wymagań, tak jak dotąd. |
| Klient pyta, z czego zrezygnować | Odpowiedź tylko na podstawie podanych propozycji. |
| Klient niczego nie zmienia | „Rozumiem, teraz nie ma takiego auta. Czy mogę pomóc w czymś innym?” Bez kolejnych propozycji i bez obietnicy kontaktu. |

## Phase 1: Szukanie najbliższych aut

### Overview

Wyszukiwanie zwraca przy pustym wyniku najbliższe auta razem z listą niespełnionych wymagań.

### Changes Required:

#### 1. Najbliższe auta

**File**: `app/cars.py`

**Intent**: Dodać wybór najbliższych aut według tabeli reguł. Warunki wymagań mają powstawać raz i służyć zarówno do szukania, jak i do sprawdzania, czego auto nie spełnia.

**Contract**: `SearchResult` dostaje pole `nearest` (domyślnie puste): krotka par auto i nazwy niespełnionych pól `SearchCriteria`. Niepuste tylko przy `total == 0`. Wtedy `over_budget` jest puste, bo to auto jest już w `nearest`. `exclude_ids` działa także na `nearest`. Zapytanie o najbliższe auta idzie tym samym połączeniem i tylko przy pustym wyniku.

#### 2. Podgląd w terminalu

**File**: `app/cars.py`

**Intent**: Pokazać najbliższe auta w `python -m app.cars`, żeby reguły dało się ocenić na prawdziwej ofercie bez rozmowy.

**Contract**: `EXAMPLES` dostaje przykłady bez dopasowania, a `print_result` wiersze z różnicą.

#### 3. Testy wyboru

**File**: `tests/test_cars.py`

**Intent**: Sprawdzić każdą regułę na małej ofercie, a na wielu zestawach wymagań porównać wynik z niezależnym obliczeniem w Pythonie.

**Contract**: Test wielu zestawów działa na przykładowej ofercie i na pełnej, jeśli jest na dysku, tak jak obecny test `not_empty`.

### Success Criteria:

#### Automated Verification:

- Testy reguł wyboru przechodzą na bazie: `uv run pytest tests/test_cars.py`
- Na wielu zestawach wymagań każda propozycja jest dostępna i nie spełnia dokładnie podanych wymagań, także na pełnej ofercie
- Próba celowego zepsucia kolejności, budżetu i pomijania pokazanych aut zapala testy
- Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`

#### Manual Verification:

- Propozycje w `uv run python -m app.cars` mają sens dla sprzedawcy

**Implementation Note**: Po tej części pokaż użytkownikowi propozycje dla kilku próśb i poczekaj na zgodę.

---

## Phase 2: Rozmowa o tym, z czego zrezygnować

### Overview

Agent mówi o najbliższych autach, pokazuje ich karty i przyjmuje odmowę. Zachowanie sprawdzają pisane rozmowy z prawdziwym modelem.

### Changes Required:

#### 1. Wynik narzędzia

**File**: `voice_agent/agent.py`

**Intent**: Przekazać modelowi najbliższe auta z gotową różnicą i wskazówką zamiast ogólnej prośby o zmianę wymagań.

**Contract**: Odpowiedź `search_cars` dostaje pole `najbliższe` z opisem auta i polem `różnica`. Karty idą w kolejności mówienia. Auta trafiają do pokazanych, żeby „pokaż inne” ich nie powtórzyło. Przy pustym wyniku nie ma pola `trochę_droższe`.

#### 2. Zasady rozmowy

**File**: `voice_agent/prompt.py`

**Intent**: Dopisać reguły rozmowy z tabeli, w tym odmowę i zakaz podpowiadania zmian spoza wyniku.

**Contract**: Krótka część „Gdy nic nie pasuje” w `INSTRUCTIONS`.

#### 3. Zdanie o braku auta zatrzymane przez blokadę cen

**File**: `voice_agent/price_guard.py`

**Intent**: Znaleźć przyczynę zastąpienia zdania o braku auta zdaniem „Dokładne ceny są na kartach” i ją usunąć, bez osłabiania blokady zmyślonych cen.

**Contract**: Zdanie powtarzające wyłącznie kwotę klienta przechodzi, a cena spoza oferty nadal nie. Jeśli przyczyna leży w treści od modelu, poprawka trafia do instrukcji zamiast do blokady.

#### 4. Testy i pisane rozmowy

**File**: `tests/test_agent.py`, `probe/check_dialogs.py`

**Intent**: Objąć nowy wynik testami bez sieci i dodać rozmowy z prawdziwym modelem.

**Contract**: Rozmowy obejmują: jedną zmianę w budżecie i wyższą cenę, sam zbyt niski budżet, model za drogi, brak kwoty w wymaganiach, jedno auto z dwiema różnicami, pytanie „z czego mam zrezygnować?”, rezygnację z wymagania, wybór propozycji i przejście do jazdy próbnej, „pokaż inne” oraz odmowę. Każda sprawdza karty, ceny i to, że agent nie podpowiada zmiany, która nic nie daje.

### Success Criteria:

#### Automated Verification:

- Testy agenta, instrukcji i blokady cen przechodzą: `uv run pytest tests/test_agent.py tests/test_price_guard.py`
- Pisane rozmowy: każda nowa co najmniej 9 z 10 przebiegów poprawnie, a cały zestaw co najmniej 90%, bez cen spoza oferty i zapisów bez zgody: `uv run python -m probe.check_dialogs`
- Zdanie o braku auta nie jest zastępowane przez blokadę cen w żadnym przebiegu nowych rozmów
- Próba celowego zepsucia wskazówki, różnicy i kart zapala testy
- Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`

#### Manual Verification:

- Rozmowa głosem: klient słyszy, że auta nie ma, i rozumie obie propozycje oraz widzi ich karty
- Rozmowa głosem: odmowa kończy temat bez nacisku

**Implementation Note**: Rozmowy głosem można dołączyć do odłożonych prób z S-01, S-04 i S-05. Do tego czasu punkty ręczne zostają otwarte.

---

## Testing Strategy

### Unit Tests:

- Każdy wiersz tabeli wyboru, w tym remisy, brak budżetu, marka, dwie różnice i pusta oferta.
- Wskazówka, pole `różnica`, kolejność kart i „pokaż inne” w narzędziu.
- Wyłączona baza przy pustym wyniku nadal oznacza „nie da się sprawdzić”, a nie „nic nie pasuje”.

### Integration Tests:

- Pisane rozmowy z prawdziwym modelem i ofertą, najwyżej 6 naraz, bo większa liczba przekracza limit Google.

### Manual Testing Steps:

1. Powiedz: „Szukam SUV-a, diesel, automat, cztery na cztery, do 50 tysięcy”. Na ekranie są Peugeot 3008 i Ford Kuga, a agent mówi, czym się różnią.
2. Powiedz: „Wolę ten bez napędu na cztery koła” i umów jazdę.
3. W nowej rozmowie powiedz: „Szukam SUV-a do 15 tysięcy”, a potem: „Nie, niczego nie zmieniam”.

## Performance Considerations

Jedno dodatkowe zapytanie o 50 aut, tylko przy pustym wyniku. Dwa zdania o autach wydłużają wypowiedź, więc zdanie o braku auta ma być krótkie.

## Migration Notes

Baza się nie zmienia. Wycofanie to cofnięcie commitów.

## References

- Roadmapa: `context/foundation/roadmap.md`, element S-03
- Wymagania: `context/foundation/prd.md`, US-02 i FR-002
- Wyszukiwanie i wzmianka o droższym aucie: `context/changes/voice-car-search/plan.md`

## Progress

> Convention: `- [ ]` pending, `- [x]` done. Append ` — <commit sha>` when a step lands. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: Szukanie najbliższych aut

#### Automated

- [x] 1.1 Testy reguł wyboru przechodzą na bazie: `uv run pytest tests/test_cars.py` — 92778f2
- [x] 1.2 Na wielu zestawach wymagań każda propozycja jest dostępna i nie spełnia dokładnie podanych wymagań, także na pełnej ofercie — 92778f2
- [x] 1.3 Próba celowego zepsucia kolejności, budżetu i pomijania pokazanych aut zapala testy — 92778f2
- [x] 1.4 Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` — 92778f2

#### Manual

- [x] 1.5 Propozycje w `uv run python -m app.cars` mają sens dla sprzedawcy — 92778f2

### Phase 2: Rozmowa o tym, z czego zrezygnować

#### Automated

- [x] 2.1 Testy agenta, instrukcji i blokady cen przechodzą: `uv run pytest tests/test_agent.py tests/test_price_guard.py` — bbb7e01
- [x] 2.2 Pisane rozmowy: każda nowa co najmniej 9 z 10 przebiegów poprawnie, a cały zestaw co najmniej 90%, bez cen spoza oferty i zapisów bez zgody: `uv run python -m probe.check_dialogs` — bbb7e01
- [x] 2.3 Zdanie o braku auta nie jest zastępowane przez blokadę cen w żadnym przebiegu nowych rozmów — bbb7e01
- [x] 2.4 Próba celowego zepsucia wskazówki, różnicy i kart zapala testy — bbb7e01
- [x] 2.5 Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` — bbb7e01

#### Manual

- [x] 2.6 Rozmowa głosem: klient słyszy, że auta nie ma, i rozumie obie propozycje oraz widzi ich karty — bbb7e01
- [x] 2.7 Rozmowa głosem: odmowa kończy temat bez nacisku — bbb7e01
