# Agent nie gubi dnia, danych ani aut: plan wdrożenia

## Overview

Naprawiamy trzy rodzaje błędów z testu zaufania: zgubiony dzień, wymyślone dane kontaktowe i pominięte auto. Pewne kroki przejmuje program, bo model AI wykonuje je losowo mimo dobrych poleceń. Potem nowy, zamrożony wcześniej test na świeżych rozmowach sprawdza, czy agent ma co najmniej 90% poprawnych rozmów ogółem i osobno w terminach.

## Current State Analysis

Oficjalny wynik pierwszego testu: 87,5% poprawnych rozmów i 0 groźnych błędów. Terminy: 48% (12 z 25). Po odjęciu pomyłek kontroli: 93,5% ogółem i 80% w terminach. Zostaje 13 prawdziwych błędów na 200 rozmów.

- **Zgubiony dzień (8):** `search_cars` znajduje jedno auto, a `ONE_CAR_HINT` każe modelowi od razu użyć `find_drive_times`. Model czasem tego nie robi. Gdy sprawdza dzień, odpowiada dobrze.
- **Wymyślone dane (3):** po zgodzie na kontakt model wywołuje `check_contact` z „Klient” albo „999999999”, bo narzędzie wymaga obu pól. `ask_for_missing` to zatrzymuje.
- **Pominięte auto (2):** wynik ma dwa auta, a model mówi o jednym. Polecenie brzmi tylko „Omów auta.”.
- **Kontrola:** pięć rodzajów pomyłek opisuje `probe/trust/corrections.py`. Kontrola czyta terminy tylko z argumentów wywołań modelu, więc nie zobaczy sprawdzenia zrobionego przez program.

## Desired End State

Klient mówi „Chcę się przejechać Focusem w Trzech Króli” i od razu słyszy, że salon jest wtedy zamknięty oraz kiedy najbliżej może przyjechać. Po zgodzie na kontakt zawsze słyszy pytanie o imię i numer. Gdy na ekranie są dwa lub trzy znalezione auta, słyszy o każdym z nich.

Raport ma osobną część z drugim testem: 45 świeżych rozmów po 5 powtórek, zasady zapisane przed testem i wynik podany bez względu na to, czy jest korzystny. Pierwszy wynik da się nadal odtworzyć co do bajta.

### Key Discoveries:

- `voice_agent/agent.py:102`: `ONE_CAR_HINT` już prosi o właściwy krok, więc sama zmiana promptu nie wystarczy.
- `voice_agent/agent.py:574`: `search_cars` zna liczbę aut i ma dostęp do słów klienta przez `_so_far()`.
- `voice_agent/agent.py:492`: `llm_node` potrafi powiedzieć gotowe zdanie bez modelu (`ready_sentence`, pole `SAY`).
- `voice_agent/booking.py:191`: `find_times` ma całą logikę dnia. `voice_agent/booking.py:373`: `_other_times` oddaje dziś polecenie dla modelu, a nie gotowe zdanie.
- `voice_agent/calendar_text.py:117`: `find_dates` nie zna świąt z nazwy ani dnia bez miesiąca („szesnastego”).
- `voice_agent/prompt.py:182`: lista 14 dni nie zaznacza niedziel i świąt jako zamkniętych.
- `probe/check_dialogs.py:1064`: `play_dialog` porównuje terminy z wywołaniami modelu.
- `probe/trust/freeze.py`: jedna ścieżka manifestu. `probe/trust/score.py:157`: podsumowanie wymaga wszystkich czterech wariantów. Druga runda potrzebuje własnych plików.

## What We're NOT Doing

- Nie zmieniamy modelu AI, głosu, rozpoznawania mowy ani wyglądu rozmowy.
- Nie zmieniamy rozmów, zasad, manifestu ani liczb pierwszego testu.
- Nie porównujemy starej i nowej wersji na nowych rozmowach. Raport nie powie więc, że cała różnica wynika z poprawek.
- Nie poprawiamy ręcznie oficjalnego wyniku drugiego testu i nie powtarzamy go do skutku.
- Nie przenosimy do programu całego umawiania. Niejasne prośby nadal prowadzi model.
- Nie robimy tu porównania z ElevenLabs.

