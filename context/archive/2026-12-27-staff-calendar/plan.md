# Jazdy w kalendarzu pracownika Implementation Plan

## Overview

Umówiona jazda sama pojawia się w Kalendarzu Google pracownika. Pracownik może tam przeciągnąć ją na inny termin albo ją usunąć, a program zmienia wtedy jazdę w bazie. Agent głosowy od razu zna nowy stan i nie proponuje zajętej godziny. Wpis znika 7 dni po terminie jazdy.

Plan powstał bez dodatkowych agentów. Kod sprawdzono bezpośrednio, a działanie kalendarza w dokumentacji Google.

## Current State Analysis

- Jazdy są w tabeli `trial_drives`. `DriveStore.save` (`app/drives.py`) zapisuje je po kolei dzięki blokadzie `BOOKING_LOCK`. Nie ma tam przenoszenia ani odwoływania.
- Panel pokazuje jazdę z kopii zapisanej w rozmowie (`conversations.drives`). Kopia nie ma numeru jazdy, więc nie wie o późniejszej zmianie terminu.
- Serwer strony ma dwa zadania w tle: usuwanie starych danych i ocenianie rozmów (`app/main.py`, `lifespan`). Ocenianie w `app/rater.py` jest gotowym wzorem dla kolejnego.
- Projekt ma konto techniczne Google używane przez AI i głos. Kalendarza jeszcze nie używa.

## Desired End State

Klient umawia głosem Kię Ceed na wtorek na 10. Zwykle w ciągu minuty w kalendarzu „Jazdy próbne” pojawia się wpis z autem, imieniem i telefonem. Pracownik przeciąga go na 12. Po chwili panel pokazuje nowy termin, a agent znów proponuje innym klientom godzinę 10. Gdy pracownik usunie wpis, jazda jest odwołana, a godzina wolna. Awaria kalendarza nie zatrzymuje umawiania. 7 dni po jeździe imię i telefon znikają też z kalendarza i jego kosza.

### Key Discoveries:

- Wpis może mieć numer nadany przez program. Powtórzone wysłanie zwraca wtedy błąd 409 zamiast tworzyć drugi wpis ([events.insert](https://developers.google.com/workspace/calendar/api/v3/reference/events/insert)).
- Lista wpisów z `showDeleted` zawiera usunięte jako `cancelled`, ale pewny jest w nich tylko numer. Lista odczytywana w całości jest prostsza niż odczyt samych zmian, który wymaga pamiętania i odnawiania znacznika. Wpisów jest mało ([events.list](https://developers.google.com/workspace/calendar/api/v3/reference/events/list)).
- Usunięty wpis zostaje do 30 dni w koszu i widzą go osoby z prawem edycji ([pomoc Google](https://support.google.com/calendar/answer/37113)). Samo usunięcie nie spełnia więc zasady 7 dni.
- `If-Match` nie pozwala nadpisać wpisu, który pracownik zmienił przed chwilą. Google odpowiada wtedy 412 ([wersje wpisów](https://developers.google.com/workspace/calendar/api/guides/version-resources)).
- `calendar.events` to zakres dostępu do samych wpisów. Nie daje prawa do usuwania kalendarzy ani zmiany udostępniania ([zakresy](https://developers.google.com/workspace/calendar/api/auth)).
- `google-auth` i `requests` są już zainstalowane przez inne biblioteki. Wystarczy wpisać je jako bezpośrednio używane.
- Pusta zmienna systemowa nie przesłania wpisu z `.env` (`voice_agent/config.py`, `read_env`). Testy potrzebują jawnej wartości `0`, żeby nie dotknąć prawdziwego kalendarza.
- `free_hours` odrzuca dzisiejszy dzień i terminy dalsze niż 14 dni. To zasady dla klienta, a nie dla pracownika.
- Jazda jest późniejsza niż rozmowa, w której powstała, więc zostaje w bazie dłużej niż rozmowa. Jeśli rozmowa ma numer jazdy, której w bazie już nie ma, jazda została odwołana.

## What We're NOT Doing

- Program nie powiadamia klienta o zmianie. Robi to pracownik, bo ma numer w kalendarzu i panelu.
- Agent głosowy nie przenosi ani nie odwołuje jazd.
- Wpis dodany lub skopiowany ręcznie w kalendarzu nie tworzy jazdy.
- Zmiana tytułu, opisu lub długości wpisu nie zmienia danych jazdy.
- Nie wysyłamy zaproszeń i nie ustawiamy przypomnień. Przypomnienia pracownik włącza w swoim kalendarzu.
- Nie dodajemy drugiego kalendarza, wyboru pracownika ani kalendarza w panelu.

## Implementation Approach

Baza jest głównym miejscem prawdy. Serwer strony co 30 sekund porównuje z nią kalendarz. Najpierw odbiera zmiany pracownika, potem dodaje brakujące wpisy, a na końcu czyści te, których jazdy już nie ma. Po awarii następne porównanie nadrabia zaległości, więc nie trzeba osobnej kolejki.

Jazda w bazie zmienia termin tylko przez kalendarz. Różnica terminów zawsze oznacza więc zmianę pracownika i nie trzeba rozstrzygać, która strona jest nowsza.

### Zasady zmian w kalendarzu

| Co robi pracownik | Co robi program |
|---|---|
| Przenosi na wolną godzinę | Zmienia termin jazdy |
| Przenosi na termin zajęty, miniony, niepełną godzinę albo poza godzinami otwarcia | Przywraca wpis na poprzedni termin i podaje powód w panelu |
| Zmienia wpis na całodniowy | Przywraca poprzedni termin |
| Usuwa wpis przyszłej jazdy | Po minucie odwołuje jazdę i zwalnia godzinę |
| Usuwa wpis i cofa to w ciągu minuty | Nic się nie zmienia |
| Usuwa wpis jazdy, która się odbyła | Jazda nie jest oznaczana jako odwołana |
| Przenosi wpis do innego kalendarza | Działa jak usunięcie |
| Zmienia tytuł, opis lub długość | Zostawia zmianę do czasu usunięcia wpisu |

- Termin jest zajęty, gdy to auto lub ten klient ma już wtedy jazdę albo salon ma już dwie jazdy.
- Pracownik może wybrać dzisiejszy przyszły termin i termin dalszy niż 14 dni.
- Przywracanie poprzedniego terminu i minuta na cofnięcie usunięcia są przyjęte w planie. Użytkownik może je zmienić przed fazą 3.

## Critical Implementation Details

- **Brak wpisu to nie odwołanie.** Jazdę odwołuje tylko wpis wyraźnie oznaczony jako `cancelled`. Gdy wpisu nie ma na liście, program pyta o niego po numerze. Odpowiedź 404 oznacza ponowne dodanie wpisu. Błąd całego kalendarza przerywa porównanie i niczego nie odwołuje.
- **Najpierw numer, potem Google.** Numer wpisu trafia do bazy przed wysłaniem. Po nagłym wyłączeniu serwera następna próba używa tego samego numeru.
- **Czyszczenie kosza.** Imię, telefon, tytuł, opis i miejsce są najpierw zastępowane neutralnym tekstem, a dopiero potem wpis jest usuwany. Wpis usunięty przez pracownika trzeba do tego przywrócić albo zmienić w koszu. Faza 1 sprawdza, który sposób działa.
- **Bez Google w transakcji.** Program nie trzyma blokady jazd ani otwartej transakcji podczas pytania kalendarza.
- **Testy a prawdziwy kalendarz.** `tests/conftest.py` ustawia `GOOGLE_CALENDAR_ID=0`, zanim zadanie trafi do `lifespan`.

## Phase 1: Połączenie z kalendarzem

### Overview

Program łączy się z prawdziwym kalendarzem „Jazdy próbne” i na zmyślonym wpisie sprawdza wszystko, na czym opiera się reszta planu. Jazdy z bazy nie są jeszcze wysyłane.

### Changes Required:

#### 1. Ustawienia

**File**: `voice_agent/config.py`, `.env.example`, `tests/conftest.py`, `pyproject.toml`, `uv.lock`

**Intent**: Włączyć kalendarz jednym ustawieniem, bez wpływu na rozmowę i testy.

**Contract**: `GOOGLE_CALENDAR_ID` puste lub `0` oznacza wyłączony kalendarz. Ustawienia kalendarza wymagają tylko tego pola i pliku konta technicznego, a nie kluczy do mowy. Identyfikator nie jest widoczny w opisie obiektu ani w logu. `google-auth` i `requests` są w zależnościach projektu.

#### 2. Klient kalendarza

**File**: `app/google_calendar.py`

**Intent**: Mieć jedno miejsce, które rozmawia z Google.

**Contract**: Klient używa konta technicznego z zakresem `calendar.events` i potrafi: dodać wpis o podanym numerze, wypisać wszystkie strony razem z usuniętymi, odczytać jeden, zmienić i usunąć. Zmiana może wymagać wersji wpisu. Zapytanie ma limit 10 sekund. Wyniki 409 przy dodaniu oraz 404 i 410 przy usuwaniu są zwykłym stanem. Pozostałe błędy to `CalendarUnavailable` z rodzajem lub kodem błędu, bez treści odpowiedzi, adresu i danych klienta.

#### 3. Próba na prawdziwym kalendarzu

**File**: `probe/check_calendar.py`

**Intent**: Sprawdzić uprawnienia i zachowanie Google, zanim powstanie synchronizacja.

**Contract**: `uv run python -m probe.check_calendar` tworzy własny zmyślony wpis i sprawdza: ponowne dodanie z tym samym numerem, odczyt, przeniesienie, odrzucenie starej wersji, usunięcie, stan `cancelled` na liście i wyczyszczenie tekstu wpisu z kosza. Zawsze sprząta po sobie i nie dotyka innych wpisów. Wypisuje tylko „OK” lub „BŁĄD” z nazwą kroku.

#### 4. Testy i instrukcja

**File**: `tests/test_google_calendar.py`, `tests/test_config.py`, `README.md`

**Intent**: Sprawdzić klienta bez sieci i dać krótką instrukcję włączenia.

**Contract**: Testy używają sztucznych odpowiedzi Google. Instrukcja obejmuje włączenie Calendar API, utworzenie kalendarza, udostępnienie go kontu technicznemu z prawem „Wprowadzanie zmian w wydarzeniach” i wpisanie identyfikatora do `.env`.

### Success Criteria:

#### Automated Verification:

- Klient poprawnie obsługuje odpowiedzi i błędy Google, a log nie ujawnia danych: `uv run pytest tests/test_google_calendar.py tests/test_config.py`
- Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Kalendarz „Jazdy próbne” jest utworzony i udostępniony kontu technicznemu, a jego identyfikator jest tylko w `.env`
- Próba na prawdziwym kalendarzu przechodzi w całości: `uv run python -m probe.check_calendar`

**Implementation Note**: Przed włączeniem Calendar API poproś o zgodę. Jeśli konto techniczne nie dostanie dostępu albo nie da się wyczyścić kosza, zatrzymaj prace i pokaż użytkownikowi inne wyjście. Nie zaczynaj fazy 2 bez udanej próby.

---

## Phase 2: Jazdy trafiają do kalendarza

### Overview

Każda nadchodząca jazda dostaje wpis, a stare dane znikają z kalendarza i kosza. Zmiany w kalendarzu nie wpływają jeszcze na bazę.

### Changes Required:

#### 1. Powiązanie jazdy z wpisem

**File**: `db/007_calendar_events.sql`

**Intent**: Pamiętać, który wpis należy do jazdy, także po usunięciu samej jazdy.

**Contract**: Tabela `calendar_events`: numer jazdy jako klucz główny, unikalny numer wpisu, czas potwierdzenia dodania. Nie ma klucza obcego do `trial_drives`, bo wiersz ma przetrwać jazdę do czasu wyczyszczenia wpisu. Tabela nie zawiera danych klienta.

#### 2. Porównanie bazy z kalendarzem

**File**: `app/calendar_sync.py`

**Intent**: Doprowadzić kalendarz do stanu bazy, także po awarii lub przerwie w działaniu.

**Contract**: Jedno porównanie dodaje wpisy nadchodzących jazd, które ich nie mają, i czyści wpisy jazd, których nie ma w bazie. Tytuł to auto i imię, opis to telefon. Wpis trwa godzinę w strefie `Europe/Warsaw`. Powiązanie znika z bazy dopiero po udanym wyczyszczeniu. Jazda miniona nie dostaje nowego wpisu.

#### 3. Zadanie w tle

**File**: `app/calendar_sync.py`, `app/main.py`

**Intent**: Działać bez udziału agenta i bez wpływu na stronę.

**Contract**: `lifespan` uruchamia zadanie tylko przy włączonym kalendarzu. Porównanie działa co 30 sekund poza główną pętlą. Po awarii przerwa rośnie od 1 do najwyżej 10 minut i wraca do 30 sekund po sukcesie. Złe ustawienia wyłączają tylko kalendarz. Log zawiera liczby i rodzaj błędu, nigdy imię, telefon ani identyfikator kalendarza.

#### 4. Testy i opis

**File**: `tests/test_calendar_sync.py`, `tests/test_cleanup.py`, `README.md`

**Intent**: Sprawdzić powtórzenia, awarie i usuwanie danych.

**Contract**: Testy używają bazy testowej i kalendarza w pamięci, który zachowuje się jak zmierzony w fazie 1. README mówi, jakie dane trafiają do Google i kiedy znikają. Ostrzega też, że kopie wpisów i wpisy przeniesione do innego kalendarza trzeba usunąć ręcznie.

### Success Criteria:

#### Automated Verification:

- Migracja działa na nowej i na istniejącej bazie: `uv run python -m app.db migrate`
- Jazda ma dokładnie jeden wpis także po awarii i przy dwóch serwerach: `uv run pytest tests/test_calendar_sync.py`
- 7 dni po jeździe tekst wpisu jest czyszczony przed usunięciem: `uv run pytest tests/test_calendar_sync.py tests/test_cleanup.py`
- Zwykły start serwera w testach nie łączy się z Google: `uv run pytest tests/test_calendar_sync.py tests/test_main.py`
- Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Zapisana jazda pojawia się w kalendarzu na telefonie pracownika z właściwym autem, godziną, imieniem i numerem

**Implementation Note**: Przed pierwszym uruchomieniem pokaż użytkownikowi, ile nadchodzących jazd trafi do kalendarza. Uruchom migrację, a potem serwer.

---

## Phase 3: Zmiany w kalendarzu działają w bazie

### Overview

Przeniesienie i usunięcie wpisu zmienia jazdę według tabeli zasad.

### Changes Required:

#### 1. Przenoszenie i odwoływanie jazdy

**File**: `app/drives.py`, `app/calendar_rules.py`

**Intent**: Zmieniać jazdy pod tą samą blokadą co umawianie, żeby nie zajęły jednego miejsca.

**Contract**: `DriveStore.move` przyjmuje przyszłą pełną godzinę z godzin otwarcia i sprawdza auto, klienta oraz wolne miejsce, pomijając przenoszoną jazdę. Odmowa ma jeden ze stałych powodów i niczego nie zmienia. Auto sprzedane po umówieniu nie blokuje przeniesienia. `DriveStore.cancel` usuwa tylko jazdę, której termin jeszcze nie minął. Obie zmiany można bezpiecznie powtórzyć.

#### 2. Odbieranie zmian

**File**: `app/calendar_sync.py`, `db/008_calendar_changes.sql`

**Intent**: Odczytać zamiar pracownika i nie pomylić go z awarią.

**Contract**: Odbiór zmian działa przed dodawaniem i czyszczeniem. `calendar_events` pamięta czas pierwszego zauważenia usunięcia oraz powód, żądany termin i czas ostatniego odrzuconego przeniesienia. Usunięcie działa po 60 sekundach, jeśli wpis nadal jest usunięty. Odrzucone przeniesienie przywraca termin z bazy i wymaga aktualnej wersji wpisu, więc nie nadpisze nowszej zmiany pracownika.

#### 3. Testy

**File**: `tests/test_calendar_sync.py`, `tests/test_drives.py`

**Intent**: Sprawdzić każdy wiersz tabeli zasad i sytuacje, które mogłyby zgubić jazdę.

**Contract**: Testy obejmują też jednoczesne umawianie i przenoszenie na tę samą godzinę, pustą listę, 404 dla wpisu i całego kalendarza, zmianę wpisu między odczytem a przywróceniem oraz zmianę czasu letniego na zimowy.

### Success Criteria:

#### Automated Verification:

- Przeniesienie i odwołanie pilnują zasad salonu, także przy jednoczesnym umawianiu: `uv run pytest tests/test_drives.py`
- Każda zasada zmian w kalendarzu ma test, a awaria Google niczego nie odwołuje: `uv run pytest tests/test_calendar_sync.py`
- Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Przeniesienie zmyślonej jazdy w kalendarzu zmienia jej termin w bazie, a przeniesienie na zajętą godzinę wraca na poprzednie miejsce
- Usunięcie zmyślonej jazdy zwalnia godzinę, a cofnięcie usunięcia w ciągu minuty zostawia jazdę bez zmian

**Implementation Note**: Przed startem potwierdź dwie przyjęte zasady: przywracanie niemożliwego terminu i minutę na cofnięcie usunięcia. Do prób używaj tylko zmyślonych jazd utworzonych w tym celu.

---

## Phase 4: Panel i pełna próba

### Overview

Panel pokazuje aktualny stan jazd i problemy z kalendarzem.

### Changes Required:

#### 1. Numer jazdy w rozmowie

**File**: `app/conversations.py`, `voice_agent/transcript.py`

**Intent**: Połączyć zapis rozmowy z aktualną jazdą.

**Contract**: Nowe kopie jazd mają numer jazdy. `list` i `get` zwracają aktualny termin i stan: umówiona, przeniesiona lub odwołana. Kopia bez numeru, czyli starsza rozmowa lub przykład, wygląda jak dotąd. Stan nie jest zapisywany w kopii. Rozmowa z odwołaną jazdą zostaje „Gorący”, bo klient chciał ją umówić.

#### 2. Stan kalendarza dla panelu

**File**: `app/staff_api.py`, `app/calendar_sync.py`

**Intent**: Powiedzieć o problemie bez ujawniania danych klienta na liście.

**Contract**: Chroniony adres `/api/staff/calendar` zwraca: czy kalendarz jest włączony, ile nadchodzących jazd czeka na wpis dłużej niż 5 minut, czy ostatnie udane porównanie było ponad 5 minut temu, oraz odrzucone przeniesienia z ostatnich 24 godzin z autem, obecnym terminem i powodem. Awaria bazy daje znany kod 503.

#### 3. Widok

**File**: `web/src/panel/api.ts`, `web/src/panel/Workspace.tsx`, `web/src/panel/CalendarNotice.tsx`, `web/src/panel/ConversationList.tsx`, `web/src/panel/ConversationPage.tsx`, `web/src/styles/panel.css`

**Intent**: Pokazać problem na górze, a zmianę przy właściwej rozmowie.

**Contract**: Komunikat mówi np. „2 jazd nie ma jeszcze w kalendarzu. Program próbuje ponownie.”, z poprawną odmianą liczby. Gdy nie działa cały kalendarz, dodaje, że przeniesienia i odwołania jeszcze nie dotarły. Odrzucone przeniesienie podaje auto, powód i obowiązujący termin. Bez problemu lub przy wyłączonym kalendarzu komunikatu nie ma. Jazda ma podpis „Jazda umówiona”, „Jazda przeniesiona” albo „Jazda odwołana”, a znaczenie niosą słowa, nie sam kolor. Awaria tej części nie chowa rozmów ani próśb.

#### 4. Testy i opisy

**File**: `web/e2e/panel.spec.ts`, `tests/test_staff_api.py`, `tests/test_conversations.py`, `tests/test_transcript.py`, `design/README.md`, `probe/conversation-script.md`, `README.md`

**Intent**: Utrwalić zachowanie i dać krótki scenariusz pełnej próby.

**Contract**: Testy obejmują każdy komunikat, trzy stany jazdy, stare kopie bez numeru, telefon, klawiaturę i dostępność. README przypomina, że o zmianie powiadamia klienta pracownik.

### Success Criteria:

#### Automated Verification:

- Stan kalendarza wymaga zalogowania i nie zawiera imienia ani telefonu: `uv run pytest tests/test_staff_api.py`
- Rozmowa pokazuje aktualny stan jazdy, a starsze zapisy działają jak dotąd: `uv run pytest tests/test_conversations.py tests/test_transcript.py`
- Typy, styl, testy i budowanie obu stron przechodzą: `npm run check` w `web/`
- Panel przechodzi testy na komputerze i telefonie, z klawiaturą i dostępnością: `npm run e2e` w `web/`
- Wszystkie testy Pythona i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Komunikaty i trzy stany jazdy są czytelne na komputerze i telefonie
- Jazda umówiona głosem pojawia się w kalendarzu, a jej przeniesienie i usunięcie widać w panelu
- Przy odłączonym kalendarzu jazda nadal się zapisuje, panel pokazuje zaległość, a po powrocie wpis się pojawia

**Implementation Note**: Zbuduj stronę, a potem uruchom od nowa serwer i agenta, bo rozmowa zapisuje teraz numer jazdy.

---

## Testing Strategy

### Unit Tests:

- Odpowiedzi i błędy Google, w tym brak danych w komunikacie.
- Dozwolone i odrzucone terminy, święta, dzisiejszy dzień i termin za ponad 14 dni.
- Treść wpisu i neutralny tekst przed usunięciem.

### Integration Tests:

- Jazda od zapisu przez przeniesienie i odwołanie do wyczyszczenia wpisu.
- Awaria po każdym kroku i ponowna próba bez drugiego wpisu.
- Umawianie i przenoszenie na ostatnie miejsce w tej samej chwili.

### Manual Testing Steps:

1. Umów głosem jazdę ze zmyślonym imieniem i numerem, a potem sprawdź wpis w kalendarzu.
2. Przeciągnij wpis na inną wolną godzinę i sprawdź panel.
3. Przeciągnij go na niedzielę i sprawdź, czy wraca, a panel podaje powód.
4. Usuń wpis, odczekaj dwie minuty i sprawdź „Jazda odwołana”.
5. Zapytaj agenta o zwolniony termin.

## Performance Considerations

- Umawianie głosem nie czeka na Google, więc rozmowa nie zwalnia.
- Jedno porównanie to zwykle jedno zapytanie co 30 sekund, czyli około 2900 na dobę. W fazie 1 porównaj to z bieżącymi limitami i cennikiem Calendar API.
- Zmiana w kalendarzu działa zwykle w ciągu minuty, a usunięcie w ciągu dwóch. Do tego czasu agent zna poprzedni stan. Gdy umówi zwolniony lub wybrany właśnie termin, obowiązuje kolejność zapisu w bazie.

## Migration Notes

- `007` i `008` tylko dodają tabelę i jej pola. Dotychczasowe jazdy i rozmowy się nie zmieniają.
- Po fazie 2 do kalendarza trafią też jazdy umówione wcześniej, jeśli jeszcze się nie odbyły.
- Wyłączenie kalendarza zatrzymuje też usuwanie danych z Google. README każe wtedy usunąć cały kalendarz „Jazdy próbne”. To samo dotyczy zmiany na inny kalendarz.
- Po cofnięciu kodu tabela może zostać.

## References

- Zmiana: `context/changes/staff-calendar/change.md`
- Wymagania: `context/foundation/prd.md`, US-01 i FR-009
- Roadmapa: `context/foundation/roadmap.md`, S-08
- Zapis jazd: `app/drives.py`
- Wzór zadania w tle: `app/rater.py`
- Błędy Calendar API: https://developers.google.com/workspace/calendar/api/guides/errors
- Poprzedni plan: `context/archive/2026-12-27-sales-chance-summary/plan.md`

## Progress

> Convention: `- [ ]` pending, `- [x]` done. Append ` — <commit sha>` when a step lands. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: Połączenie z kalendarzem

#### Automated

- [x] 1.1 Klient poprawnie obsługuje odpowiedzi i błędy Google, a log nie ujawnia danych: `uv run pytest tests/test_google_calendar.py tests/test_config.py` — ed374c7
- [x] 1.2 Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .` — ed374c7

#### Manual

- [x] 1.3 Kalendarz „Jazdy próbne” jest utworzony i udostępniony kontu technicznemu, a jego identyfikator jest tylko w `.env` — ed374c7
- [x] 1.4 Próba na prawdziwym kalendarzu przechodzi w całości: `uv run python -m probe.check_calendar` — ed374c7

### Phase 2: Jazdy trafiają do kalendarza

#### Automated

- [x] 2.1 Migracja działa na nowej i na istniejącej bazie: `uv run python -m app.db migrate` — 165534b
- [x] 2.2 Jazda ma dokładnie jeden wpis także po awarii i przy dwóch serwerach: `uv run pytest tests/test_calendar_sync.py` — 165534b
- [x] 2.3 7 dni po jeździe tekst wpisu jest czyszczony przed usunięciem: `uv run pytest tests/test_calendar_sync.py tests/test_cleanup.py` — 165534b
- [x] 2.4 Zwykły start serwera w testach nie łączy się z Google: `uv run pytest tests/test_calendar_sync.py tests/test_main.py` — 165534b
- [x] 2.5 Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .` — 165534b

#### Manual

- [x] 2.6 Zapisana jazda pojawia się w kalendarzu na telefonie pracownika z właściwym autem, godziną, imieniem i numerem — 165534b

### Phase 3: Zmiany w kalendarzu działają w bazie

#### Automated

- [x] 3.1 Przeniesienie i odwołanie pilnują zasad salonu, także przy jednoczesnym umawianiu: `uv run pytest tests/test_drives.py` — 3179930
- [x] 3.2 Każda zasada zmian w kalendarzu ma test, a awaria Google niczego nie odwołuje: `uv run pytest tests/test_calendar_sync.py` — 3179930
- [x] 3.3 Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .` — 3179930

#### Manual

- [x] 3.4 Przeniesienie zmyślonej jazdy w kalendarzu zmienia jej termin w bazie, a przeniesienie na zajętą godzinę wraca na poprzednie miejsce — 3179930
- [x] 3.5 Usunięcie zmyślonej jazdy zwalnia godzinę, a cofnięcie usunięcia w ciągu minuty zostawia jazdę bez zmian — 3179930

### Phase 4: Panel i pełna próba

#### Automated

- [x] 4.1 Stan kalendarza wymaga zalogowania i nie zawiera imienia ani telefonu: `uv run pytest tests/test_staff_api.py` — f8a0782
- [x] 4.2 Rozmowa pokazuje aktualny stan jazdy, a starsze zapisy działają jak dotąd: `uv run pytest tests/test_conversations.py tests/test_transcript.py` — f8a0782
- [x] 4.3 Typy, styl, testy i budowanie obu stron przechodzą: `npm run check` w `web/` — f8a0782
- [x] 4.4 Panel przechodzi testy na komputerze i telefonie, z klawiaturą i dostępnością: `npm run e2e` w `web/` — f8a0782
- [x] 4.5 Wszystkie testy Pythona i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .` — f8a0782

#### Manual

- [x] 4.6 Komunikaty i trzy stany jazdy są czytelne na komputerze i telefonie — f8a0782
- [x] 4.7 Jazda umówiona głosem pojawia się w kalendarzu, a jej przeniesienie i usunięcie widać w panelu — próba 2026-12-28, głos z syntezatora
- [x] 4.8 Przy odłączonym kalendarzu jazda nadal się zapisuje, panel pokazuje zaległość, a po powrocie wpis się pojawia — f8a0782
