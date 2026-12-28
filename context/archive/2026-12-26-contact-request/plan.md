# Prośba o kontakt z pracownikiem Implementation Plan

## Overview

Klient może zostawić w rozmowie prośbę o kontakt z człowiekiem. Agent proponuje ją wtedy, gdy sam nie pomoże: przy negocjacji ceny, kredycie, zostawieniu auta w rozliczeniu, zmianie jazdy, pytaniu bez odpowiedzi w danych i po dwóch niezrozumieniach z rzędu. Zbiera imię i numer, odczytuje całość i zapisuje ją dopiero po zgodzie. Pracownik widzi prośbę na górze panelu i oznacza ją jako załatwioną.

Plan powstał bez dodatkowych agentów. Kod sprawdzono bezpośrednio.

## Current State Analysis

- Agent nie ma dokąd przekazać prośby. Przy odwołaniu jazdy mówi tylko, że trzeba skontaktować się z salonem (`voice_agent/prompt.py`, „Czego nie robisz”).
- Rozmowa trafia do bazy dopiero po zakończeniu (`voice_agent/transcript.py`, `Transcript.finish`). Prośba zapisana razem z nią mogłaby przepaść przy awarii.
- Jazda próbna ma gotowy wzór: podsumowanie słowo w słowo, zgoda sprawdzana w kodzie, zapis i karta na ekranie (`voice_agent/booking.py`, `voice_agent/cards.py`).
- Panel ma listę rozmów i otwartą rozmowę. Lista odświeża się co 10 sekund i nie zawiera imion ani numerów. Jedyna zmiana, jaką dziś wysyła panel po zalogowaniu, to wylogowanie.
- Stare dane usuwa `app/cleanup.py`, każdy rodzaj osobno.

## Desired End State

Klient mówi „Chcę porozmawiać o kredycie na Mazdę 6”. Agent proponuje kontakt, pyta o imię i numer, odczytuje sprawę i dane, a po „tak” potwierdza zapis bez obietnicy terminu. W ciągu około 10 sekund prośba jest w otwartym panelu, nawet gdy rozmowa jeszcze trwa. Po jej zakończeniu z prośby można otworzyć zapis rozmowy. „Załatwione” zdejmuje prośbę z listy. Po 7 dniach prośba znika z bazy.

### Key Discoveries:

- `term_guard.is_allowed` zatrzymuje każde „zapisana”, gdy nie ma zapisanej jazdy. Zdanie o zapisanej prośbie zostałoby zamienione na pytanie o termin.
- `booking.read_answer` ma na stałe wpisane pytanie „Czy zapisać tę jazdę?” i słowa pasujące do jazdy. Trzeba to uogólnić, a nie skopiować.
- `Booking.cancel` ustawia też czekanie na dzień. Nie nadaje się do odłożenia jazdy, gdy klient przechodzi do prośby o kontakt.
- `DriveSender` wysyła jedną kartę z numerem wersji, a strona pyta o nią po przerwie w internecie. Ta sama droga może przenosić też kartę prośby.
- `PrivateRoute` zamienia awarię bazy na kod 503 tylko dla znanych wyjątków. Nowy wyjątek trzeba dopisać.
- Dialog „Jazda: prośba o odwołanie” w `probe/check_dialogs.py` pilnuje starego zachowania i wymaga zmiany. Zasada S-03 bez obietnicy kontaktu po odmowie zostaje.

## What We're NOT Doing

- Agent nie dzwoni, nie wysyła SMS-ów ani e-maili i nie łączy rozmowy z pracownikiem.
- Nie pytamy o dogodną porę kontaktu ani nie obiecujemy terminu.
- Agent nie zmienia ani nie odwołuje jazd. Panel też nie dostaje takiej funkcji, więc jazda zostaje w kalendarzu.
- Nie ma powiadomień, przypisywania prośby do osoby, notatek ani listy załatwionych próśb.
- Nie ograniczamy liczby próśb na jeden numer. Ochrona przed nadużyciami publicznej strony należy do S-02.
- Oceny szansy na sprzedaż nie ma tutaj. To S-07.