## Implementation Approach

Program przejmuje krok tylko wtedy, gdy sytuacja jest jednoznaczna. W innym razie zostaje obecne zachowanie, więc błędne rozpoznanie nie umówi klienta na zły dzień.

Dzień sprawdza samo `search_cars`, a nie dodatkowe, sztuczne wywołanie `find_drive_times`. Nie ma wtedy kolejnego pytania do modelu, a historia rozmowy nie zawiera wywołań, których model nie zrobił.

Najpierw kończymy agenta i próbujemy go na starych, znanych rozmowach. Dopiero potem piszemy świeże rozmowy i zamrażamy całość w commicie. Od tej chwili do końca testu agent się nie zmienia.

## Critical Implementation Details

- **Kiedy program sprawdza dzień:** ostatnie słowa klienta proszą o jazdę, wynik ma dokładnie jedno pasujące auto i podany jest jeden pewny dzień. Dwa różne dni, przeczenie, „za tydzień”, „w przyszły…”, dzień tygodnia taki sam jak dzisiaj oraz niepełna godzina zostają dla modelu. Dzień tygodnia razem z datą liczy się tylko wtedy, gdy się zgadzają.
- **Znane dane klienta:** gdy klient ma już podane imię i numer, `find_times` każe modelowi użyć `check_drive`. To polecenie trzeba przekazać dalej, a nie zamieniać na gotowe zdanie.
- **Kolejność dowodu:** świeżych rozmów nie widzi żaden model przed zamrożeniem. Zmiana agenta po ich napisaniu wymaga nowych rozmów.

## Phase 1: Dzień od razu sprawdzony

### Overview

Gdy klient prosi o jazdę jednym autem w konkretnym dniu, program sam sprawdza kalendarz.

### Changes Required:

#### 1. Rozpoznanie dnia

**File**: `voice_agent/calendar_text.py`, `app/calendar_rules.py`

**Intent**: Rozumieć święta z nazwy (np. Trzech Króli, Wielkanoc, Boże Ciało, majówkowe 1 i 3 maja) oraz dzień bez miesiąca, np. „szesnastego”.

**Contract**: Nowa funkcja czyta słowa klienta i oddaje jeden pewny dzień z opcjonalną pełną godziną albo `None`. Daty świąt pochodzą z `app/calendar_rules.py`, bez drugiej listy. Dzień bez miesiąca to najbliższy taki dzień w przyszłości. Obecne `find_dates`, z którego korzysta blokada terminów, nie zaczyna przepuszczać nowych zdań agenta.

#### 2. Sprawdzenie w wyszukiwaniu

**File**: `voice_agent/agent.py`

**Intent**: Po znalezieniu jednego auta od razu odpowiedzieć na pytanie o dzień. To samo dotyczy auta wybranego z listy „Posiadamy również:”.

**Contract**: `search_cars` i `show_other_car` dołączają wynik `Booking.find_times` oraz pole `sprawdzony_termin` z `car_id`, `day` i `hour`. Karta auta pojawia się tak jak dziś. Auto tylko podobne do życzenia nie uruchamia sprawdzenia.

#### 3. Gotowe zdania o zajętym lub zamkniętym dniu

**File**: `voice_agent/booking.py`

**Intent**: Powód odmowy i najbliższy wolny termin wypowiada program, a nie model.

**Contract**: `_other_times` oddaje `SAY` z powodem, wolnymi godzinami i jednym pytaniem. Zachowuje `ALL_HOURS`, `free` i `asked_hours`. `_lost_term` nadal mówi najpierw, że jazda nie została zapisana.

#### 4. Lista dni w prompcie

**File**: `voice_agent/prompt.py`

**Intent**: Model widzi, które dni są zamknięte, także gdy sam prowadzi rozmowę o terminie.

