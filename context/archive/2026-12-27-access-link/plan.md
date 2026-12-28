# Wejście z linku Implementation Plan

## Overview

Klient zaczyna rozmowę tylko z linku z kodem. Link pozwala na 5 rozmów i działa 14 dni. Pracownik tworzy i wyłącza linki w panelu. Jedna rozmowa trwa najwyżej 15 minut, żeby nie zużyła budżetu.

Plan powstał bez dodatkowych agentów. Kod sprawdzono bezpośrednio, a zasady przepustek w dokumentacji LiveKit.

## Current State Analysis

- `POST /api/session` (`app/main.py`) sprawdza tylko nagłówek `Origin`. Rozmowę może zacząć każdy, kto otworzy stronę.
- `create_session` (`app/session.py`) losuje pokój i wydaje do niego token LiveKit na 10 minut. Tym samym tokenem można po rozmowie otworzyć pokój jeszcze raz, a LiveKit znów wezwie agenta.
- Agent (`voice_agent/main.py`) kończy rozmowę po 60 s bez klienta. Nie ma limitu długości.
- Strona po utracie pokoju pokazuje „Połączenie przerwane”. Nie zna innego powodu końca niż błąd i własny przycisk.
- Panel ma logowanie PIN-em, sesję 12 godzin i wspólny router, który sam wymaga sesji (`app/staff_api.py`). Nie ma tam linków.

## Desired End State

Pracownik tworzy w panelu link z podpisem „Pani z targów”, kopiuje go i wysyła. Klient otwiera link, widzi, ile rozmów zostało, i zaczyna. Po piątej rozmowie, po 14 dniach albo po wyłączeniu linku widzi wyjaśnienie zamiast przycisku startu. Sam adres strony bez kodu nie zaczyna rozmowy. Pracownik zaczyna rozmowę próbną z panelu bez zużywania linków. Każda rozmowa kończy się najpóźniej po 15 minutach, z zapowiedzią i pożegnaniem.

### Key Discoveries:

- Ważność tokenu dotyczy tylko pierwszego wejścia. Połączony klient dostaje od LiveKit nowe tokeny, więc krótszy token nie psuje powrotu po zerwaniu sieci ([tokens and grants](https://docs.livekit.io/frontends/reference/tokens-grants/)).
- Sam limit na serwerze nie wystarczy, bo token można wykorzystać ponownie. Drugie sprawdzenie musi zrobić agent po nazwie pokoju, zanim uruchomi płatne usługi.
- Ciasteczko panelu ma ścieżkę `/api/staff`, więc przeglądarka nie wyśle go do `/api/session`. Rozmowa próbna potrzebuje własnego adresu pod `/api/staff`.
- Część adresu po `#` nie trafia do serwera, więc kod nie zostanie w jego logu.
- `app/staff.py` ma gotowe wzory: `private_transaction`, losowy token i `hash_token`.
- `web/src/conversation/livekit.ts` prosi o mikrofon przed rozmową z serwerem, więc brak zgody na mikrofon nie zajmuje miejsca.
- Wypowiedzi przez `session.say` omijają model AI, więc zapowiedź i pożegnanie mają zawsze tę samą treść.
- Panel używa adresów po `#` (`web/src/panel/address.ts`), więc zakładka linków może mieć własny.

## What We're NOT Doing

- Nie publikujemy strony. Aplikacja nadal działa na komputerze użytkownika, więc link nie wpuści osoby z zewnątrz.
- Aplikacja nie wysyła linków e-mailem ani SMS-em.
- Nie ma miesięcznego limitu kosztów dla wszystkich linków razem. Koszt ograniczają liczba utworzonych linków, 5 rozmów i 15 minut.
- Liczby rozmów i dni nie można zmienić dla jednego linku. Wyłączonego linku nie można włączyć ponownie.
- Panel nie pokazuje, z którego linku pochodzi rozmowa.
- Próby w terminalu nie wymagają linku i nie mają limitu długości.

## Implementation Approach

Najpierw powstaje limit długości, bo działa niezależnie od linków. Potem linki w bazie i panelu, jeszcze bez wpływu na rozmowę. Wejście bez kodu znika na końcu, w jednym etapie dla strony, serwera i agenta. Po każdym etapie aplikacja działa.

Rozmowa zajmuje miejsce w dwóch krokach: serwer je rezerwuje, a agent zalicza po dołączeniu. Rezerwacja bez agenta sama wygasa.

### Zasady linku

| Sytuacja | Co się dzieje |
|---|---|
| Asystent dołączył do klienta | Rozmowa się liczy |
| Brak mikrofonu | Nic nie zajmuje miejsca |
| Klient lub asystent się nie połączył | Miejsce wraca po najwyżej 4 minutach |
| Wolne miejsca są tylko zarezerwowane | Strona prosi, żeby spróbować za kilka minut |
| Link wygasł lub został wyłączony w trakcie rozmowy | Rozmowa może się dokończyć |
| Powrót po zerwaniu sieci do 60 s | Ta sama rozmowa, liczy się raz |
| Połączenie od nowa po dłuższej przerwie | Następna rozmowa z limitu |
| Drugie użycie tego samego tokenu po rozmowie | Agent odmawia i zamyka pokój |

- 14 dni liczy się od utworzenia linku.
- Link i podpis znikają z bazy 7 dni po wygaśnięciu lub wyłączeniu, zależnie od tego, co było wcześniej.

## Critical Implementation Details

- **Równe starty.** Rezerwacja blokuje wiersz linku na czas sprawdzenia i zapisu. Liczą się rozmowy zaliczone oraz ważne rezerwacje. Bez blokady dwa starty naraz przekroczyłyby 5 rozmów.
- **Zaliczenie przed kosztem.** Agent zalicza rozmowę po wejściu do pokoju z klientem, a przed `session.start`. Gdy rezerwacji nie ma, wygasła, była już użyta albo baza nie działa, zamyka pokój bez powitania.
- **Czasy.** Token działa 2 minuty, a rezerwacja 4. Zapas obejmuje dołączenie agenta i małe różnice zegarów. Rezerwacja nie może wygasnąć przed tokenem.
- **Limit a zapis.** Pożegnanie nie przerywa zapisu, który już trwa. Dopiero po nim agent mówi, czy dane zostały zapisane. Jeśli pożegnanie się zawiesi, rozmowa i tak kończy się 30 sekund po limicie.
- **Kolejność uruchomienia etapu 3.** Najpierw zatrzymaj starego agenta i stronę, zbuduj stronę, a potem uruchom oba programy. Stary agent nie sprawdza rezerwacji, więc nie zaliczałby rozmów.

## Phase 1: Limit 15 minut

### Overview

Każda rozmowa w przeglądarce kończy się najpóźniej po 15 minutach, spokojnie i z jasnym komunikatem.

### Changes Required:

#### 1. Zegar rozmowy

**File**: `voice_agent/time_limit.py`, `voice_agent/main.py`

**Intent**: Uprzedzić klienta minutę przed końcem i zamknąć rozmowę na czas.

**Contract**: Czas liczy się od początku powitania i nie zatrzymuje się przy zerwaniu sieci. Po 14 minutach agent czeka na chwilę ciszy, najwyżej 20 sekund, i uprzedza o ostatniej minucie. Po 15 minutach żegna się tekstem, którego nie można przerwać, i kończy sesję. Najpóźniej po 15 minutach i 30 sekundach sesja kończy się bez względu na stan głosu. Wcześniejszy koniec rozmowy wyłącza zegar. Zapis rozmowy działa jak przy zwykłym końcu.

#### 2. Pożegnanie zgodne ze stanem danych

**File**: `voice_agent/agent.py`, `voice_agent/prompt.py`

**Intent**: Nie zostawić klienta w przekonaniu, że niepotwierdzona jazda lub prośba jest zapisana.

**Contract**: Gdy dane czekają na potwierdzenie, pożegnanie mówi, że nie zostały zapisane. W pozostałych przypadkach jest neutralne. Od początku pożegnania agent nie przyjmuje nowych zapisów ani przycisku „Umów jazdę”. Zapis rozpoczęty wcześniej może się dokończyć.

#### 3. Powód końca na stronie

**File**: `voice_agent/cards.py`, `web/src/conversation/livekit.ts`, `web/src/conversation/conversation.ts`, `web/src/conversation/screen.ts`, `web/src/conversation/scripted.ts`

**Intent**: Pokazać zakończoną rozmowę zamiast awarii połączenia.

**Contract**: Agent przed zamknięciem wysyła stronie wiadomość RPC `endConversation` z powodem `time_limit`. Strona pokazuje „Rozmowa zakończona” i wyjaśnia, że rozmowa może trwać 15 minut. Nieznany powód jest odrzucany. Brak odpowiedzi strony nie opóźnia zamknięcia ponad limit. Zniknięcie pokoju bez tej wiadomości nadal oznacza przerwane połączenie.

#### 4. Testy i opis

**File**: `tests/test_time_limit.py`, `tests/test_main.py`, `tests/test_agent.py`, `tests/test_cards.py`, `web/src/conversation/livekit.test.ts`, `web/e2e/screen.spec.ts`, `README.md`

**Intent**: Sprawdzić czas bez czekania 15 minut.

**Contract**: Testy podają własne, krótkie czasy. Obejmują mówiącego klienta, trwający zapis, dane do potwierdzenia, zawieszony głos i wcześniejszy koniec. Nie powstaje ustawienie, które wyłącza limit.

### Success Criteria:

#### Automated Verification:

- Agent uprzedza, żegna się i kończy na czas, także przy zawieszonym głosie: `uv run pytest tests/test_time_limit.py tests/test_main.py`
- Pożegnanie zgadza się ze stanem danych, a trwający zapis się kończy: `uv run pytest tests/test_agent.py tests/test_time_limit.py`
- Strona odróżnia limit czasu od awarii: `npm run check` i `npm run e2e` w `web/`
- Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- W rozmowie z limitem skróconym tylko na czas próby zapowiedź i pożegnanie brzmią naturalnie, a strona pokazuje właściwy koniec

**Implementation Note**: Po próbie przywróć 15 minut i uruchom agenta ponownie. Poczekaj na potwierdzenie użytkownika przed fazą 2.

---

## Phase 2: Linki w panelu

### Overview

Pracownik tworzy, kopiuje i wyłącza linki. Rozmowa jeszcze ich nie wymaga, o czym panel uprzedza do końca fazy 3.

### Changes Required:

#### 1. Linki i wejścia w bazie

**File**: `db/009_access_links.sql`

**Intent**: Pamiętać linki oraz to, które rozmowy zajęły w nich miejsce.

**Contract**: Tabela `access_links`: numer, podpis, unikalny skrót kodu, czas utworzenia, wygaśnięcia i wyłączenia. Tabela `conversation_entries`: nazwa pokoju jako klucz główny, numer linku, koniec rezerwacji i czas zaliczenia. Pusty numer linku oznacza rozmowę próbną. Usunięcie linku usuwa jego wejścia. Sam kod nie trafia do bazy.

#### 2. Zasady linków

**File**: `app/links.py`

**Intent**: Mieć jedno miejsce, które wie, czy link działa i ile rozmów zostało.

**Contract**: `LinkStore` tworzy link, wypisuje linki, wyłącza link i sprawdza kod. Kod ma co najmniej 128 losowych bitów i jest zwracany tylko przy tworzeniu. Podpis ma od 1 do 60 znaków. Link ma jeden stan: działa, wykorzystany, wygasł albo wyłączony. Limit 5 rozmów i 14 dni to stałe w tym pliku. Kod i podpis nie są widoczne w opisie obiektu ani w logu.

#### 3. Adresy panelu

**File**: `app/staff_api.py`, `web/src/panel/api.ts`

**Intent**: Udostępnić linki tylko zalogowanej osobie.

**Contract**: `GET /api/staff/links` zwraca listę bez kodów, `POST /api/staff/links` tworzy link i jako jedyny zwraca kod, a `PUT /api/staff/links/{id}/disabled` wyłącza link i można go powtórzyć. Adresy należą do `router`, więc wymagają sesji. Zmiany wymagają też `require_our_page`. Awaria bazy daje 503.

#### 4. Zakładka „Linki”

**File**: `web/src/panel/LinksPage.tsx`, `web/src/panel/Workspace.tsx`, `web/src/panel/ConversationList.tsx`, `web/src/panel/address.ts`, `web/src/styles/panel.css`

**Intent**: Dać pracownikowi prostą obsługę linków na komputerze i telefonie.

**Contract**: Zakładka ma adres `#/linki`. Formularz pyta tylko o podpis. Po utworzeniu widać pełny link, przycisk „Kopiuj” i informację, że później nie da się go pokazać. Gdy przeglądarka nie pozwala kopiować, link można zaznaczyć. Lista pokazuje podpis, stan, liczbę pozostałych rozmów i datę końca. Wyłączenie wymaga drugiego kliknięcia. Adres linku powstaje z adresu otwartego panelu i ma postać `/#kod=…`. Przy `127.0.0.1` lub `localhost` panel uprzedza, że link zadziała tylko na tym komputerze. Awaria listy linków nie chowa rozmów.

#### 5. Usuwanie i testy

**File**: `app/cleanup.py`, `tests/test_links.py`, `tests/test_staff_api.py`, `tests/test_cleanup.py`, `web/src/panel/api.test.ts`, `web/e2e/panel.spec.ts`, `README.md`

**Intent**: Nie trzymać podpisów z danymi klientów dłużej, niż trzeba.

**Contract**: Sprzątanie usuwa link 7 dni po wygaśnięciu lub wyłączeniu, a rozmowę próbną z tabeli wejść po dobie. Awaria tego kroku nie zatrzymuje pozostałych. Zrzuty i testy używają zmyślonych podpisów.

### Success Criteria:

#### Automated Verification:

- Migracja działa na nowej i na istniejącej bazie: `uv run python -m app.db migrate` oraz `uv run pytest tests/test_db.py`
- Linki mają właściwy stan na granicy 5 rozmów i 14 dni, a kod nie trafia do bazy ani logu: `uv run pytest tests/test_links.py`
- Bez sesji lub z obcej strony nie można czytać ani zmieniać linków: `uv run pytest tests/test_staff_api.py`
- Stare linki i podpisy znikają na czas: `uv run pytest tests/test_cleanup.py`
- Zakładka działa na komputerze i telefonie, także bez dostępu do schowka: `npm run check` i `npm run e2e` w `web/`
- Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Pracownik tworzy, kopiuje i wyłącza link w panelu, a zakładka jest czytelna na komputerze i telefonie

**Implementation Note**: Przed próbą uruchom migrację i stronę ponownie. Poczekaj na potwierdzenie użytkownika przed fazą 3.

---

## Phase 3: Wejście tylko z linku

### Overview

Bez ważnego linku lub sesji panelu rozmowa się nie zaczyna. Limitu pilnują serwer i agent.

### Changes Required:

#### 1. Rezerwacja na serwerze

**File**: `app/links.py`, `app/session.py`, `app/main.py`

**Intent**: Wydać token tylko wtedy, gdy link ma wolne miejsce.

**Contract**: `POST /api/session` przyjmuje kod w treści żądania i nadal sprawdza `Origin`. Rezerwacja powstaje w jednej transakcji przed wydaniem tokenu. Odmowa ma stały powód: `invalid`, `expired`, `used_up` albo `busy`. Wyłączony i nieznany link dają `invalid`. Brak bazy daje 503. `POST /api/link` zwraca stan kodu i liczbę pozostałych rozmów bez zajmowania miejsca. Odpowiedzi mają `no-store`, a błąd nie powtarza kodu. Token działa 2 minuty, rezerwacja 4.

#### 2. Zaliczenie przez agenta

**File**: `voice_agent/main.py`, `app/links.py`

**Intent**: Policzyć tylko rozmowę, w której asystent dołączył, i odrzucić ponowne użycie tokenu.

**Contract**: `LinkStore.claim(room)` zalicza ważną rezerwację dokładnie raz. Agent robi to według zasad z „Critical Implementation Details”. Gdy klient wyszedł, zanim agent dołączył, rozmowa się nie liczy. Odmowa zamyka pokój, nie uruchamia mowy ani modelu i nie tworzy zapisu rozmowy. Próba w terminalu pomija ten krok.

#### 3. Strona klienta

**File**: `web/src/conversation/access.ts`, `web/src/conversation/livekit.ts`, `web/src/conversation/screen.ts`, `web/src/App.tsx`, `web/src/components/Start.tsx`, `web/src/main.tsx`

**Intent**: Powiedzieć klientowi od razu, czy może zacząć, zanim zapyta o mikrofon.

**Contract**: Strona czyta kod po `#` i zostawia go w adresie, żeby działało odświeżenie. Zmiana kodu w tej samej karcie sprawdza link od nowa, ale nie przerywa trwającej rozmowy. Przy ważnym linku widać liczbę pozostałych rozmów. Osobne komunikaty mają: brak kodu, link niedziałający, wygasły, wykorzystany, chwilowo zajęty oraz brak połączenia z serwerem. Tylko dwa ostatnie mają przycisk ponownej próby. Po każdej rozmowie stan sprawdzany jest ponownie, więc po piątej nie ma przycisku nowej rozmowy. Kod nie trafia do konsoli.

#### 4. Rozmowa próbna z panelu

**File**: `app/staff_api.py`, `web/src/panel/Workspace.tsx`, `web/src/panel/ConversationList.tsx`, `web/src/conversation/access.ts`

**Intent**: Pozwolić zalogowanej osobie testować bez zużywania linków.

**Contract**: Przycisk „Rozmowa próbna” otwiera `/#proba`. Ta strona prosi o token przez `POST /api/staff/session`, który wymaga sesji panelu i `require_our_page`. Bez sesji strona odsyła do logowania. Rozmowa próbna ma ten sam limit 15 minut, jednorazowe zaliczenie i zapis w panelu co zwykła.

#### 5. Testy i opis

**File**: `tests/test_links.py`, `tests/test_session.py`, `tests/test_main.py`, `tests/test_staff_api.py`, `web/src/conversation/access.test.ts`, `web/src/conversation/livekit.test.ts`, `web/src/App.test.tsx`, `web/e2e/screen.spec.ts`, `web/e2e/panel.spec.ts`, `README.md`, `probe/browser-script.md`

**Intent**: Udowodnić limit przy równych startach i opisać nowy sposób wejścia.

**Contract**: Test na prawdziwej bazie testowej uruchamia wiele startów naraz i nigdy nie przekracza 5 miejsc. Instrukcje prowadzą przez panel, bo sam adres strony już nie zaczyna rozmowy. Znika uprzedzenie z fazy 2, że linki jeszcze nie są wymagane.

### Success Criteria:

#### Automated Verification:

- Równe starty nie przekraczają 5 rozmów, a niewykorzystana rezerwacja wraca: `uv run pytest tests/test_links.py`
- Bez ważnego kodu serwer nie wydaje tokenu, a odpowiedź i log nie zawierają kodu: `uv run pytest tests/test_session.py tests/test_main.py`
- Agent zalicza rozmowę raz, a przy odmowie nie uruchamia płatnych usług: `uv run pytest tests/test_main.py`
- Rozmowa próbna wymaga sesji panelu i nie zużywa linku: `uv run pytest tests/test_staff_api.py tests/test_links.py`
- Każdy stan linku ma właściwy ekran na komputerze i telefonie: `npm run check` i `npm run e2e` w `web/`
- Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Rozmowa z nowego linku działa i zmniejsza liczbę pozostałych o jeden, także po krótkim zerwaniu sieci
- Rozmowa próbna z panelu działa i nie zmienia liczby rozmów w linkach
- Wyłączony link i sam adres strony pokazują jasny komunikat i nie zaczynają rozmowy

**Implementation Note**: Zachowaj kolejność uruchomienia z „Critical Implementation Details”. Do prób użyj zmyślonych danych. Po nich pokaż listę próbnych linków i zapytaj, czy je wyłączyć.

---

## Testing Strategy

### Unit Tests:

- Zegar: zapowiedź, pożegnanie, twardy koniec, wcześniejsze zamknięcie.
- Link: granice 5 rozmów i 14 dni, wyłączenie, zły kod, wygasła rezerwacja.
- Strona: każdy powód odmowy, zmiana kodu w adresie, stan po piątej rozmowie.

### Integration Tests:

- Wiele startów naraz na bazie testowej, a potem zaliczanie przez agenta.
- Ponowne użycie tokenu po zakończonej rozmowie.
- Wyłączenie linku między rezerwacją, dołączeniem agenta i końcem rozmowy.

### Manual Testing Steps:

1. Utwórz link w panelu, skopiuj go i otwórz w nowej karcie.
2. Zacznij rozmowę, na chwilę wyłącz sieć i zakończ. Sprawdź, że ubyła jedna rozmowa.
3. Wyłącz link i odśwież stronę klienta.
4. Zacznij rozmowę próbną z panelu i sprawdź, że liczniki się nie zmieniły.

## Performance Considerations

Zaliczenie to jeden zapis w lokalnej bazie przed powitaniem. Nie powinno być słyszalne. Czas do powitania porównaj z dotychczasowym.

## Migration Notes

Migracja tylko dodaje tabele i nie zmienia istniejących danych. Po fazie 3 dotychczasowy adres strony bez kodu pokazuje informację o linku. Wycofanie fazy 3 przywraca wejście bez kodu, a tabele mogą zostać.

## References

- Roadmapa: `context/foundation/roadmap.md`, S-02
- Wzór sesji i skrótów: `app/staff.py`
- Wzór planu: `context/archive/2026-12-27-staff-calendar/plan.md`
- LiveKit: [tokens and grants](https://docs.livekit.io/frontends/reference/tokens-grants/)

## Progress

> Convention: `- [ ]` pending, `- [x]` done. Append ` — <commit sha>` when a step lands. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: Limit 15 minut

#### Automated

- [x] 1.1 Agent uprzedza, żegna się i kończy na czas, także przy zawieszonym głosie — cfa1ce8
- [x] 1.2 Pożegnanie zgadza się ze stanem danych, a trwający zapis się kończy — cfa1ce8
- [x] 1.3 Strona odróżnia limit czasu od awarii — cfa1ce8
- [x] 1.4 Wszystkie testy i kontrola stylu przechodzą — cfa1ce8

#### Manual

- [x] 1.5 W rozmowie z limitem skróconym tylko na czas próby zapowiedź i pożegnanie brzmią naturalnie, a strona pokazuje właściwy koniec — cfa1ce8

### Phase 2: Linki w panelu

#### Automated

- [x] 2.1 Migracja działa na nowej i na istniejącej bazie — 7c1672c
- [x] 2.2 Linki mają właściwy stan na granicy 5 rozmów i 14 dni, a kod nie trafia do bazy ani logu — 7c1672c
- [x] 2.3 Bez sesji lub z obcej strony nie można czytać ani zmieniać linków — 7c1672c
- [x] 2.4 Stare linki i podpisy znikają na czas — 7c1672c
- [x] 2.5 Zakładka działa na komputerze i telefonie, także bez dostępu do schowka — 7c1672c
- [x] 2.6 Wszystkie testy i kontrola stylu przechodzą — 7c1672c

#### Manual

- [x] 2.7 Pracownik tworzy, kopiuje i wyłącza link w panelu, a zakładka jest czytelna na komputerze i telefonie — 7c1672c

### Phase 3: Wejście tylko z linku

#### Automated

- [x] 3.1 Równe starty nie przekraczają 5 rozmów, a niewykorzystana rezerwacja wraca — 52e278f
- [x] 3.2 Bez ważnego kodu serwer nie wydaje tokenu, a odpowiedź i log nie zawierają kodu — 52e278f
- [x] 3.3 Agent zalicza rozmowę raz, a przy odmowie nie uruchamia płatnych usług — 52e278f
- [x] 3.4 Rozmowa próbna wymaga sesji panelu i nie zużywa linku — 52e278f
- [x] 3.5 Każdy stan linku ma właściwy ekran na komputerze i telefonie — 52e278f
- [x] 3.6 Wszystkie testy i kontrola stylu przechodzą — 52e278f

#### Manual

- [x] 3.7 Rozmowa z nowego linku działa i zmniejsza liczbę pozostałych o jeden, także po krótkim zerwaniu sieci — 52e278f
- [x] 3.8 Rozmowa próbna z panelu działa i nie zmienia liczby rozmów w linkach — próba 2026-12-28, głos z syntezatora
- [x] 3.9 Wyłączony link i sam adres strony pokazują jasny komunikat i nie zaczynają rozmowy — 52e278f