## Implementation Approach

Prośba ma własną tabelę i zapisuje się od razu po zgodzie. Z rozmową łączy się później, gdy rozmowa trafia do bazy. Panel powstaje przed rozmową, żeby agent nigdy nie przyjął prośby, której nikt nie widzi.

### Kiedy agent proponuje kontakt

| Sytuacja | Zachowanie |
|---|---|
| Klient prosi o człowieka | Od razu pyta o imię i numer |
| Negocjacja ceny, kredyt, auto w rozliczeniu | Mówi, że sam tego nie ustali, i proponuje kontakt |
| Zmiana lub odwołanie jazdy | Mówi, że sam tego nie zrobi, i proponuje przekazanie prośby. Nie mówi, że jazda jest odwołana |
| Pytanie bez odpowiedzi w danych | Mówi, że nie wie, i proponuje kontakt |
| Drugie niezrozumienie z rzędu | Proponuje kontakt zamiast trzeciego powtórzenia. Zrozumiana wypowiedź liczy od nowa. Cisza i niepełny numer się nie liczą |
| Klient odmawia kontaktu | Przyjmuje to i nie proponuje go ponownie w tej samej sprawie. Może wrócić do tematu, gdy klient sam poprosi |
| Brak pasującego auta | Bez zmian po S-03. Kontakt tylko na prośbę klienta |

### Dane i słowa

| Element | Zasada |
|---|---|
| Imię i numer | Te same reguły co przy jeździe. Gdy klient już je podał, agent nie pyta ponownie, tylko odczytuje je w podsumowaniu |
| Sprawa | Jedna linia, od 3 do 120 znaków, bez numeru telefonu. Układa ją model AI z rozmowy, np. „kredyt na Mazdę 6” |
| Podsumowanie | „Podsumowuję: prośba o kontakt, sprawa: kredyt na Mazdę 6, imię Anna, numer telefonu 500 100 200. Czy przekazać tę prośbę?” |
| Po zapisie | „Prośba zapisana. Pracownik salonu ją zobaczy, ale nie wiem, kiedy się odezwie.” |
| Awaria bazy | Agent mówi, że prośba nie została zapisana, i proponuje ponowną próbę |

## Critical Implementation Details

- **Jedna zgoda naraz.** Na „tak” czeka tylko jazda albo tylko prośba. Nowe podsumowanie jednej odkłada drugą, więc jedno „tak” nigdy nie zapisuje obu. Odłożona jazda wymaga nowego podsumowania.
- **Powtórzony zapis.** Każde podsumowanie ma własny losowy klucz, unikalny w bazie. Gdy baza zapisze prośbę, ale odpowiedź zginie, następna próba z tym samym kluczem zwraca tę samą prośbę. Ponowne sprawdzenie identycznych danych po błędzie zachowuje klucz.
- **Kolejność wdrożenia.** Najpierw migracja, potem nowa wersja serwera i agenta. Nowy kod czyta tabelę, której stara baza nie ma.

## Phase 1: Zapis prośby

### Overview

Baza przechowuje prośby, łączy je z rozmowami i usuwa po 7 dniach. Agent i panel jeszcze z tego nie korzystają.

### Changes Required:

#### 1. Tabela próśb

**File**: `db/005_contact_requests.sql`

**Intent**: Trzymać prośbę niezależnie od rozmowy, która może się jeszcze nie skończyć albo nie zapisać.

**Contract**: Tabela `contact_requests`: numer, unikalny `request_key` (uuid), `client_name`, `phone` (dziewięć cyfr), `matter` (3 do 120 znaków), `created_at`, `handled_at` (puste do załatwienia), `conversation_id` (puste, wskazuje `conversations`, przy usunięciu rozmowy staje się puste), `is_example`. Indeksy pod usuwanie po dacie i pod `conversation_id`.

#### 2. Obsługa próśb

**File**: `app/contacts.py`