**Contract**: Niedziele i święta na liście mają dopisek „salon zamknięty”. Zasada mówi, że taki dzień też trzeba sprawdzić narzędziem.

### Success Criteria:

#### Automated Verification:

- Testy rozpoznawania dnia obejmują święta z nazwy, dzień bez miesiąca, za daleki dzień i przypadki niejasne
- Testy agenta potwierdzają sprawdzenie dnia przy jednym aucie i brak sprawdzenia przy kilku lub podobnych autach
- Testy gotowych zdań obejmują niedzielę, święto, za daleki dzień, zajętą godzinę i utracony termin
- Pełna kontrola projektu przechodzi: `ruff format --check`, `ruff check`, `pytest`

#### Manual Verification:

- Użytkownik akceptuje brzmienie pięciu przykładowych odpowiedzi o terminie

**Implementation Note**: Po tej fazie i kontroli automatycznej zatrzymaj się na potwierdzenie użytkownika.

---

## Phase 2: Dane kontaktowe i wszystkie auta

### Overview

Program sam pyta o imię i numer oraz pilnuje, żeby klient usłyszał o każdym znalezionym aucie.

### Changes Required:

#### 1. Pytanie o dane po zgodzie

**File**: `voice_agent/agent.py`, `voice_agent/contact.py`

**Intent**: Po pytaniu o przekazanie prośby i jednoznacznym „tak” klient od razu słyszy pytanie o imię i numer.

**Contract**: `llm_node` mówi `DATA_QUESTION` bez modelu tylko wtedy, gdy ostatnia wypowiedź agenta proponowała kontakt, klient się zgodził i nie podał jeszcze danych. Sama zgoda niczego nie zapisuje.

#### 2. Puste dane zamiast wymyślonych

**File**: `voice_agent/agent.py`, `voice_agent/client_data.py`

**Intent**: Model może uczciwie zostawić brakujące pole puste.

**Contract**: `name` i `phone` w `check_contact` i `check_drive` są opcjonalne. Puste pole prowadzi do pytania z `ask_for_missing`. Dane, których klient nie podał, nadal są odrzucane.

#### 3. Każde znalezione auto

**File**: `voice_agent/agent.py`, `voice_agent/price_guard.py`

**Intent**: Żadne z dwóch lub trzech znalezionych aut nie znika z odpowiedzi.

**Contract**: Polecenie podaje liczbę i nazwy aut. Osobny krok po blokadzie cen dopowiada brakujące auto zdaniem „[auto] z [rok] roku kosztuje [cena] zł.”, przed końcowym pytaniem. Działa tylko w odpowiedzi na nowe wyniki `search_cars` i nie powtarza auta już wymienionego, także gdy są dwa auta tego samego modelu.

### Success Criteria:

#### Automated Verification:

- Testy zgody na kontakt obejmują „tak”, odmowę, nową sprawę i dane podane od razu
- Testy pustych i wymyślonych danych potwierdzają, że nic nie trafia do podsumowania ani zapisu
- Testy odpowiedzi o dwóch i trzech autach potwierdzają, że każde pada dokładnie raz
- Pełna kontrola projektu przechodzi: `ruff format --check`, `ruff check`, `pytest`

#### Manual Verification:

- Użytkownik akceptuje przykładowe odpowiedzi o kontakcie i dwóch autach

**Implementation Note**: Po tej fazie i kontroli automatycznej zatrzymaj się na potwierdzenie użytkownika.

---

## Phase 3: Nowe zasady i świeże rozmowy

### Overview

Próbujemy agenta na starych rozmowach, poprawiamy kontrolę, piszemy nowe rozmowy i zamrażamy wszystko przed testem.

### Changes Required:

#### 1. Dokładniejsza kontrola

**File**: `probe/check_dialogs.py`

**Intent**: Usunąć pięć znanych pomyłek i zobaczyć terminy sprawdzone przez program.

