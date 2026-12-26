# Panel pracownika z zapisem rozmowy Implementation Plan

## Overview

Pracownik loguje się hasłem do panelu, widzi listę zakończonych rozmów i czyta wybraną. Zapisy z danymi klientów znikają po 7 dniach. To element S-05 z roadmapy (US-04, FR-007, FR-008).

## Current State Analysis

- Zapis rozmowy to plik JSONL w `probe-results/sessions` (`voice_agent/metrics.py`, `SessionRecorder`). Służy pomiarom: nie ma godziny wypowiedzi, znaku końca rozmowy ani związku z umówioną jazdą.
- Baza ma auta i jazdy (`db/001_cars.sql`, `db/002_trial_drives.sql`), a nie ma rozmów.
- Projekt nie ma logowania. `POST /api/session` w `app/main.py` sprawdza tylko adres strony (`Origin`).
- Sprzątanie w `app/cleanup.py` usuwa teksty z plików i stare jazdy: przy starcie strony, co 24 godziny i na początku każdej rozmowy.
- Strona ma jeden ekran klienta (`web/index.html`, `web/src/main.tsx`), który wczytuje bibliotekę LiveKit. Serwer podaje zbudowaną stronę z `web/dist` jako ostatnią trasę.

## Desired End State

Pod adresem `/panel/` pracownik wpisuje hasło i widzi rozmowy z ostatnich 7 dni, od najnowszej. Po otwarciu rozmowy czyta wszystkie wypowiedzi z godzinami, a przy umówionej jeździe także auto, termin, imię i cały numer. Bez hasła nie da się odczytać niczego. Rozmowa starsza niż 7 dni nie jest widoczna i znika z bazy. Zestaw zmyślonych przykładów można wgrać jednym poleceniem przed spotkaniem.

### Key Discoveries:

- Po zakończeniu rozmowy LiveKit uruchamia wszystkie funkcje końcowe równocześnie, razem z zamykaniem sesji (`livekit/agents/ipc/job_proc_lazy_main.py`, `asyncio.gather`). Zapis nie może więc zakładać, że ostatnia wypowiedź już dotarła.
- Na całe zamknięcie agent ma domyślnie 10 sekund (`shutdown_process_timeout` w `livekit/agents/worker.py`).
- `ChatMessage` ma `created_at` i `interrupted`, a przerwana wypowiedź zawiera tylko tę część, którą klient usłyszał ([dokumentacja](https://docs.livekit.io/agents/logic/turns/)).
- `DriveStore.save` zwraca zapisaną jazdę z numerem auta, terminem, imieniem i telefonem (`app/drives.py`). Powtórzony zapis zwraca tę samą.
- Vite 8 buduje kilka stron naraz przez ustawienie `input`, a plik `web/panel/index.html` trafia do `dist/panel/index.html` ([dokumentacja](https://github.com/vitejs/vite/blob/main/docs/guide/build.md)). `StaticFiles(html=True)` podaje go pod `/panel/`.
- Uvicorn domyślnie ufa nagłówkom pośrednika tylko z tego komputera, więc przy `tailscale serve` zna prawdziwy protokół i adres klienta.
- Python ma w standardowej bibliotece `hashlib.scrypt`. Logowanie nie potrzebuje nowej zależności.

## What We're NOT Doing

- Oceny szansy sprzedaży i powodu braku rezerwacji (S-07), prośby o kontakt (S-06) oraz kalendarza (S-08).
- Kont, ról, zapraszania pracowników i odzyskiwania hasła przez e-mail.
- Podglądu rozmowy w trakcie. Panel pokazuje tylko zakończone.
- Nagrań dźwięku.
- Usuwania, edycji, wyszukiwania i eksportu rozmów w panelu.
- Przenoszenia starych plików JSONL do bazy.
- Zapisu rozmów z terminala. Do panelu trafiają tylko rozmowy z przeglądarki.
- Linku do panelu na stronie klienta.
- Kodów dostępu i limitów dla klientów (S-02).

## Implementation Approach

Agent zbiera wypowiedzi w pamięci i zapisuje całą rozmowę jedną transakcją, gdy się skończy. Dzięki temu w bazie są tylko zakończone rozmowy. Panel to osobna strona, która czyta je przez adresy `/api/staff/…` chronione sesją. Pliki JSONL zostają bez zmian do pomiarów.

```
rozmowa ──► wypowiedzi i jazdy w pamięci ──► koniec ──► tabela conversations
                                                              │
hasło ──► sesja 12 h (ciasteczko) ──► /api/staff ◄────────────┤
                                          │                   ▼
                                       /panel/        po 7 dniach znika
```

### Reguły panelu

| Sytuacja | Zasada |
|---|---|
| Co trafia na listę | Zakończona rozmowa, w której klient powiedział choć jedno zdanie, także urwana. Bez słowa klienta nic się nie zapisuje. |
| Kolejność | Od ostatnio zakończonej. |
| Wiersz listy | Dzień i godzina rozpoczęcia, długość, pierwsze zdanie klienta, umówione jazdy (auto i termin) albo „Bez umówionej jazdy”. Bez imienia i numeru z rezerwacji. |
| Numer w pierwszym zdaniu | Ciąg dziewięciu cyfr zastępuje „[numer]”. Dotyczy tylko listy. |
| Otwarta rozmowa | Wszystkie wypowiedzi z godziną i podpisem „Klient” albo „Asystent AI”. Przerwana ma napis „przerwane”. Przy jeździe: auto, termin, imię i cały numer. |
| 7 dni | Liczone od końca rozmowy. Po tym czasie panel jej nie pokazuje, nawet jeśli codzienne sprzątanie jeszcze nie ruszyło. |
| Przykład | Ma napis „Przykład” na liście i w rozmowie. Nie znika po 7 dniach. |
| Sesja | 12 godzin od zalogowania, bez przedłużania. „Wyloguj” kończy ją od razu na serwerze. |
| PIN | Dokładnie 4 cyfry. Decyzja z 26 grudnia 2026: logowanie służy do pokazu, a aplikacja nie jest publikowana. Przed publikacją w internecie trzeba wrócić do długiego hasła. „Hasło” w dalszej części planu oznacza ten PIN. |
| Błędne hasło | Po 5 próbach z jednego adresu blokada tego adresu na 15 minut. Zalogowani pracują dalej. |
| Zmiana hasła | Kończy wszystkie sesje. |
| Hasło nieustawione | Logowanie jest niemożliwe, a ekran mówi, że panel nie jest jeszcze gotowy. |
| Baza nie działa | Panel mówi, że nie może teraz pokazać rozmów. Nie pokazuje pustej listy. |

## Critical Implementation Details

- **Kolejność przy końcu rozmowy:** zapis najpierw czeka na zamknięcie sesji głosowej, żeby zawierał ostatnią wypowiedź, a dopiero potem zapisuje. Idzie przed czekaniem na sprzątanie i zamknięciem puli, bo wszystko razem ma 10 sekund.
- **Jazdy w rozmowie to kopia:** rozmowa przechowuje auto, termin, imię i telefon z chwili zapisu. Dzięki temu przykłady nie zajmują terminów w prawdziwym kalendarzu, a kopia znika razem z rozmową.
- **Dane osobowe:** treść, imię i telefon nie trafiają do logów, komunikatów błędów ani `repr`. `PROBE_SAVE_TRANSCRIPT=0` wyłącza też zapis do bazy.
- **Hasło:** wpisuje je użytkownik na komputerze, w poleceniu, które nie pokazuje znaków. Nigdy nie trafia na czat, do argumentów polecenia ani do `.env`.
- **Ciasteczko:** `Secure` włącza się, gdy strona działa przez HTTPS. Na zwykłym `http://127.0.0.1` jest wyłączone, bo część przeglądarek odrzuciłaby logowanie.

## Phase 1: Zapis rozmowy

### Overview

Każda zakończona rozmowa z przeglądarki trafia do bazy i znika po 7 dniach.

### Changes Required:

#### 1. Tabela rozmów

**File**: `db/003_conversations.sql`

**Intent**: Trzymać rozmowę jako jeden wiersz, żeby zapis i usunięcie zawsze obejmowały całość.

**Contract**: Tabela `conversations`: `id`, `started_at`, `ended_at`, `messages` (jsonb, niepusta lista: `role`, `text`, `at`, `interrupted`), `drives` (jsonb, lista: `car_name`, `starts_at`, `client_name`, `phone`), `is_example` (domyślnie fałsz). Indeks po `ended_at`. Koniec nie może być przed początkiem.

#### 2. Zapis i odczyt rozmów

**File**: `app/conversations.py`, `tests/test_conversations.py`

**Intent**: Dać agentowi, panelowi i sprzątaniu jedno miejsce do pracy z rozmowami.

**Contract**: `ConversationStore(pool)` z metodami: zapis, lista, jedna rozmowa po `id`, usunięcie starych. Lista i odczyt dostają bieżący czas i pomijają rozmowy starsze niż 7 dni, chyba że są przykładami. Lista nie zwraca imienia, telefonu ani pełnej treści. Awaria bazy daje jeden wyjątek bez treści, tak jak `DrivesUnavailable`. Pola z danymi klienta mają `repr=False`.

#### 3. Zbieranie wypowiedzi i jazd

**File**: `voice_agent/transcript.py`, `voice_agent/main.py`, `tests/test_transcript.py`

**Intent**: Zebrać to, co naprawdę padło, i zapisać po końcu rozmowy.

**Contract**: Osobna klasa słucha `conversation_item_added`, a jazdy dostaje przez nakładkę na `DriveStore.save` zgodną z protokołem `Drives`. Pomija puste teksty i role inne niż klient i asystent. Ta sama jazda zapisana dwa razy jest na liście raz. Zapis następuje raz, tylko gdy klient coś powiedział. Błąd bazy trafia do logu bez treści i nie zatrzymuje zamykania. `SessionRecorder` się nie zmienia.

#### 4. Usuwanie po 7 dniach

**File**: `app/cleanup.py`, `tests/test_cleanup.py`

**Intent**: Dołączyć rozmowy do istniejącego sprzątania.

**Contract**: `clean_up` usuwa rozmowy, od których końca minęło ponad 7 dni, bez przykładów. Błąd jednego kroku nie zatrzymuje pozostałych.

### Success Criteria:

#### Automated Verification:

- Migracja działa na nowej i na istniejącej bazie: `uv run python -m app.db migrate`
- Zapisana rozmowa ma ostatnią wypowiedź także wtedy, gdy klient rozłączył się w trakcie zdania agenta
- Rozmowa bez słowa klienta nie powstaje, a urwana po jednym zdaniu powstaje
- Jazda umówiona w rozmowie jest w jej zapisie dokładnie raz
- Rozmowa sprzed 6 dni jest widoczna, a sprzed 8 dni nie jest widoczna i znika z bazy; przykład zostaje
- Wyłączona baza nie zatrzymuje końca rozmowy, a log nie zawiera treści, imienia ani numeru
- Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Testy na GitHubie są zielone po wysłaniu zmian za zgodą użytkownika

**Implementation Note**: Po testach automatycznych zatrzymaj się i poczekaj na zgodę użytkownika na zapis i następną część.

---

## Phase 2: Logowanie i dostęp do danych

### Overview

Serwer oddaje rozmowy tylko po zalogowaniu hasłem.

### Changes Required:

#### 1. Konto i sesje

**File**: `db/004_staff.sql`, `app/staff.py`, `tests/test_staff.py`

**Intent**: Trzymać jedno hasło i czynne sesje tak, żeby odczyt bazy nie ujawnił ani hasła, ani ciasteczka.

**Contract**: Tabela `staff_account` ma najwyżej jeden wiersz z solą i skrótem scrypt. Tabela `staff_sessions` ma skrót losowego tokenu i czas wygaśnięcia. `app/staff.py` ustawia hasło, sprawdza je, tworzy, sprawdza i kończy sesję. Porównanie skrótów ma stały czas. Ustawienie hasła i usunięcie wszystkich sesji to jedna transakcja. Wygasłe sesje usuwa sprzątanie.

#### 2. Polecenie ustawiające hasło

**File**: `app/staff.py`, `README.md`

**Intent**: Pozwolić użytkownikowi ustawić hasło samemu, bez pokazywania go komukolwiek.

**Contract**: `uv run python -m app.staff set-pin` pyta dwa razy bez pokazywania znaków. Wymaga 4 cyfr i zgodności obu wpisów. Hasła nie przyjmuje w argumencie.

#### 3. Ochrona przed zgadywaniem

**File**: `app/staff.py`, `tests/test_staff.py`

**Intent**: Zatrzymać zgadywanie hasła i przeciążanie komputera liczeniem skrótów.

**Contract**: Licznik błędów na adres klienta jest w pamięci serwera i ma stały limit rozmiaru. Szósta próba w ciągu 15 minut dostaje kod 429 bez liczenia skrótu. Skróty liczą się po jednym, poza główną pętlą serwera. Udane logowanie zeruje licznik adresu.

#### 4. Adresy panelu

**File**: `app/staff_api.py`, `app/main.py`, `tests/test_staff_api.py`

**Intent**: Dać stronie panelu tylko to, czego potrzebuje, i zamknąć resztę.

**Contract**: `POST /api/staff/login`, `POST /api/staff/logout`, `GET /api/staff/conversations`, `GET /api/staff/conversations/{id}`. Sesję sprawdza jedna zależność całego routera, a wyjątkiem jest tylko logowanie. Oba `POST` wymagają `Origin` z `load_allowed_origins()`. Ciasteczko: `HttpOnly`, `SameSite=Strict`, ścieżka `/api/staff`, 12 godzin. Kody: 401 bez sesji lub przy złym haśle, 404 dla nieznanej albo starej rozmowy, 429 przy blokadzie, 503 przy awarii bazy lub braku hasła. Każda odpowiedź ma `Cache-Control: no-store`. Adresy są zarejestrowane przed stroną z `web/dist`.

### Success Criteria:

#### Automated Verification:

- Bez ciasteczka, ze zmyślonym, wygasłym i wylogowanym ciasteczkiem każdy adres z rozmowami zwraca 401
- Test przechodzi po wszystkich adresach `/api/staff` i pilnuje, że nowy adres bez sesji też zwraca 401
- Logowanie z obcej strony jest odrzucone, a po 5 błędnych próbach szósta dostaje 429 także z dobrym hasłem
- Sesja działa 11 godzin i 59 minut, a po 12 godzinach już nie
- Zmiana hasła kończy wszystkie sesje
- W bazie, logach i odpowiedziach nie ma hasła ani tokenu
- Lista nie zawiera imienia ani numeru z rezerwacji
- Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Użytkownik ustawia hasło na swoim komputerze poleceniem z README

**Implementation Note**: Ustawienie hasła wymaga komputera, więc może poczekać do części 4. Reszta nie zależy od niego.

---

## Phase 3: Ekrany panelu

### Overview

Pracownik loguje się i czyta rozmowy na komputerze i telefonie.

### Changes Required:

#### 1. Osobna strona panelu

**File**: `web/panel/index.html`, `web/src/panel/main.tsx`, `web/vite.config.ts`, `tests/test_web_build.py`

**Intent**: Oddzielić panel od strony klienta, żeby żadna nie wczytywała kodu drugiej.

**Contract**: Vite dostaje dwa wejścia. Panel działa pod `/panel/`, w `npm run dev` i po zbudowaniu. Nie wczytuje biblioteki LiveKit. Strona ma `noindex`. Otwarta rozmowa ma własny adres po znaku `#`, więc działa przycisk wstecz i odświeżenie. Bez nowej biblioteki do adresów.

#### 2. Połączenie z serwerem

**File**: `web/src/panel/api.ts`, `web/src/panel/api.test.ts`

**Intent**: Zebrać w jednym miejscu pytania do serwera i znaczenie błędów.

**Contract**: Osobne wyniki: dane, brak sesji, zablokowane próby, brak rozmowy, awaria. Kod 401 na dowolnym ekranie wraca do logowania i usuwa rozmowy z pamięci strony. Nic nie trafia do pamięci przeglądarki (`localStorage`, `sessionStorage`).

#### 3. Logowanie, lista i rozmowa

**File**: `web/src/panel/`, `web/src/styles/panel.css`, `design/README.md`

**Intent**: Pokazać rozmowy spokojnie i czytelnie, w stylu „jasny premium”.

**Contract**: Logowanie ma jedno pole hasła z podpowiedzią dla menedżera haseł i jasny błąd. Od 900 px lista stoi po lewej, a rozmowa po prawej. Na telefonie są to dwa ekrany z przyciskiem powrotu. Jazda z imieniem i numerem jest nad wypowiedziami, a numer w trójkach jest linkiem do dzwonienia. Osobne stany: wczytywanie, pusta lista, brak rozmowy, awaria z „Spróbuj ponownie”. Daty są w czasie Europe/Warsaw niezależnie od ustawień telefonu. Kolory i rozmiary tylko z `tokens.css`. Nowe zasady trafiają do `design/README.md`.

#### 4. Testy w przeglądarce

**File**: `web/e2e/panel.spec.ts`, `web/e2e/`

**Intent**: Sprawdzić panel na trzech ekranach bez prawdziwego serwera i danych.

**Contract**: Odpowiedzi serwera są podstawione i w całości zmyślone. Testy obejmują każdy stan, długą rozmowę, klawisz Tab, powrót zaznaczenia po zmianie ekranu, dostępność (axe) i błędy w konsoli.

### Success Criteria:

#### Automated Verification:

- Typy, styl, testy i budowanie obu stron przechodzą: `npm run check` w `web/`
- Panel przechodzi testy na komputerze i telefonie, z klawiaturą i dostępnością: `npm run e2e` w `web/`
- Serwer podaje zbudowany panel pod `/panel/`, a strona klienta działa jak dotąd: `uv run pytest`
- Panel nie wczytuje biblioteki LiveKit, a strona klienta nie wczytuje kodu panelu
- Po wygaśnięciu sesji i po wylogowaniu treść rozmowy znika z ekranu, także po przycisku wstecz
- Imię i numer z rezerwacji nie pojawiają się na liście

#### Manual Verification:

- Wygląd logowania, listy i rozmowy pasuje użytkownikowi na zrzutach z komputera i telefonu

**Implementation Note**: Po testach automatycznych zatrzymaj się, dołącz zrzuty i poczekaj na zgodę użytkownika.

---

## Phase 4: Przykłady i próba

### Overview

Panel ma co pokazać na spotkaniu, a prawdziwa rozmowa przechodzi całą drogę.

### Changes Required:

#### 1. Zmyślone rozmowy

**File**: `app/examples.py`, `tests/test_examples.py`, `README.md`

**Intent**: Wypełnić panel przykładami, które nie zawierają danych żadnej osoby.

**Contract**: `uv run python -m app.examples` w jednej transakcji zastępuje wszystkie przykłady i nie dotyka innych rozmów. Zestaw ma cztery rozmowy: umówiona jazda, rezygnacja przez cenę, pytanie bez decyzji i rozmowa urwana. Dni liczą się od dnia uruchomienia, a terminy jazd z `app/calendar_rules.py`, więc zestaw jest zawsze świeży. Zdania z terminem układa ten sam kod co w rozmowie. Imiona, auta, ceny i numery są zmyślone, a numery to oczywiste ciągi, np. 500 100 200. Przykłady nie tworzą wpisów w `trial_drives`.

#### 2. Próba całej drogi

**File**: `probe/conversation-script.md`, `README.md`

**Intent**: Sprawdzić na żywo to, czego nie sprawdzą testy.

**Contract**: Krótka lista kroków: ustaw hasło, wgraj przykłady, przeprowadź jedną rozmowę z jazdą i jedną urwaną, otwórz panel na komputerze i telefonie. Tylko zmyślone dane.

### Success Criteria:

#### Automated Verification:

- Dwukrotne uruchomienie przykładów daje jeden zestaw i nie zmienia innych rozmów: `uv run pytest tests/test_examples.py`
- Przykłady zostają po sprzątaniu, a w kalendarzu jazd nie ma po nich śladu
- Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Prawdziwa rozmowa z jazdą jest w panelu w ciągu 15 sekund od zakończenia, a imię, numer i termin zgadzają się z potwierdzonymi
- Rozmowa urwana zamknięciem strony też jest w panelu
- Zapis zgadza się z tym, co padło w rozmowie
- Logowanie i czytanie działają na telefonie przez Tailscale
- Przykłady nadają się do pokazania na spotkaniu

---

## Testing Strategy

### Unit Tests:

- Zbieranie wypowiedzi: puste teksty, przerwanie, powtórzona jazda, brak słowa klienta.
- PIN: zła liczba znaków, inne znaki niż cyfry, niezgodne wpisy, błędny i poprawny.
- Licznik prób: granica 5 i 6, upływ 15 minut, osobne adresy, limit rozmiaru.
- Numer w pierwszym zdaniu listy, także ze spacjami i kreskami. Ceny i przebiegi zostają.

### Integration Tests:

- Baza: zapis, lista, odczyt i granica 7 dni.
- Serwer: cała droga logowanie, lista, rozmowa, wylogowanie.
- Przeglądarka: trzy ekrany z podstawionymi odpowiedziami.

### Manual Testing Steps:

1. Ustaw hasło i zaloguj się na komputerze.
2. Umów jazdę na zmyślone dane, zakończ rozmowę i otwórz ją w panelu.
3. Zamknij stronę klienta w połowie drugiej rozmowy i sprawdź, czy jest na liście.
4. Zaloguj się na telefonie, otwórz rozmowę, wróć i wyloguj się.

## Performance Considerations

Przy jednym salonie i 7 dniach lista jest krótka, więc nie ma stronicowania. Lista nie pobiera pełnych rozmów. Zapis odbywa się po rozmowie i nie wpływa na czas odpowiedzi agenta.

## Migration Notes

Dwie nowe migracje tylko dodają tabele. Wcześniejsze rozmowy zostają w plikach i nie pojawią się w panelu. Wycofanie to powrót do poprzedniego kodu; tabele mogą zostać puste. Po powrocie nic nie usuwa starych rozmów z bazy, więc trzeba je wtedy usunąć ręcznie.

## References

- Roadmapa: `context/foundation/roadmap.md`, element S-05
- Wymagania: `context/foundation/prd.md`, US-04, FR-007, FR-008
- Wzór zapisu w bazie: `app/drives.py`
- Wzór sprzątania: `app/cleanup.py`
- Wygląd: `design/README.md`

## Progress

> Convention: `- [ ]` pending, `- [x]` done. Append ` — <commit sha>` when a step lands. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: Zapis rozmowy

#### Automated

- [x] 1.1 Migracja działa na nowej i na istniejącej bazie: `uv run python -m app.db migrate` — 6271553
- [x] 1.2 Zapisana rozmowa ma ostatnią wypowiedź także wtedy, gdy klient rozłączył się w trakcie zdania agenta — 6271553
- [x] 1.3 Rozmowa bez słowa klienta nie powstaje, a urwana po jednym zdaniu powstaje — 6271553
- [x] 1.4 Jazda umówiona w rozmowie jest w jej zapisie dokładnie raz — 6271553
- [x] 1.5 Rozmowa sprzed 6 dni jest widoczna, a sprzed 8 dni nie jest widoczna i znika z bazy; przykład zostaje — 6271553
- [x] 1.6 Wyłączona baza nie zatrzymuje końca rozmowy, a log nie zawiera treści, imienia ani numeru — 6271553
- [x] 1.7 Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .` — 6271553

#### Manual

- [x] 1.8 Testy na GitHubie są zielone po wysłaniu zmian za zgodą użytkownika — 6271553

### Phase 2: Logowanie i dostęp do danych

#### Automated

- [x] 2.1 Bez ciasteczka, ze zmyślonym, wygasłym i wylogowanym ciasteczkiem każdy adres z rozmowami zwraca 401 — 2ff4f8e
- [x] 2.2 Test przechodzi po wszystkich adresach `/api/staff` i pilnuje, że nowy adres bez sesji też zwraca 401 — 2ff4f8e
- [x] 2.3 Logowanie z obcej strony jest odrzucone, a po 5 błędnych próbach szósta dostaje 429 także z dobrym hasłem — 2ff4f8e
- [x] 2.4 Sesja działa 11 godzin i 59 minut, a po 12 godzinach już nie — 2ff4f8e
- [x] 2.5 Zmiana hasła kończy wszystkie sesje — 2ff4f8e
- [x] 2.6 W bazie, logach i odpowiedziach nie ma hasła ani tokenu — 2ff4f8e
- [x] 2.7 Lista nie zawiera imienia ani numeru z rezerwacji — 2ff4f8e
- [x] 2.8 Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .` — 2ff4f8e

#### Manual

- [x] 2.9 Użytkownik ustawia hasło na swoim komputerze poleceniem z README — 5d85554

### Phase 3: Ekrany panelu

#### Automated

- [x] 3.1 Typy, styl, testy i budowanie obu stron przechodzą: `npm run check` w `web/` — 21fc001
- [x] 3.2 Panel przechodzi testy na komputerze i telefonie, z klawiaturą i dostępnością: `npm run e2e` w `web/` — 21fc001
- [x] 3.3 Serwer podaje zbudowany panel pod `/panel/`, a strona klienta działa jak dotąd: `uv run pytest` — 21fc001
- [x] 3.4 Panel nie wczytuje biblioteki LiveKit, a strona klienta nie wczytuje kodu panelu — 21fc001
- [x] 3.5 Po wygaśnięciu sesji i po wylogowaniu treść rozmowy znika z ekranu, także po przycisku wstecz — 21fc001
- [x] 3.6 Imię i numer z rezerwacji nie pojawiają się na liście — 21fc001

#### Manual

- [x] 3.7 Wygląd logowania, listy i rozmowy pasuje użytkownikowi na zrzutach z komputera i telefonu — 21fc001

### Phase 4: Przykłady i próba

#### Automated

- [x] 4.1 Dwukrotne uruchomienie przykładów daje jeden zestaw i nie zmienia innych rozmów: `uv run pytest tests/test_examples.py` — 8c4d265
- [x] 4.2 Przykłady zostają po sprzątaniu, a w kalendarzu jazd nie ma po nich śladu — 8c4d265
- [x] 4.3 Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .` — 8c4d265

#### Manual

- [x] 4.4 Prawdziwa rozmowa z jazdą jest w panelu w ciągu 15 sekund od zakończenia, a imię, numer i termin zgadzają się z potwierdzonymi — 5d85554
- [x] 4.5 Rozmowa urwana zamknięciem strony też jest w panelu — 5d85554
- [x] 4.6 Zapis zgadza się z tym, co padło w rozmowie — 5d85554
- [ ] 4.7 Logowanie i czytanie działają na telefonie przez Tailscale
- [x] 4.8 Przykłady nadają się do pokazania na spotkaniu — 5d85554