**Intent**: Dać agentowi i panelowi jedno miejsce z regułami zapisu, według wzoru `DriveStore`.

**Contract**: `ContactStore(pool)` zapisuje, podaje niezałatwione z ostatnich 7 dni od najnowszej, czyta jedną, ustawia i cofa załatwienie oraz usuwa stare. Oznaczenie już załatwionej prośby nie zmienia jej czasu. Lista nie zawiera numeru telefonu. Przeterminowana prośba nie jest widoczna także przed sprzątaniem. Awaria bazy to `ContactsUnavailable`. Imię, numer i sprawa nie trafiają do logów ani opisu obiektu.

#### 3. Powiązanie z rozmową

**File**: `app/conversations.py`, `voice_agent/transcript.py`

**Intent**: Z prośby można później przejść do zapisu rozmowy.

**Contract**: `ConversationStore.save` przyjmuje numery próśb i łączy je z nową rozmową w tej samej transakcji. `Transcript` zbiera numery jak dziś jazdy, a `RecordedContacts` dopisuje każdą udaną prośbę. Brak rozmowy albo błąd jej zapisu nie usuwa prośby. Podłączenie w `main.py` należy do fazy 3.

#### 4. Usuwanie po 7 dniach

**File**: `app/cleanup.py`

**Intent**: Spełnić zasadę PRD o numerach telefonów także dla próśb.

**Contract**: `clean_up` usuwa prośby starsze niż 7 dni od `created_at`, załatwione i niezałatwione, z pominięciem przykładów. Błąd tej części nie zatrzymuje pozostałych.

#### 5. Testy bazy

**File**: `tests/test_contacts.py`, `tests/test_conversations.py`, `tests/test_cleanup.py`, `tests/test_transcript.py`

**Intent**: Sprawdzić zapis, powtórzenie, powiązanie, granicę 7 dni i awarie.

**Contract**: Testy działają na osobnej bazie testowej i używają tylko zmyślonych danych.

### Success Criteria:

#### Automated Verification:

- Migracja działa na nowej i na istniejącej bazie: `uv run python -m app.db migrate`
- Prośba zapisuje się raz także po powtórzeniu, a złe dane są odrzucane: `uv run pytest tests/test_contacts.py`
- Prośba łączy się z rozmową i zostaje, gdy rozmowa się nie zapisze lub zniknie: `uv run pytest tests/test_conversations.py tests/test_transcript.py`
- Prośby starsze niż 7 dni znikają, a przykłady i nowsze zostają: `uv run pytest tests/test_cleanup.py`
- Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Po migracji panel nadal pokazuje dotychczasowe rozmowy

**Implementation Note**: Po testach zatrzymaj się na potwierdzenie sprawdzenia ręcznego, zanim zaczniesz fazę 2.

---

## Phase 2: Panel pracownika

### Overview

Panel pokazuje prośby nad rozmowami i pozwala oznaczyć je jako załatwione. Zmyślony przykład pozwala to obejrzeć przed zmianą agenta.

### Changes Required:

#### 1. Adresy panelu

**File**: `app/staff_api.py`

**Intent**: Podać prośby zalogowanemu pracownikowi i przyjąć zmianę stanu.

**Contract**: W routerze z sesją: `GET /contacts` (numer prośby, imię, sprawa, czas, numer rozmowy, znacznik przykładu, bez telefonu), `GET /contacts/{number}` (dodatkowo telefon) i `PUT /contacts/{number}/handled` z polem `handled` typu logicznego. Zmiana wymaga też `require_our_page`. Brak prośby lub jej przeterminowanie daje 404, awaria bazy 503.

#### 2. Prośba w rozmowie

**File**: `app/conversations.py`, `web/src/panel/ConversationPage.tsx`, `web/src/panel/ConversationList.tsx`

**Intent**: Pracownik widzi w rozmowie, o co prosił klient, także po załatwieniu.