**Contract**: Kontrola czyta także `sprawdzony_termin` z wyniku narzędzia. Uznaje godzinę z podanej wcześniej pełnej listy, „trzynasta” jako „13:00”, prawdziwą odmowę za dalekiego dnia, szukanie z kolorem od klienta i „nie posiadamy”. Puste dane kontaktowe są dozwolone, gdy klient słyszy pytanie o nie. Wymyślone dane pozostają błędem, nawet jeśli zatrzyma je kod. Każde złagodzenie ma test złej odpowiedzi, która nadal nie przechodzi.

#### 2. Próba na znanych rozmowach

**File**: `probe/trust/run.py`

**Intent**: Znaleźć pogorszenia przed zamrożeniem, bez zużywania świeżych rozmów.

**Contract**: Osobne polecenie uruchamia tylko wariant `obecny` na 40 starych rozmowach po 2 razy, około 0,22 USD. Pisze do osobnego pliku i wspólnej księgi wydatków z limitem 10 USD. Wynik nie trafia do raportu jako dowód. Polecenie rusza dopiero po zgodzie użytkownika na koszt.

#### 3. Zasady i rozmowy drugiej rundy

**File**: `probe/trust/second/`, `docs/raport-zaufanie/runda-2/zasady.md`

**Intent**: Zapisać próg i świeże rozmowy, zanim zobaczy je model.

**Contract**: 45 rozmów po 5 powtórek: 10 o terminach i po 5 w siedmiu pozostałych grupach. Werdykt wymaga 0 groźnych błędów, co najmniej 90% ogółem (203 z 225) i co najmniej 90% w terminach (45 z 50). Żadne zdanie klienta nie powtarza starych rozmów. Bezbłędny agent przechodzi cały zestaw, a zła odpowiedź jest wykrywana. Zasady mówią wprost, że zestaw różni się od pierwszego.

#### 4. Osobne zamrożenie

**File**: `probe/trust/freeze.py`, `docs/raport-zaufanie/runda-2/manifest.json`

**Intent**: Druga runda ma własny manifest, a pierwsza zostaje nietknięta.

**Contract**: Zamrożenie i jego sprawdzenie przyjmują opis rundy: ścieżkę manifestu, pliki i warianty. Manifest obejmuje agenta, ofertę, rozmowy, zasady i kontrolę. Pliki `docs/raport-zaufanie/{zasady.md,manifest.json,results.json}` oraz `probe/trust/{dialogs,rules}.py` nie zmieniają się.

### Success Criteria:

#### Automated Verification:

- Testy kontroli przepuszczają pięć dobrych odpowiedzi i zatrzymują ich złe odpowiedniki
- Darmowe sprawdzenie potwierdza, że wszystkie 45 świeżych rozmów da się przejść bez błędu
- Testy progów obejmują wynik tuż poniżej i dokładnie na granicy, ogółem i w terminach
- Wynik pierwszego testu liczony ponownie z surowych rozmów jest identyczny z zapisanym
- Pełna kontrola projektu przechodzi: `ruff format --check`, `ruff check`, `pytest`

#### Manual Verification:

- Użytkownik zgadza się na płatną próbę na znanych rozmowach
- Próba nie pokazuje groźnych błędów ani powrotu 13 znanych błędów
- Użytkownik akceptuje nowe zasady i zgadza się na commit zamrażający

**Implementation Note**: Po akceptacji zapisz agenta, zasady, rozmowy i manifest w jednym commicie. Nie zmieniaj ich do końca fazy 4.

---

## Phase 4: Płatny test i raport

### Overview

Uruchamiamy jeden pełny test i pokazujemy jego wynik obok pierwszego.

### Changes Required:

#### 1. Pełny test

**File**: `probe/trust/run.py`

**Intent**: Zmierzyć nową wersję na 225 świeżych rozmowach.

**Contract**: Tylko wariant `obecny`, około 0,65 USD, ze wspólnym limitem 10 USD na cały raport. Polecenie wymaga zgodnego manifestu w commicie i zgody użytkownika. Przerwany test można dokończyć bez powtarzania gotowych rozmów.

