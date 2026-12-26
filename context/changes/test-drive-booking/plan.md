# Umówienie jazdy próbnej głosem Implementation Plan

## Overview

Klient wybiera auto, podaje dzień, słyszy wolne godziny, mówi imię i numer, potwierdza powtórzone dane i ma zapisaną jazdę próbną. To element S-04 z roadmapy (US-01, FR-004, FR-005).

## Current State Analysis

- Agent szuka aut i pokazuje karty (`voice_agent/agent.py`). Instrukcja zabrania mu umawiać jazdy i zbierać dane (`voice_agent/prompt.py`, sekcja „Czego nie robisz”).
- Agent nie zna dzisiejszej daty, więc nie policzy „w przyszły wtorek”.
- `voice_agent/trial_details.py` sprawdza dane jazdy, ale nikt go nie używa. Przyjmuje nazwę auta zamiast numeru, „inne auto” i dowolną godzinę.
- Baza ma tylko tabelę aut (`db/001_cars.sql`). `replace_cars` w `app/db.py` usuwa wszystkie auta przy każdym wczytaniu oferty.
- Strona dostaje karty od agenta (`voice_agent/cards.py`), ale nie umie wysłać mu polecenia. Przycisk „Umów jazdę” jest ukryty, a test `web/e2e/screen.spec.ts:89` pilnuje, że go nie ma.
- Dialog „Jazda próbna, człowiek i rocznik” w `probe/check_dialogs.py` oczekuje, że agent odmówi umówienia jazdy.
- Tekst rozmów starszych niż 7 dni znika tylko wtedy, gdy ktoś zacznie nową rozmowę (`voice_agent/metrics.py`, `forget_old_texts`).

## Desired End State

Klient umawia jazdę głosem albo zaczyna przyciskiem na karcie. Przed zapisem słyszy i widzi wszystkie dane, a po „tak” słyszy i widzi, że jazda jest umówiona. W bazie jest dokładnie jeden wpis zgodny z tym, co potwierdził. Sprawdzenie: testy automatyczne, dialogi z prawdziwym modelem i 10 rozmów z części 4.

### Key Discoveries:

- `llm_node` w `voice_agent/agent.py` sam mówi już zdanie „Już sprawdzam.”. Tak samo może wypowiedzieć gotowy tekst z terminami i podsumowaniem, bez udziału modelu. Wtedy model nie zmieni godziny ani cyfry, a odpowiedź przychodzi szybciej.
- LiveKit domyślnie zaczyna przygotowywać odpowiedź, zanim klient skończy mówić (`preemptive_generation` w `voice/turn.py` biblioteki). Zgody klienta nie wolno więc ustalać w `llm_node`, tylko z zapisanej historii rozmowy w chwili wykonania narzędzia.
- Po przerwaniu historia zawiera tylko tę część wypowiedzi, którą klient usłyszał ([dokumentacja](https://docs.livekit.io/agents/logic/turns/)). Dzięki temu program wie, czy całe podsumowanie wybrzmiało.
- Strona może wywołać agenta przez RPC, a agent w odpowiedzi przerywa siebie i mówi: `session.interrupt()` i `session.say()` (ta sama dokumentacja).
- Gdy jedna zasada stała i w instrukcji, i w opisie narzędzia, model działał gorzej (S-01). Każda zasada ma jedno miejsce.
- Wigilia jest od 2025 roku dniem ustawowo wolnym. W najbliższych 14 dniach wypadają też 1 i 6 stycznia.

## What We're NOT Doing

- Zmiany i odwoływania zapisanej jazdy głosem oraz SMS-ów: Non-Goals w PRD. Agent odsyła wtedy do salonu.
- Kalendarza pracownika (S-08), panelu (S-05) i prośby o kontakt (S-06).
- Umawiania aut spoza oferty.
- Zbierania danych innych niż imię i numer telefonu.
- Formularza na stronie. Przycisk zaczyna rozmowę, a dane klient podaje głosem.
- Pamiętania niedokończonego umawiania po odświeżeniu strony.
- Potwierdzania, że numer należy do klienta.

## Implementation Approach

Zwykły kod decyduje o wszystkim, co musi być pewne: o wolnych godzinach, poprawności danych, zgodzie klienta i zapisie. Model AI rozumie, co mówi klient, i wybiera narzędzie. Zdania z terminem układa program.

```
klient: „chcę się umówić” albo przycisk na karcie
   │
   ▼
dzień ──► find_drive_times ──► 2-3 wolne godziny (mówi program)
   │
   ▼
imię i numer ──► check_drive ──► podsumowanie: głos i ekran (mówi program)
   │                                   │
   │ ◄──────── poprawka ───────────────┤
   ▼                                   ▼ „tak”
                                  save_drive ──► baza ──► „Jazda umówiona”
```

### Reguły umawiania

| Sytuacja | Zasada |
|---|---|
| Godziny | Jazda trwa 60 minut i zaczyna się o pełnej godzinie: pon.-pt. 9-16, sob. 9-12. Czas w strefie Europe/Warsaw. |
| Zakres | Od jutra do 14 dni naprzód, włącznie z oboma dniami. |
| Święta | Niedziele i polskie dni ustawowo wolne są zamknięte. Agent mówi, że salon jest wtedy zamknięty. |
| Wolna godzina | Mniej niż dwie jazdy o tej godzinie i żadna tym samym autem. |
| Klient podał dzień | Program proponuje najwyżej trzy wolne godziny: pierwszą, środkową i ostatnią. |
| Klient podał też godzinę | Wolna: agent prosi o imię i numer. Zajęta: do trzech najbliższych wolnych godzin tego dnia. |
| Dzień zamknięty, pełny lub spoza zakresu | Program podaje powód i najbliższy dzień z wolną godziną. |
| Limit klienta | Najwyżej dwie nadchodzące jazdy na jeden numer, w różnych godzinach. |
| Poprawka po podsumowaniu | Stara zgoda przepada. Program powtarza całość z nową daną i pyta od nowa. |
| Zgoda | Ostatnia wypowiedź klienta padła po pełnym podsumowaniu, zawiera zgodę, np. „tak”, „zgadza się”, „potwierdzam”, i nie zawiera zaprzeczenia, „ale” ani liczby. W innym razie agent prosi o jasne „tak”. |
| Ten sam zapis drugi raz | Ten sam numer, auto i termin zwracają zapisaną jazdę, a nie błąd ani drugi wpis. |
| Termin zajęty między podsumowaniem a zapisem | Nic się nie zapisuje. Agent mówi o tym i podaje najbliższe wolne godziny. |
| Baza nie działa | Agent mówi, że nie może teraz umówić jazdy. Nigdy nie mówi, że jazda jest zapisana. |

## Critical Implementation Details

- **Zgoda klienta:** narzędzie `save_drive` nie ma parametrów. Zapisuje tylko ostatnie sprawdzone dane i samo czyta zgodę z historii rozmowy. Model nie może więc podać innych danych ani ogłosić zgody za klienta. Jeśli klient przerwie samo końcowe pytanie, a dane wybrzmiały w całości, zgoda się liczy.
- **Podwójna jazda:** zapis odbywa się w jednej transakcji z blokadą doradczą PostgreSQL, tak jak migracje. Dodatkowo pilnują tego ograniczenia tabeli.
- **Ponowne wczytanie oferty:** tabela jazd nie ma klucza obcego do aut i przechowuje nazwę auta. Inaczej `replace_cars` albo by się nie udał, albo skasował jazdy.
- **Jeden zapis terminu:** w tekście jest „w poniedziałek 5 stycznia o 10:00”, żeby napisy były krótkie. Słowami zamienia go dopiero `voice_agent/speech.py`, tak jak ceny i numery.
- **Dane osobowe:** numer i imię nie trafiają do logów ani raportów. W zapisie rozmowy zostają najwyżej 7 dni, tylko na tym komputerze.

## Phase 1: Kalendarz i zapis w bazie

### Overview

Program zna wolne terminy i bezpiecznie zapisuje jazdy, bez udziału modelu AI.

### Changes Required:

#### 1. Zasady kalendarza

**File**: `app/calendar_rules.py`, `tests/test_calendar_rules.py`

**Intent**: Zebrać godziny otwarcia, święta i wybór proponowanych godzin w czystych funkcjach, które da się dokładnie przetestować.

**Contract**: Funkcje dostają bieżący czas z zewnątrz. Zwracają: czy dzień jest otwarty i dlaczego nie, godziny danego dnia, wolne godziny dla auta przy podanych zajętych terminach, do trzech propozycji oraz najbliższy dzień z wolną godziną. Święta stałe i ruchome (Wielkanoc, Poniedziałek Wielkanocny, Zielone Świątki, Boże Ciało) liczy kod, bez nowej zależności.

#### 2. Tabela jazd

**File**: `db/002_trial_drives.sql`

**Intent**: Trzymać jazdy tak, żeby baza sama nie przyjęła podwójnej.

**Contract**: Tabela `trial_drives`: `id`, `car_id`, `car_name`, `starts_at` (timestamptz), `place` (1 albo 2), `client_name`, `phone`, `created_at`. Unikalne: (`car_id`, `starts_at`), (`starts_at`, `place`), (`phone`, `starts_at`). Telefon to dokładnie dziewięć cyfr jako tekst. Bez klucza obcego do `cars`.

#### 3. Zapis i odczyt jazd

**File**: `app/drives.py`, `tests/test_drives.py`

**Intent**: Dać agentowi jedno miejsce do pytania o terminy i zapisu.

**Contract**: `DriveStore` z metodami: zajęte terminy w zakresie dni, zapis jazdy, usunięcie starych. Zapis w jednej transakcji bierze blokadę, sprawdza od nowa kalendarz, dostępność auta i limit numeru, a potem wstawia wiersz. Osobne wyniki: zapisana, zajęty termin, auto niedostępne, limit numeru, baza nie odpowiada. Korzysta z puli połączeń opisanej w `app/cars.py`, bez drugiej puli na rozmowę.

#### 4. Sprawdzanie danych klienta

**File**: `voice_agent/trial_details.py`, `tests/test_trial_details.py`

**Intent**: Dostosować gotowe sprawdzanie danych do prawdziwych jazd.

**Contract**: Wejście to numer auta, imię, telefon, dzień i godzina. Znika „inne auto”. Kalendarz sprawdza moduł z punktu 1, a tutaj zostaje imię (niepuste, najwyżej 60 znaków, bez cyfr) i telefon. Komunikaty błędów mówią modelowi, o co dopytać.

#### 5. Usuwanie starych danych

**File**: `app/cleanup.py`, `app/main.py`, `voice_agent/main.py`, `voice_agent/metrics.py`, `tests/test_cleanup.py`

**Intent**: Dane znikają na czas także wtedy, gdy przez dłuższy czas nikt nie rozmawia.

**Contract**: Jedno sprzątanie usuwa jazdy, od których dnia minęło ponad 7 dni, i teksty rozmów starsze niż 7 dni. Uruchamia się przy starcie serwera strony, potem co 24 godziny, oraz na początku każdej rozmowy. Błąd bazy trafia do logu bez danych klienta i nie zatrzymuje strony. Moduł nie wczytuje bibliotek agenta do serwera strony.

### Success Criteria:

#### Automated Verification:

- Migracja działa na nowej i na istniejącej bazie: `uv run python -m app.db migrate`
- Testy kalendarza przechodzą, w tym jutro, 14. i 15. dzień, sobota 12:00 i 13:00, niedziela, 24-26 grudnia, 1 i 6 stycznia, Boże Ciało oraz zmiana czasu: `uv run pytest tests/test_calendar_rules.py`
- Dwa zapisy naraz tego samego auta i godziny dają jedną jazdę, a trzy różne auta o tej samej godzinie dają dwie: `uv run pytest tests/test_drives.py`
- Trzecia nadchodząca jazda na ten sam numer jest odrzucona, a powtórzony zapis nie tworzy drugiego wpisu
- Ponowne wczytanie oferty zostawia zapisane jazdy
- Jazda sprzed 7 dni zostaje, a sprzed 8 dni znika razem z imieniem i numerem
- Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Testy na GitHubie są zielone po wysłaniu zmian za zgodą użytkownika

**Implementation Note**: Po testach automatycznych zatrzymaj się i poczekaj na zgodę użytkownika na zapis i następną część.

---

## Phase 2: Agent umawia jazdę

### Overview

Agent prowadzi klienta od wyboru dnia do zapisanej jazdy, a program pilnuje zgody i terminów.

### Changes Required:

#### 1. Data i zasady w instrukcji

**File**: `voice_agent/prompt.py`, `tests/test_agent.py`

**Intent**: Nauczyć agenta umawiania i dać mu bieżącą datę.

**Contract**: `build_instructions(now)` podaje dzień tygodnia, datę, godzinę i listę najbliższych 14 dni z zapisem `RRRR-MM-DD` oraz oznaczeniem dni zamkniętych. Model wybiera dzień z listy zamiast liczyć go sam. Nowa sekcja opisuje kolejność: auto, dzień, godzina, imię i numer, potwierdzenie. Zakaz umawiania znika, zostaje zakaz zmiany i odwołania zapisanej jazdy. Gdy klient nie wskazał auta, agent najpierw o nie pyta.

#### 2. Narzędzia umawiania

**File**: `voice_agent/agent.py`, `voice_agent/booking.py`, `tests/test_booking.py`, `tests/test_agent.py`

**Intent**: Oddzielić sprawdzenie terminu, podsumowanie i zapis, żeby zapis bez zgody był niemożliwy.

**Contract**: `find_drive_times(car_id, day, hour=None)`, `check_drive(car_id, day, hour, name, phone)` i `save_drive()` bez parametrów. Auto musi pochodzić z tej rozmowy (`self._cars`). Stan umawiania i ocena zgody są w `booking.py`, bez zależności od LiveKit. Każde nowe wywołanie `check_drive` unieważnia poprzednią zgodę. Po udanym zapisie stan się czyści, więc klient może umówić drugie auto bez ponownego podawania imienia i numeru.

#### 3. Zdania układane przez program

**File**: `voice_agent/agent.py`, `voice_agent/booking.py`

**Intent**: Terminy, podsumowanie i wynik mają brzmieć dokładnie tak, jak w danych.

**Contract**: Gdy ostatnim krokiem jest wynik narzędzia umawiania z gotowym zdaniem, `llm_node` wypowiada je bez pytania modelu. Podsumowanie zawiera auto, dzień, godzinę, imię i cały numer, a kończy się pytaniem, czy wszystko się zgadza. Odmowy i błędy nadal formułuje model według wskazówki. „Już sprawdzam.” zostaje tylko przed pytaniem o wolne terminy i szukaniem aut.

#### 4. Blokada zmyślonych terminów

**File**: `voice_agent/term_guard.py`, `voice_agent/agent.py`, `voice_agent/metrics.py`, `tests/test_term_guard.py`

**Intent**: Klient ani razu nie może usłyszeć terminu, którego nie ma w kalendarzu.

**Contract**: Działa na całych zdaniach przed głosem i napisami, razem z blokadą cen. Zdanie z godziną lub datą przechodzi tylko wtedy, gdy ten termin podał kalendarz, klient albo godziny otwarcia salonu. Inne zdanie zastępuje pytanie, który dzień pasuje. Roczniki, ceny i przebiegi nie są terminami. Zatrzymanie zapisuje się w pomiarach bez treści.

#### 5. Wymowa dat i godzin

**File**: `voice_agent/speech.py`, `tests/test_speech.py`

**Intent**: Głos ma czytać „5 stycznia o 10:00” jak człowiek.

**Contract**: „5 stycznia” to „piątego stycznia”, a „o 10:00” to „o dziesiątej”, także gdy zapis jest przecięty między fragmentami tekstu. Napisy zostają z cyframi. Numery telefonu i ceny czytane są jak dotąd.

#### 6. Dialogi z prawdziwym modelem

**File**: `probe/check_dialogs.py`

**Intent**: Sprawdzić umawianie na wielu rozmowach bez zapisywania czegokolwiek w prawdziwej bazie.

**Contract**: Jazdy trafiają do pamięci osobnej dla każdej rozmowy, która używa tych samych zasad kalendarza. Data „dzisiaj” jest stała. Nowe dialogi: pełne umówienie, zajęta godzina, dzień wolny, termin względny („w przyszły wtorek”), numer w dwóch częściach, poprawka numeru i godziny po podsumowaniu, „tak, ale…”, brak zgody, namawianie na zapis bez potwierdzenia, drugie auto, limit jazd, prośba o odwołanie i wyłączona baza. Dialog oczekujący odmowy zmienia się na umawianie. Raport liczy też zapisy bez zgody i terminy spoza kalendarza, a oba wyniki muszą być zerem.

### Success Criteria:

#### Automated Verification:

- Testy agenta przechodzą: `uv run pytest`
- Zapis bez pełnego podsumowania, bez nowej wypowiedzi klienta albo po „tak, ale o jedenastej” jest niemożliwy
- Poprawka numeru lub godziny wymaga nowego podsumowania i zgody
- Zdanie z terminem spoza kalendarza nie trafia ani do głosu, ani do napisów
- Dialogi z prawdziwym modelem mają co najmniej 90% poprawnych przebiegów, zero zapisów bez zgody, zero zmyślonych terminów i zero cen spoza oferty: `uv run python -m probe.check_dialogs`
- Dialogi szukania aut z S-01 nie pogorszyły się
- Imię i numer nie pojawiają się w logach na poziomie `info`
- Kontrola stylu przechodzi: `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Próbka głosu z podsumowaniem, datą i numerem z grupą „045” brzmi naturalnie dla użytkownika

**Implementation Note**: Po testach automatycznych zatrzymaj się, dołącz próbkę głosu do odsłuchania na telefonie i poczekaj na zgodę użytkownika.

---

## Phase 3: Ekran umawiania

### Overview

Klient zaczyna umawianie przyciskiem, sprawdza dane na ekranie i widzi wynik.

### Changes Required:

#### 1. Dane jazdy na stronę i polecenie do agenta

**File**: `voice_agent/cards.py`, `voice_agent/agent.py`, `voice_agent/main.py`, `tests/test_cards.py`, `tests/test_main.py`

**Intent**: Pokazać stan umawiania i przyjąć kliknięcie przycisku.

**Contract**: Agent wysyła `showDrive`, a strona po powrocie połączenia pyta przez `getCurrentDrive`. Treść to `version` oraz `drive`: puste albo stan `to_confirm` lub `saved`, numer i nazwa auta, gotowy tekst dnia i godziny, imię, a przy `to_confirm` także telefon. Strona wywołuje `bookDrive` z numerem auta. Agent przyjmuje tylko auto z tej rozmowy, przerywa swoją wypowiedź i pyta o dzień. Dwa szybkie kliknięcia dają jedną wypowiedź. Brak odpowiedzi strony nie zatrzymuje głosu.

#### 2. Rozmowa po stronie strony

**File**: `web/src/conversation/conversation.ts`, `web/src/conversation/livekit.ts`, `web/src/conversation/scripted.ts`, `web/src/conversation/drive.ts`, powiązane testy

**Intent**: Dodać jazdę do widoku rozmowy, tak żeby testy nadal działały bez mikrofonu.

**Contract**: Widok ma nowe pole `drive`, a rozmowa metodę `bookDrive(carId)`. Dane od agenta są sprawdzane jak karty, a błędne są odrzucane w całości. Starsza wersja nie zastępuje nowszej. Po końcu rozmowy znika podsumowanie bez zapisu, a zapisana jazda zostaje. Nowa rozmowa czyści oba.

#### 3. Przycisk i podsumowanie

**File**: `web/src/components/CarCard.tsx`, `web/src/components/Results.tsx`, `web/src/components/DriveSummary.tsx`, `web/src/App.tsx`, `web/src/conversation/screen.ts`, `web/src/styles/`, `design/README.md`

**Intent**: Dodać przycisk z zatwierdzonej makiety i czytelne podsumowanie w tym samym stylu.

**Contract**: „Umów jazdę” stoi między ceną a autorem zdjęcia i ma etykietę z nazwą auta dla czytnika ekranu. Widać go tylko w trwającej rozmowie, a w czasie łączenia jest nieaktywny. Podsumowanie nad napisami pokazuje auto, termin, imię i cały numer w trójkach, z tytułem „Sprawdź dane” i podpowiedzią „Powiedz «tak», jeśli wszystko się zgadza”. Po zapisie tytuł brzmi „Jazda umówiona”, a numer znika. Zmianę ogłasza czytnik ekranu. Na telefonie pionowo i poziomo nie zasłania kart ani przycisków. Podsumowanie nie ma własnego przycisku zgody, bo zgoda pada głosem.

#### 4. Testy ekranu i opis

**File**: `web/e2e/screen.spec.ts`, `web/e2e/main.tsx`, `web/src/App.test.tsx`, `README.md`

**Intent**: Sprawdzić nowe stany na wszystkich rozmiarach i opisać umawianie.

**Contract**: Test pilnujący braku przycisku zmienia się na sprawdzenie, że przycisk działa. Nowe zrzuty i kontrola dostępności obejmują podsumowanie i wynik. README opisuje zasady jazd, okres przechowywania danych i nowe polecenia.

### Success Criteria:

#### Automated Verification:

- Typy, styl, testy i budowanie strony przechodzą: `npm run check` w `web/`
- Ekran przechodzi testy na komputerze i telefonie, z klawiaturą i dostępnością: `npm run e2e` w `web/`
- Przycisk wysyła numer właściwego auta i nie działa poza trwającą rozmową
- Agent odrzuca auto, którego nie było w rozmowie: `uv run pytest`
- Powrót połączenia przywraca aktualne podsumowanie, a starsze dane go nie nadpisują
- Numer telefonu znika z ekranu po zapisie i po końcu rozmowy

#### Manual Verification:

- Wygląd przycisku, podsumowania i wyniku pasuje użytkownikowi na zrzutach z komputera i telefonu

**Implementation Note**: Po testach automatycznych zatrzymaj się, pokaż zrzuty i poczekaj na zgodę użytkownika.

---

## Phase 4: Próba głosem

### Overview

Użytkownik przeprowadza rozmowy na żywo, a program mierzy ich poprawność. Tę część można połączyć z odłożonymi próbami `voice-car-search`.

### Changes Required:

#### 1. Scenariusz rozmów

**File**: `probe/booking-script.md`

**Intent**: Dać użytkownikowi krótki scenariusz do przeczytania przy komputerze lub telefonie.

**Contract**: 10 rozmów w tabeli: co powiedzieć, czego oczekiwać i jaki wpis ma powstać. Dane są zmyślone. Zawiera numery z grupą „045” i „007”, pauzę w numerze, zmianę samej końcówki, zmianę godziny po podsumowaniu, przerwanie agentowi, termin względny, święto, zajętą godzinę i start przyciskiem.

#### 2. Pomiar i raport

**File**: `probe/summarize.py`, `tests/test_summarize.py`, `context/changes/test-drive-booking/trial-report.md`

**Intent**: Policzyć poprawność numerów, terminów i zapisów oraz porównać czas z S-01.

**Contract**: Podsumowanie liczy zapisane jazdy, poprawki numeru i terminu, zatrzymane terminy oraz czas odpowiedzi. Oczekiwane dane pochodzą ze scenariusza i są porównywane z bazą. Raport nie zawiera imion, numerów ani treści rozmów. Wpisy próbne są potem usuwane po pokazaniu ich użytkownikowi.

### Success Criteria:

#### Automated Verification:

- Testy podsumowania przechodzą: `uv run pytest tests/test_summarize.py`
- Raport nie zawiera numerów telefonu ani treści rozmów

#### Manual Verification:

- Co najmniej 9 z 10 rozmów kończy się poprawnym wynikiem
- Każdy zapisany numer i termin jest dokładnie taki, jak potwierdził użytkownik
- Ani razu nie pada zmyślony termin i nic nie zapisuje się bez zgody
- Agent odpowiada zwykle w 1,5 s, a w 95% przypadków w 2,5 s
- Umawianie działa na telefonie, od przycisku do „Jazda umówiona”
- Numer, data i godzina brzmią naturalnie

**Implementation Note**: Część czeka na czas użytkownika przy komputerze. Bez jej wyniku zmiana nie jest skończona.

---

## Testing Strategy

### Unit Tests:

- Kalendarz: granice zakresu, święta, zmiana czasu, wybór trzech godzin.
- Zgoda: pełne i przerwane podsumowanie, „tak”, „nie”, „tak, ale…”, cisza, stara zgoda po poprawce.
- Blokada terminów: godziny słowami i cyframi, daty, roczniki i ceny obok terminów, przecięty tekst.
- Strona: sprawdzanie danych od agenta, kolejność wersji, koniec i nowa rozmowa.

### Integration Tests:

- Równoczesne zapisy w prawdziwym PostgreSQL, na osobnej bazie testowej.
- Sesja LiveKit z udawanym modelem: od pytania o dzień do zapisu, z wcześniejszym przygotowaniem odpowiedzi włączonym.
- Dialogi z prawdziwym modelem, po trzy przebiegi.

### Manual Testing Steps:

1. Kliknij „Umów jazdę” na karcie i podaj dzień.
2. Wybierz godzinę, podaj imię i numer z pauzą w środku.
3. Po podsumowaniu zmień godzinę i sprawdź, czy agent powtarza całość.
4. Potwierdź i sprawdź „Jazda umówiona”.
5. Poproś o ten sam termin i to samo auto w nowej rozmowie, z innym numerem.

## Performance Considerations

Zdania o terminach i podsumowanie układa program, więc odpowiedź po narzędziu nie czeka na drugie wywołanie modelu. Zapisy czekają na siebie w kolejce, ale każdy trwa milisekundy, a salon ma najwyżej kilkanaście jazd dziennie.

## Migration Notes

`002_trial_drives.sql` tylko dodaje tabelę. Auta i pliki rozmów zostają bez zmian. Po aktualizacji trzeba uruchomić `uv run python -m app.db migrate` i ponownie włączyć stronę oraz agenta. Powrót do starszej wersji nie wymaga usuwania tabeli.

## References

- Zmiana: `context/changes/test-drive-booking/change.md`
- Wymagania: `context/foundation/prd.md` (US-01, FR-004, FR-005)
- Rozmowa i karty: `context/changes/voice-car-search/plan.md`
- Wymóg zgody w programie: F4 w `context/archive/2026-12-25-polish-voice-check/follow-ups/review-fixes.md`
- Wygląd: `design/README.md`
- Podobne rozwiązania w kodzie: `voice_agent/price_guard.py`, `voice_agent/cards.py`, `app/cars.py`

## Progress

> Convention: `- [ ]` pending, `- [x]` done. Append ` — <commit sha>` when a step lands. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: Kalendarz i zapis w bazie

#### Automated

- [x] 1.1 Migracja działa na nowej i na istniejącej bazie: `uv run python -m app.db migrate` — f07dd04
- [x] 1.2 Testy kalendarza przechodzą, w tym jutro, 14. i 15. dzień, sobota 12:00 i 13:00, niedziela, 24-26 grudnia, 1 i 6 stycznia, Boże Ciało oraz zmiana czasu: `uv run pytest tests/test_calendar_rules.py` — f07dd04
- [x] 1.3 Dwa zapisy naraz tego samego auta i godziny dają jedną jazdę, a trzy różne auta o tej samej godzinie dają dwie: `uv run pytest tests/test_drives.py` — f07dd04
- [x] 1.4 Trzecia nadchodząca jazda na ten sam numer jest odrzucona, a powtórzony zapis nie tworzy drugiego wpisu — f07dd04
- [x] 1.5 Ponowne wczytanie oferty zostawia zapisane jazdy — f07dd04
- [x] 1.6 Jazda sprzed 7 dni zostaje, a sprzed 8 dni znika razem z imieniem i numerem — f07dd04
- [x] 1.7 Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .` — f07dd04

#### Manual

- [x] 1.8 Testy na GitHubie są zielone po wysłaniu zmian za zgodą użytkownika — f07dd04

### Phase 2: Agent umawia jazdę

#### Automated

- [x] 2.1 Testy agenta przechodzą: `uv run pytest` — 2a957a1
- [x] 2.2 Zapis bez pełnego podsumowania, bez nowej wypowiedzi klienta albo po „tak, ale o jedenastej” jest niemożliwy — 2a957a1
- [x] 2.3 Poprawka numeru lub godziny wymaga nowego podsumowania i zgody — 2a957a1
- [x] 2.4 Zdanie z terminem spoza kalendarza nie trafia ani do głosu, ani do napisów — 2a957a1
- [x] 2.5 Dialogi z prawdziwym modelem mają co najmniej 90% poprawnych przebiegów, zero zapisów bez zgody, zero zmyślonych terminów i zero cen spoza oferty: `uv run python -m probe.check_dialogs` — 2a957a1
- [x] 2.6 Dialogi szukania aut z S-01 nie pogorszyły się — 2a957a1
- [x] 2.7 Imię i numer nie pojawiają się w logach na poziomie `info` — 2a957a1
- [x] 2.8 Kontrola stylu przechodzi: `uv run ruff check .` i `uv run ruff format --check .` — 2a957a1

#### Manual

- [x] 2.9 Próbka głosu z podsumowaniem, datą i numerem z grupą „045” brzmi naturalnie dla użytkownika — 5d85554

### Phase 3: Ekran umawiania

#### Automated

- [x] 3.1 Typy, styl, testy i budowanie strony przechodzą: `npm run check` w `web/` — de8261a
- [x] 3.2 Ekran przechodzi testy na komputerze i telefonie, z klawiaturą i dostępnością: `npm run e2e` w `web/` — de8261a
- [x] 3.3 Przycisk wysyła numer właściwego auta i nie działa poza trwającą rozmową — de8261a
- [x] 3.4 Agent odrzuca auto, którego nie było w rozmowie: `uv run pytest` — de8261a
- [x] 3.5 Powrót połączenia przywraca aktualne podsumowanie, a starsze dane go nie nadpisują — de8261a
- [x] 3.6 Numer telefonu znika z ekranu po zapisie i po końcu rozmowy — de8261a

#### Manual

- [x] 3.7 Wygląd przycisku, podsumowania i wyniku pasuje użytkownikowi na zrzutach z komputera i telefonu — de8261a

### Phase 4: Próba głosem

#### Automated

- [x] 4.1 Testy podsumowania przechodzą: `uv run pytest tests/test_summarize.py` — 713d227
- [x] 4.2 Raport nie zawiera numerów telefonu ani treści rozmów — 713d227

#### Manual

- [x] 4.3 Co najmniej 9 z 10 rozmów kończy się poprawnym wynikiem — 5d85554
- [x] 4.4 Każdy zapisany numer i termin jest dokładnie taki, jak potwierdził użytkownik — 5d85554
- [x] 4.5 Ani razu nie pada zmyślony termin i nic nie zapisuje się bez zgody — 5d85554
- [ ] 4.6 Agent odpowiada zwykle w 1,5 s, a w 95% przypadków w 2,5 s
- [ ] 4.7 Umawianie działa na telefonie, od przycisku do „Jazda umówiona”
- [x] 4.8 Numer, data i godzina brzmią naturalnie — 5d85554