**Contract**: Otwarta rozmowa podaje połączone prośby z imieniem, numerem, sprawą i stanem „Czeka” albo „Załatwiona”. Wiersz listy ma dopisek „Prośba o kontakt”, bez imienia i numeru.

#### 3. Część „Do kontaktu”

**File**: `web/src/panel/ContactList.tsx`, `web/src/panel/Workspace.tsx`, `web/src/panel/api.ts`, style panelu

**Intent**: Prośby są pierwszą rzeczą, którą widzi pracownik.

**Contract**: Sekcja nad listą rozmów, z liczbą próśb, widoczna tylko wtedy, gdy jakaś czeka. Wiersz pokazuje imię, sprawę, dzień i godzinę oraz „Załatwione”. Po rozwinięciu pobiera i pokazuje numer z linkiem do dzwonienia oraz „Otwórz rozmowę”. Gdy rozmowy nie ma, pokazuje „Rozmowa jeszcze trwa albo nie została zapisana”. Przykład ma znacznik i numer bez linku. Po kliknięciu „Załatwione” wiersz zostaje z tekstem „Załatwione” i przyciskiem „Cofnij” do odświeżenia strony lub wyjścia z panelu. Błąd zostawia prośbę na liście i pokazuje komunikat. Prośby odświeżają się razem z rozmowami co 10 sekund, a odświeżenie nie zwija wiersza ani nie zabiera zaznaczenia. Awaria jednej listy nie ukrywa drugiej. Sekcja działa także bez żadnej rozmowy.

#### 4. Przykład

**File**: `app/examples.py`

**Intent**: Pokazać działanie bez prawdziwych danych.

**Contract**: Zmyślona rozmowa zakończona przez cenę dostaje połączoną prośbę o kontakt. Ponowne uruchomienie zastępuje tylko przykłady, w jednej transakcji, i przywraca prośbę do stanu niezałatwionego.

#### 5. Testy panelu

**File**: `tests/test_staff_api.py`, `tests/test_examples.py`, `web/e2e/panel.spec.ts`, testy w `web/src/panel/`

**Intent**: Sprawdzić dostęp, zmianę stanu, cofnięcie, błędy, klawiaturę i telefon.

**Contract**: Testy obejmują brak sesji, obcą stronę, prośbę bez rozmowy i odświeżenie w trakcie czytania.

### Success Criteria:

#### Automated Verification:

- Prośby wymagają sesji, a zmiana także naszej strony, i lista nie zawiera numeru: `uv run pytest tests/test_staff_api.py`
- Dwukrotne uruchomienie przykładów daje jeden zestaw i nie zmienia innych danych: `uv run pytest tests/test_examples.py`
- Typy, styl, testy i budowanie obu stron przechodzą: `npm run check` w `web/`
- Panel przechodzi testy na komputerze i telefonie, z klawiaturą i dostępnością: `npm run e2e` w `web/`
- Wszystkie testy Pythona i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Przykładowa prośba jest od razu widoczna i czytelna na komputerze i telefonie
- „Załatwione” i „Cofnij” działają zgodnie z oczekiwaniem pracownika

**Implementation Note**: Po testach zatrzymaj się na potwierdzenie sprawdzenia ręcznego, zanim zaczniesz fazę 3.

---

## Phase 3: Rozmowa i ekran klienta

### Overview

Agent proponuje kontakt, zbiera dane, pyta o zgodę i zapisuje prośbę. Klient widzi dane na karcie.

### Changes Required:

#### 1. Wspólna ocena zgody

**File**: `voice_agent/consent.py`, `voice_agent/booking.py`

**Intent**: Prośba i jazda mają tę samą ostrożną zasadę „tak”, bez dwóch kopii.

**Contract**: Ocena odpowiedzi przechodzi z `booking.py` do wspólnego pliku i dostaje pytanie oraz dozwolone słowa jako dane. Zachowanie jazdy się nie zmienia. „Tak, proszę przekazać” jest zgodą na prośbę, a „tak, ale…” nie jest.

#### 2. Stan prośby