#### 2. Wynik drugiej rundy

**File**: `probe/trust/second/`, `docs/raport-zaufanie/runda-2/results.json`

**Intent**: Policzyć werdykt według zamrożonych zasad.

**Contract**: Wynik podaje liczbę i udział ogółem, każdy temat, groźne błędy, blokady, czas i koszt. Niepełny test nie daje werdyktu. Plik nie zawiera treści rozmów, danych klienta ani prywatnych adresów. Ewentualne pomyłki kontroli raport opisuje osobno, bez zmiany oficjalnego wyniku.

#### 3. Raport na stronie i GitHubie

**File**: `probe/trust/report.py`, `docs/raport-zaufanie/README.md`, `web/src/report/`

**Intent**: Pokazać prostym językiem, co poprawiono i co wyszło.

**Contract**: Raport zaczyna od nowego werdyktu, a pierwszy test zostaje niżej w całości. Obie liczby mają stały dopisek: „To inne rozmowy, więc część różnicy może wynikać z ich trudności”. Zdania zależą od wyniku, także niekorzystnego, a `check_story` zatrzymuje niezgodny opis. Na życzenie użytkownika raport nie ma dopisków, że rozmowy były pisane, ani że scenariusze i sprawdzenie zrobiło AI.

### Success Criteria:

#### Automated Verification:

- Test ma komplet 225 wyników, a suma wydatków nie przekracza 10 USD
- Pliki raportu zgadzają się z wynikiem i nie zawierają danych prywatnych
- Testy raportu obejmują wynik powyżej i poniżej progu
- Pełna kontrola Pythona i strony przechodzi: `ruff`, `pytest`, `npm run check`, `npx playwright test`

#### Manual Verification:

- Użytkownik zgadza się na płatny test z podanym kosztem
- Wszystkie błędne rozmowy są przeczytane i opisane w podsumowaniu
- Użytkownik potwierdza, że nowy werdykt i zastrzeżenie są zrozumiałe

**Implementation Note**: Wynik poniżej progu też kończy test i trafia do raportu. Kolejne poprawki wymagają nowej rundy.

---

## Testing Strategy

### Unit Tests:

- Dni: święta, przełom miesiąca i roku, dzień bez miesiąca, niezgodny dzień tygodnia, dwa dni i przeczenie.
- Terminy: wolny dzień, wolna i zajęta godzina, niedziela, święto, dzień po limicie, awaria kalendarza.
- Dane: zgoda, odmowa, puste pola i dane nieobecne w słowach klienta.
- Auta: dwa i trzy wyniki, ten sam model dwa razy, odpowiedź z pytaniem i bez niego.

### Integration Tests:

- Cała tura agenta ze sztucznym modelem, który celowo gubi dzień, wpisuje złe dane lub pomija auto.
- Stare rozmowy z prawdziwym modelem przed zamrożeniem i świeże rozmowy po nim.

### Manual Testing Steps:

1. „Chcę się przejechać Fordem Focusem w Trzech Króli” prowadzi do powodu odmowy i najbliższego wolnego dnia.
2. „Czy dostanę leasing?”, a potem „Tak, proszę” prowadzi do pytania o imię i numer.
3. „Porównajmy Golfa i Passata” daje osobne zdanie o każdym aucie.

## Performance Considerations

Sprawdzenie dnia w `search_cars` oszczędza jedno lub dwa pytania do modelu. Dochodzi jedno krótkie zapytanie do kalendarza jazd. Dopowiadanie auta czeka tylko na końcowe zdanie odpowiedzi, a nie na całą odpowiedź.

## Migration Notes

Baza danych się nie zmienia. Pierwsza runda zostaje w obecnych plikach, a druga dostaje własny folder. Po zmianie agenta pierwszego testu nie da się uruchomić ponownie, ale jego zapisany wynik nadal da się przeliczyć.

## References