**File**: `voice_agent/contact.py`

**Intent**: Pilnować w kodzie danych, zgody i jednego zapisu.

**Contract**: `ContactDesk` sprawdza dane, układa podsumowanie, powtarza je, gdy klient go nie usłyszał, i zapisuje po zgodzie. Odmowę i poprawkę oddaje modelowi z jasną wskazówką. Ten sam plik ma `MemoryContacts` do prób i terminala, z tymi samymi regułami i bez bazy.

#### 3. Narzędzia agenta

**File**: `voice_agent/agent.py`, `voice_agent/main.py`

**Intent**: Podłączyć prośbę do rozmowy.

**Contract**: Dochodzą `check_contact(name, phone, matter)` i `save_contact()`. Podsumowanie i wynik zapisu są mówione słowo w słowo. Nowe podsumowanie prośby odkłada jazdę i odwrotnie. Przycisk „Umów jazdę” odkłada prośbę. Strona korzysta z `RecordedContacts`, a terminal z `MemoryContacts`, więc próby nie trafiają do panelu. Dane narzędzi nie trafiają do logów.

#### 4. Prawdziwe zapewnienia

**File**: `voice_agent/term_guard.py`

**Intent**: Klient nie usłyszy o przekazanej prośbie ani o telefonie, którego nikt nie obiecał.

**Contract**: Zdanie o zapisanej lub przekazanej prośbie przechodzi tylko po jej zapisie. Zdanie o zapisanej jeździe nadal wymaga zapisanej jazdy. „Ktoś zadzwoni”, „oddzwonimy”, „skontaktujemy się” nie przechodzi przed zapisem, a po zapisie nie przechodzi z terminem, np. „zaraz”, „dzisiaj”, „jutro”. Pytania, przeczenia i „nie wiem, kiedy” przechodzą. Przed zapisem zastępuje je propozycja kontaktu, po odmowie „Czy mogę pomóc w czymś innym?”, a po zapisie zdanie, że termin nie jest znany. Zamiana pada najwyżej raz w odpowiedzi.

#### 5. Instrukcja agenta

**File**: `voice_agent/prompt.py`

**Intent**: Wprowadzić reguły z tabeli „Kiedy agent proponuje kontakt”.

**Contract**: Nowa część „Prośba o kontakt” oraz zmiany w trzech miejscach: stała cena, zmiana jazdy i brak informacji. Agent pyta o zgodę na kontakt, zanim poprosi o dane, chyba że klient sam o kontakt poprosił. Nie wymyśla sprawy ani danych. Reguły S-03 zostają.

#### 6. Karta klienta

**File**: `voice_agent/cards.py`, `web/src/conversation/`, `web/src/components/`, `web/src/App.tsx`, `design/README.md`

**Intent**: Klient sprawdza wzrokiem sprawę, imię i numer.

**Contract**: Droga karty jazdy przenosi jedną bieżącą kartę: jazdę albo prośbę, z jedną numeracją wersji i odświeżeniem po przerwie. Tytuły prośby to „Sprawdź prośbę” i „Prośba zapisana”. Po zapisie numer znika z ekranu i z danych strony. Po odmowie wraca karta ostatniej zapisanej jazdy, jeśli była. Czytnik ekranu ogłasza kartę raz. Układ na telefonie nie zasłania przycisków rozmowy.

#### 7. Testy i pisane rozmowy

**File**: `tests/test_contact.py`, `tests/test_{agent,booking,term_guard,cards,main,session}.py`, `probe/check_dialogs.py`, `web/e2e/screen.spec.ts`

**Intent**: Sprawdzić reguły w kodzie i zachowanie prawdziwego modelu AI.

**Contract**: Pisane rozmowy używają `MemoryContacts` i liczą zapis bez zgody albo ze złymi danymi jako błąd. Dochodzą: prośba o człowieka, negocjacja, kredyt, auto w rozliczeniu, odwołanie jazdy, pytanie bez odpowiedzi, dwa niezrozumienia z rzędu, jedno niezrozumienie, dwa niezrozumienia przedzielone zrozumianą wypowiedzią, odmowa, poprawka numeru, numer z grupą „045”, dane znane z jazdy i przejście z niepotwierdzonej jazdy do prośby. Każda idzie trzy razy.

### Success Criteria:

#### Automated Verification:

- Bez wyraźnej zgody na aktualne dane nic się nie zapisuje, a jedno „tak” zapisuje jedną rzecz: `uv run pytest tests/test_contact.py tests/test_booking.py tests/test_agent.py`
- Nieprawdziwe zapewnienia o prośbie i terminie kontaktu nie padają: `uv run pytest tests/test_term_guard.py`
- Karta prośby przechodzi testy na komputerze i telefonie, także po przerwie w internecie: `npm run check` i `npm run e2e` w `web/`
- Wszystkie pisane rozmowy przechodzą po trzy razy, z zerem zapisów bez zgody: `uv run python -m probe.check_dialogs`
- Wszystkie testy Pythona i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- W rozmowie głosowej propozycja, numer i podsumowanie brzmią naturalnie
- Prośba pojawia się w otwartym panelu w około 10 sekund, a po rozmowie otwiera jej zapis
- Agent nie obiecuje, kiedy ktoś się odezwie, i po odmowie nie wraca do tematu
- Odpowiedzi w tej rozmowie zwykle zaczynają się do 1,5 sekundy

**Implementation Note**: Po testach zatrzymaj się na potwierdzenie rozmowy na żywo. Używaj tylko zmyślonych danych.

---

## Testing Strategy

### Unit Tests:

- Granice sprawy: puste, za krótkie, za długie, kilka linii, numer telefonu w treści.
- Zgoda, odmowa, poprawka, przerwane podsumowanie i pytanie w trakcie.
- Zapewnienia o jeździe i prośbie w każdym stanie: nic, czeka, zapisane, odmowa.

### Integration Tests:

- Prośba od zapisu przez listę i powiązanie do usunięcia.
- Awaria bazy przed zapisem i po nim, z jedną prośbą po ponownej próbie.
- Lista próśb i lista rozmów z osobną awarią każdej z nich.

### Manual Testing Steps:

1. Otwórz panel na komputerze i rozpocznij rozmowę na telefonie albo w drugim oknie.
2. Zapytaj o Mazdę 6, potem powiedz „Chcę ją wziąć na kredyt”.
3. Zgódź się na kontakt, podaj „Anna” i „500 100 200”, sprawdź kartę i potwierdź.
4. Sprawdź prośbę w panelu przed końcem rozmowy, a po końcu otwórz z niej zapis.
5. W drugiej rozmowie zapytaj o rabat, odmów kontaktu i zapytaj o inne auto.
6. Kliknij „Załatwione”, potem „Cofnij”.

## Performance Considerations

- Zapis prośby działa poza główną pętlą rozmowy, jak zapis jazdy.
- Panel wysyła co 10 sekund jedno krótkie zapytanie więcej.
- Instrukcja agenta rośnie. Czas odpowiedzi trzeba porównać z wcześniejszymi rozmowami w `probe-results/sessions/`.
- Dużych zestawów pisanych rozmów nie uruchamiaj jeden po drugim. Limit Google daje wtedy fałszywe błędy.

## Migration Notes

- `005_contact_requests.sql` tylko dodaje tabelę. Dotychczasowe dane się nie zmieniają.
- Po cofnięciu kodu tabela może zostać. Stary kod jej nie używa, ale też nie usuwa z niej próśb po 7 dniach, więc przy trwałym cofnięciu trzeba je usunąć za zgodą właściciela.
- Po wdrożeniu fazy 3 trzeba uruchomić agenta od nowa i odświeżyć otwarte strony klienta.

## References