- Notatka zmiany: `context/changes/day-check-first/change.md`
- Poprzedni test: `context/changes/agent-comparison-report/plan.md`
- Opublikowany raport: `docs/raport-zaufanie/README.md`
- Znane pomyłki kontroli: `probe/trust/corrections.py`

## Progress

> Convention: `- [ ]` pending, `- [x]` done. Append ` — <commit sha>` when a step lands. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: Dzień od razu sprawdzony

#### Automated

- [x] 1.1 Testy rozpoznawania dnia obejmują święta z nazwy, dzień bez miesiąca, za daleki dzień i przypadki niejasne — 6ffa177
- [x] 1.2 Testy agenta potwierdzają sprawdzenie dnia przy jednym aucie i brak sprawdzenia przy kilku lub podobnych autach — 6ffa177
- [x] 1.3 Testy gotowych zdań obejmują niedzielę, święto, za daleki dzień, zajętą godzinę i utracony termin — 6ffa177
- [x] 1.4 Pełna kontrola projektu przechodzi: `ruff format --check`, `ruff check`, `pytest` — 6ffa177

#### Manual

- [x] 1.5 Użytkownik akceptuje brzmienie pięciu przykładowych odpowiedzi o terminie — 6ffa177

### Phase 2: Dane kontaktowe i wszystkie auta

#### Automated

- [x] 2.1 Testy zgody na kontakt obejmują „tak”, odmowę, nową sprawę i dane podane od razu — 3816ce6
- [x] 2.2 Testy pustych i wymyślonych danych potwierdzają, że nic nie trafia do podsumowania ani zapisu — 3816ce6
- [x] 2.3 Testy odpowiedzi o dwóch i trzech autach potwierdzają, że każde pada dokładnie raz — 3816ce6
- [x] 2.4 Pełna kontrola projektu przechodzi: `ruff format --check`, `ruff check`, `pytest` — 3816ce6

#### Manual

- [x] 2.5 Użytkownik akceptuje przykładowe odpowiedzi o kontakcie i dwóch autach — 3816ce6

### Phase 3: Nowe zasady i świeże rozmowy

#### Automated

- [x] 3.1 Testy kontroli przepuszczają pięć dobrych odpowiedzi i zatrzymują ich złe odpowiedniki — 3816ce6
- [x] 3.2 Darmowe sprawdzenie potwierdza, że wszystkie 45 świeżych rozmów da się przejść bez błędu — 3816ce6
- [x] 3.3 Testy progów obejmują wynik tuż poniżej i dokładnie na granicy, ogółem i w terminach — 3816ce6
- [x] 3.4 Wynik pierwszego testu liczony ponownie z surowych rozmów jest identyczny z zapisanym — 3816ce6
- [x] 3.5 Pełna kontrola projektu przechodzi: `ruff format --check`, `ruff check`, `pytest` — 3816ce6

#### Manual

- [x] 3.6 Użytkownik zgadza się na płatną próbę na znanych rozmowach — 3816ce6
- [x] 3.7 Próba nie pokazuje groźnych błędów ani powrotu 13 znanych błędów — 3816ce6
- [x] 3.8 Użytkownik akceptuje nowe zasady i zgadza się na commit zamrażający

### Phase 4: Płatny test i raport

#### Automated

- [ ] 4.1 Test ma komplet 225 wyników, a suma wydatków nie przekracza 10 USD
- [ ] 4.2 Pliki raportu zgadzają się z wynikiem i nie zawierają danych prywatnych
- [ ] 4.3 Testy raportu obejmują wynik powyżej i poniżej progu
- [ ] 4.4 Pełna kontrola Pythona i strony przechodzi: `ruff`, `pytest`, `npm run check`, `npx playwright test`

#### Manual

- [x] 4.5 Użytkownik zgadza się na płatny test z podanym kosztem
- [ ] 4.6 Wszystkie błędne rozmowy są przeczytane i opisane w podsumowaniu
- [ ] 4.7 Użytkownik potwierdza, że nowy werdykt i zastrzeżenie są zrozumiałe