- Zmiana: `context/changes/contact-request/change.md`
- Wymagania: `context/foundation/prd.md`, US-03 i FR-006
- Roadmapa: `context/foundation/roadmap.md`, S-06
- Wzór zapisu i zgody: `app/drives.py`, `voice_agent/booking.py`
- Wzór panelu: `context/changes/staff-conversation-view/plan.md`
- Zachowanie bez pasującego auta: `context/archive/2026-12-26-no-match-guidance/plan.md`

## Progress

> Convention: `- [ ]` pending, `- [x]` done. Append ` — <commit sha>` when a step lands. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: Zapis prośby

#### Automated

- [x] 1.1 Migracja działa na nowej i na istniejącej bazie: `uv run python -m app.db migrate` — fe53200
- [x] 1.2 Prośba zapisuje się raz także po powtórzeniu, a złe dane są odrzucane: `uv run pytest tests/test_contacts.py` — fe53200
- [x] 1.3 Prośba łączy się z rozmową i zostaje, gdy rozmowa się nie zapisze lub zniknie: `uv run pytest tests/test_conversations.py tests/test_transcript.py` — fe53200
- [x] 1.4 Prośby starsze niż 7 dni znikają, a przykłady i nowsze zostają: `uv run pytest tests/test_cleanup.py` — fe53200
- [x] 1.5 Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .` — fe53200

#### Manual

- [x] 1.6 Po migracji panel nadal pokazuje dotychczasowe rozmowy — fe53200

### Phase 2: Panel pracownika

#### Automated

- [x] 2.1 Prośby wymagają sesji, a zmiana także naszej strony, i lista nie zawiera numeru: `uv run pytest tests/test_staff_api.py` — bba7e83
- [x] 2.2 Dwukrotne uruchomienie przykładów daje jeden zestaw i nie zmienia innych danych: `uv run pytest tests/test_examples.py` — bba7e83
- [x] 2.3 Typy, styl, testy i budowanie obu stron przechodzą: `npm run check` w `web/` — bba7e83
- [x] 2.4 Panel przechodzi testy na komputerze i telefonie, z klawiaturą i dostępnością: `npm run e2e` w `web/` — bba7e83
- [x] 2.5 Wszystkie testy Pythona i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .` — bba7e83

#### Manual

- [x] 2.6 Przykładowa prośba jest od razu widoczna i czytelna na komputerze i telefonie — próba 2026-12-28, telefon jako okno tej wielkości
- [x] 2.7 „Załatwione” i „Cofnij” działają zgodnie z oczekiwaniem pracownika — próba 2026-12-28

### Phase 3: Rozmowa i ekran klienta

#### Automated

- [x] 3.1 Bez wyraźnej zgody na aktualne dane nic się nie zapisuje, a jedno „tak” zapisuje jedną rzecz: `uv run pytest tests/test_contact.py tests/test_booking.py tests/test_agent.py` — d47fb7b
- [x] 3.2 Nieprawdziwe zapewnienia o prośbie i terminie kontaktu nie padają: `uv run pytest tests/test_term_guard.py` — d47fb7b
- [x] 3.3 Karta prośby przechodzi testy na komputerze i telefonie, także po przerwie w internecie: `npm run check` i `npm run e2e` w `web/` — d47fb7b
- [x] 3.4 Wszystkie pisane rozmowy przechodzą po trzy razy, z zerem zapisów bez zgody: `uv run python -m probe.check_dialogs` — d47fb7b
- [x] 3.5 Wszystkie testy Pythona i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .` — d47fb7b

#### Manual

- [ ] 3.6 W rozmowie głosowej propozycja, numer i podsumowanie brzmią naturalnie
- [x] 3.7 Prośba pojawia się w otwartym panelu w około 10 sekund, a po rozmowie otwiera jej zapis — próba 2026-12-28, głos z syntezatora
- [x] 3.8 Agent nie obiecuje, kiedy ktoś się odezwie, i po odmowie nie wraca do tematu — próba 2026-12-28, głos z syntezatora
- [x] 3.9 Odpowiedzi w tej rozmowie zwykle zaczynają się do 1,5 sekundy — próba 2026-12-28, głos z syntezatora
