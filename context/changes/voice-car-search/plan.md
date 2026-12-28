# Rozmowa z kartami aut Implementation Plan

## Overview

Klient otwiera stronę, mówi, czego szuka, słyszy 2-3 pasujące auta z prawdziwej oferty i widzi ich karty. Na początku słyszy i widzi, że rozmawia z asystentem AI. To element S-01 z roadmapy.

## Current State Analysis

- Agent rozmawia po polsku tylko w terminalu. Nie zna oferty i ma zakaz podawania cen (`voice_agent/prompt.py:13`).
- Agent zbiera dane próbnej jazdy narzędziem `save_details` (`voice_agent/agent.py:69`). Prawdziwe zapisywanie jazd to dopiero S-04.
- Serwer strony ma tylko adres `/health` (`app/main.py`). Nie ma strony, bazy ani testów na GitHubie.
- Dane 50 aut leżą poza projektem: `D:\Repos\car-sale-ads\salon\cars_50.sql`. Każde auto jest innego modelu, wszystkie są dostępne, ceny od 24 999 do 239 999 zł.
- Wygląd jest zatwierdzony: `design/README.md`, `design/layout-a.html`, `design/tokens.css`. Zdjęcia mają 3 auta z 50.
- Pola LiveKit w `.env` są puste. Docker jest zainstalowany, ale nie jest uruchomiony. Node 24 i npm działają.

## Desired End State

Na komputerze i na telefonie użytkownika działa rozmowa: prośba, 2-3 auta głosem, ich karty, kolejne zawężenie i nowe karty. Każda wypowiedziana cena pochodzi z oferty. Sprawdzenie: 10 rozmów z części 7, raport z pomiarami i komplet automatycznych testów.

### Key Discoveries:

- Filtry `tts_text_transforms` (`voice_agent/main.py:38`) zmieniają tylko dźwięk, a nie napisy. Blokada cen musi działać wcześniej, na tekście z modelu, żeby zły tekst nie trafił też na ekran.
- Psycopg w wersji asynchronicznej nie działa z domyślną pętlą zdarzeń Windows ([dokumentacja](https://www.psycopg.org/psycopg3/docs/advanced/async.html)). Używamy wersji zwykłej w osobnym wątku.
- Agent wysyła dane na stronę przez RPC, czyli wywołanie z potwierdzeniem odbioru ([dokumentacja](https://docs.livekit.io/agents/logic/tools/forwarding/)).
- Agent przypisany do pokoju w tokenie dołącza tylko przy tworzeniu pokoju ([dokumentacja](https://docs.livekit.io/agents/server/agent-dispatch/)), więc każda rozmowa dostaje nowy, niepowtarzalny pokój.
- Google TTS nie podaje czasu słów. LiveKit dopasowuje napisy do dźwięku w przybliżeniu ([dokumentacja](https://docs.livekit.io/agents/multimodality/text/)).
- LiveKit domyślnie kończy rozmowę, gdy klient sam wyjdzie, ale nie przy zerwaniu sieci. Ten drugi przypadek wymaga własnego limitu czasu.
- Telefon udostępnia mikrofon tylko stronie z HTTPS. `tailscale serve` daje taki adres wyłącznie na urządzeniach z tej samej prywatnej sieci Tailscale ([dokumentacja](https://tailscale.com/docs/reference/examples/serve)).
- Szukanie oznacza dwa wywołania modelu w jednej odpowiedzi, więc czas 1,16 s z próby F-01 może się wydłużyć.

## What We're NOT Doing

- Umawiania jazd, zbierania imienia, telefonu i terminu: S-04. Przycisk „Umów jazdę” jest do tego czasu ukryty.
- Ustalania, z czego klient może zrezygnować: S-03. Tutaj agent uczciwie mówi, że nic nie pasuje.
- Kodów dostępu, limitu rozmów i publicznego adresu: S-02.
- Zapisu rozmów i panelu pracownika: S-05.
- Pamiętania rozmowy po odświeżeniu strony.
- Nagrywania dźwięku i szukania przez wyszukiwarkę semantyczną (dopasowanie po znaczeniu opisu).
- Pomiaru numerów telefonu i terminów na żywo. W F-01 był na liście dla S-01, ale agent ich tu nie zbiera, więc przechodzi do S-04.

## Implementation Approach

Najpierw powstaje oferta i pewne reguły wyboru aut, potem agent, potem strona. Model AI zamienia słowa klienta na kryteria i układa zdania. Wybór aut, budżet i zgodność cen pilnuje zwykły kod, który można dokładnie przetestować. Strona korzysta z jednego wąskiego interfejsu rozmowy, więc jej testy działają bez mikrofonu, kluczy i kosztów.

```
Przeglądarka ──(głos)── LiveKit Cloud ──(głos)── agent ── reguły wyboru ── PostgreSQL
     │                                            │
     ├── POST /api/session (FastAPI)              └── karty przez RPC ──► przeglądarka
     └── zdjęcia i strona (FastAPI)
```

### Reguły wyboru aut

| Sytuacja | Zasada |
|---|---|
| Pasują więcej niż 3 auta | Kolejność: cena, nowszy rocznik, id. Pokazujemy pierwsze, środkowe (`n // 2`) i ostatnie. |
| Pasują 1-3 auta | Pokazujemy wszystkie, bez dopełniania niepasującymi. |
| „Opel oraz BMW i3” | Klient chce zobaczyć każde z nich. Model zawęża tylko swoją markę, więc to wszystkie Ople i BMW i3. Trzy karty dzielimy między marki i modele z pytania. O tym, czego nie ma, agent mówi osobno (zmiana po próbie użytkownika w części 6). |
| „Pokaż inne” | Ta sama zasada, z pominięciem aut już pokazanych przy tych samych kryteriach. |
| „Do 60 tysięcy” | Wynik to tylko auta do 60 000 zł włącznie. |
| Auto trochę droższe | Najtańsze auto z ceną powyżej budżetu i najwyżej 5% wyższą, spełniające resztę kryteriów. Dla 60 000 zł granica to 63 000 zł włącznie. Agent wspomina o jednym, z ceną. Jego karta pojawia się jako ostatnia, gdy agent o nim mówi (zmiana po próbie użytkownika w części 5). |
| W budżecie nic nie ma, a jest trochę droższe | Agent najpierw mówi, że w tej kwocie nic nie ma, a potem wspomina o droższym. |
| „Szukam SUV-a” | Jest konkretne kryterium, więc agent od razu szuka. |
| „Coś dla rodziny” | Nie ma konkretnego kryterium, więc agent zadaje jedno pytanie, a po odpowiedzi zawsze szuka. „Dla rodziny” oznacza kombi, SUV albo minivan. |
| Nic nie pasuje | Agent mówi o tym wprost i prosi o zmianę wymagań. Karty z poprzedniego wyniku zostają. |

## Critical Implementation Details

- **Blokada cen:** działa w `llm_node` agenta, przed głosem i napisami. Tekst płynie bez zatrzymania do pierwszej liczby lub liczebnika, a potem czeka tylko do końca zdania. Inaczej odpowiedź zwolniłaby bez potrzeby.
- **Kolejność kart i głosu:** karty wychodzą na stronę zaraz po wyszukaniu, zanim agent zacznie o nich mówić. Brak potwierdzenia ze strony nie może zatrzymać głosu.
- **„Teraz omawiane”:** strona ustala auto z napisów, które już wybrzmiały, a nie z osobnej decyzji modelu.
- **Dane oferty:** licencja zbioru ogłoszeń nie jest potwierdzona. Plik z ofertą nie trafia do publicznego repozytorium, dopóki jej nie ustalimy.

## Phase 1: Baza z ofertą

### Overview

Projekt ma bazę z 50 autami, czysty kod po próbie F-01 i testy uruchamiane na GitHubie.

### Changes Required:

#### 1. Usunięcie wariantu Flux

**File**: `voice_agent/services.py`, `voice_agent/main.py`, `probe/check_services.py`, `probe/run_stt.py`, `probe/summarize.py`, powiązane testy, `README.md`

**Intent**: Usunąć odrzucone rozpoznawanie mowy razem z obejściem biblioteki. To zaległy punkt F3 z przeglądu F-01.

**Contract**: `build_stt(settings, keyterms)` i `build_session(settings)` bez parametru wariantu. Znikają `SttVariant`, `STT_VARIANT` i zmiana `stt_v2._language_hint_applies`. Archiwalne raporty zostają bez zmian, a stare pliki w `probe-results/` nadal dają się podsumować.

#### 2. Baza PostgreSQL

**File**: `compose.yaml`, `db/001_cars.sql`, `app/db.py`, `pyproject.toml`, `.env.example`, `.gitignore`

**Intent**: Uruchamiać bazę jednym poleceniem i tworzyć tabelę aut w powtarzalny sposób.

**Contract**: Obraz PostgreSQL z ustaloną główną wersją, trwały wolumin, port tylko na `127.0.0.1`. `DATABASE_URL` w `.env`, hasło wygenerowane lokalnie i nigdzie niewypisywane. `python -m app.db migrate` wykonuje ponumerowane pliki SQL raz, w transakcji. Tabela `cars` ma układ i ograniczenia z `cars_50.sql`. Zależność: `psycopg[binary,pool]`.

#### 3. Wczytanie oferty

**File**: `app/db.py`, `db/local/` (poza gitem), `tests/fixtures/cars.json`

**Intent**: Wczytać 50 aut, a publicznym testom dać mały, zmyślony zestaw.

**Contract**: `python -m app.db seed <plik>` wczytuje ofertę z CSV, zastępuje poprzednią w jednej transakcji i odmawia, gdy liczba aut jest inna niż podana w `--expect`. Dane z pliku trafiają do zapytań jako parametry. `/db/local/` jest w `.gitignore`. Zmyślony zestaw ma około 14 aut i pokrywa granice budżetu, remis cen, auto zarezerwowane i sprzedane, elektryczne bez pojemności silnika oraz dwa auta tej samej marki. README wyjaśnia, skąd wziąć ofertę.

#### 4. Testy na GitHubie

**File**: `.github/workflows/tests.yml`

**Intent**: Każda zmiana ma być sprawdzana automatycznie.

**Contract**: Uruchamia się przy push i pull request, ma prawo tylko do odczytu, używa usługi PostgreSQL, `uv sync --locked`, `ruff check`, `ruff format --check` i `pytest`. Nie używa żadnych sekretów. Testy pełnej oferty pomijają się z podanym powodem, gdy nie ma `db/local/`.

### Success Criteria:

#### Automated Verification:

- Baza wstaje i przyjmuje układ tabel: `docker compose up -d --wait` oraz `uv run python -m app.db migrate`
- Powtórne wczytanie oferty zostawia dokładnie 50 aut: `uv run python -m app.db seed db/local/cars_50.csv --expect 50`
- Testy przechodzą: `uv run pytest`
- Kontrola stylu przechodzi: `uv run ruff check .` i `uv run ruff format --check .`
- W kodzie i README nie ma wariantu Flux
- Plik z ofertą jest pomijany przez git: `git check-ignore db/local/cars_50.csv`

#### Manual Verification:

- Testy na GitHubie są zielone po wysłaniu zmian za zgodą użytkownika

**Implementation Note**: Po testach automatycznych zatrzymaj się i poczekaj na potwierdzenie użytkownika przed następną częścią.

---

## Phase 2: Szukanie aut

### Overview

Zwykły kod wybiera auta według tabeli reguł, bez udziału modelu AI.

### Changes Required:

#### 1. Kryteria i wynik

**File**: `app/cars.py`

**Intent**: Opisać, o co można pytać i co dostaje agent.

**Contract**: `Car` ma pola z tabeli `cars`. `SearchCriteria` zawiera listy nadwozi, marek, modeli, paliw, skrzyń, napędów, kolorów i wyposażenia oraz cenę od i do, najstarszy rocznik, największy przebieg i najmniejszą moc. Wartości list są zamknięte i pochodzą z oferty. Nieznana wartość to błąd z podpowiedzią, nigdy ciche pominięcie. `SearchResult` ma `cars` (0-3), `over_budget` (auto albo brak) i `total`.

#### 2. Wyszukiwanie

**File**: `app/cars.py`

**Intent**: Zastosować reguły z „Reguły wyboru aut”.

**Contract**: `search(criteria, exclude_ids) -> SearchResult` i `get_car(car_id) -> Car | None`. Tylko auta ze stanem `available`. Zapytania z parametrami, bez sklejania tekstu. Wybór trzech aut to osobna czysta funkcja `pick_spread(cars)`. Granicę 5% liczymy na liczbach całkowitych. Brak połączenia z bazą daje `OfferUnavailable`, a zapytanie ma limit 2 s.

#### 3. Podgląd wyników

**File**: `app/cars.py`

**Intent**: Pozwolić użytkownikowi ocenić reguły przed podłączeniem głosu.

**Contract**: `python -m app.cars` wypisuje po polsku wyniki stałej listy około 8 przykładowych próśb.

### Success Criteria:

#### Automated Verification:

- Testy reguł przechodzą, w tym 60 000 zł, 63 000 zł, 63 001 zł, remis cen i 0, 1, 2, 3 oraz 14 pasujących aut: `uv run pytest tests/test_cars.py`
- Auto zarezerwowane i sprzedane nigdy nie trafia do wyniku
- „Pokaż inne” nie powtarza aut, aż wyczerpie listę
- Na pełnej ofercie każdy wynik spełnia wszystkie kryteria, sprawdzone na co najmniej 500 losowych zestawach ze stałym ziarnem
- Kontrola stylu przechodzi: `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Użytkownik przejrzał wyniki przykładowych próśb i mają sens

**Implementation Note**: Po testach automatycznych zatrzymaj się i poczekaj na potwierdzenie użytkownika przed następną częścią.

---

## Phase 3: Agent zna ofertę

### Overview

W terminalu agent rozmawia o prawdziwych autach, a program nie wypuszcza ceny spoza oferty.

### Changes Required:

#### 1. Narzędzia agenta

**File**: `voice_agent/agent.py`

**Intent**: Dać modelowi szukanie i pokazanie konkretnego auta zamiast próbnego zapisu jazdy.

**Contract**: `search_cars(...)` przyjmuje pola `SearchCriteria` i `show_others: bool`. `show_car(car_id)` działa tylko dla auta, które agent dostał wcześniej w tej rozmowie. Oba zwracają dane z bazy, a cenę jako gotowy tekst w postaci „57 000 zł”. Szukanie działa w osobnym wątku. Błąd bazy daje `ToolError` z poleceniem, by powiedzieć, że oferty nie da się teraz sprawdzić. `save_details` znika z agenta. `parse_details` i jego testy przechodzą bez zmian do `voice_agent/trial_details.py`, bo użyje ich S-04.

#### 2. Zachowanie w rozmowie

**File**: `voice_agent/prompt.py`

**Intent**: Dopasować instrukcję do prawdziwej oferty.

**Contract**: Powitanie: „Dzień dobry, tu asystent AI salonu samochodowego. Jakiego auta Państwo szukają?”. Zostają zasady stylu, neutralne formy i dopasowanie zniekształconych nazw. Dochodzą reguły z tabeli, jedno auto na zdanie, cena cyframi z „zł” i komplet kryteriów przy każdym zawężeniu. Gdy klient prosi o model spoza oferty, agent powtarza usłyszaną nazwę i mówi, że go nie ma. Zapytany o jazdę mówi, że jeszcze jej nie umawia. Znikają kalendarz oraz zasady numeru telefonu i terminu.

#### 3. Blokada cen

**File**: `voice_agent/price_guard.py`, `voice_agent/agent.py`

**Intent**: Zatrzymać zmyśloną cenę, zanim klient ją usłyszy lub przeczyta.

**Contract**: Filtr strumienia w `llm_node`. Kwota cyframi lub słowami jest poprawna, gdy należy do auta nazwanego w tym zdaniu. Kwota budżetu podana przez klienta w kryteriach jest dozwolona. Złe zdanie z jednym autem zmienia się w „Cena auta <marka i model> to <cena z oferty>.”, a każde inne w „Dokładne ceny są na kartach.”. Zdarzenie trafia do pomiarów bez treści rozmowy. Przebieg, moc i rocznik nie są traktowane jak cena.

#### 4. Czytanie kwot i nazwy z oferty

**File**: `voice_agent/speech.py`, `voice_agent/services.py`

**Intent**: Kwoty mają brzmieć naturalnie, a lista podpowiedzi do rozpoznawania mowy ma zgadzać się z ofertą.

**Contract**: Filtr głosu zamienia „57 000 zł” na „pięćdziesiąt siedem tysięcy złotych” z poprawną odmianą, także gdy tekst przychodzi w kawałkach. Test porównuje `OFFER_MODELS` z pełną ofertą.

#### 5. Rozmowy testowe i czas

**File**: `probe/check_dialogs.py`, `voice_agent/metrics.py`

**Intent**: Sprawdzić prawdziwy model na powtarzalnych rozmowach tekstowych, bez kosztu głosu.

**Contract**: Około 15 rozmów na `AgentSession.run`: każda reguła z tabeli, kilka tur zawężania, zniekształcone nazwy, model spoza oferty, wyłączona baza i namawianie do podania innej ceny. Sprawdza wywołane narzędzia, kryteria i ceny. Każda rozmowa działa trzy razy, równolegle, z limitem czasu. Pomiary dostają liczbę zablokowanych cen i znacznik odpowiedzi z szukaniem.

### Success Criteria:

#### Automated Verification:

- Testy bez kluczy przechodzą: `uv run pytest`
- Testy blokady obejmują kwoty cyframi, słowami, pocięte na kawałki, cenę przypisaną do złego auta i budżet klienta
- Wszystkie 50 cen z oferty przechodzi przez blokadę, a po zmianie o 1000 zł żadna
- Rozmowy testowe z prawdziwym modelem mają 0 cen spoza oferty i co najmniej 90% poprawnych przebiegów: `uv run python -m probe.check_dialogs`
- Kontrola stylu przechodzi: `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- W rozmowie w terminalu agent podaje pasujące auta i naturalnie czyta ceny
- Mediana odpowiedzi z szukaniem nie przekracza 1,5 s, a gdy przekracza, agent mówi krótkie „Już sprawdzam” i raport pokazuje oba czasy

**Implementation Note**: Po testach automatycznych zatrzymaj się i poczekaj na potwierdzenie użytkownika przed następną częścią.

---

## Phase 4: Rozmowa w przeglądarce

### Overview

Prosta strona łączy się z agentem przez LiveKit, a dane kart przychodzą w trakcie rozmowy.

### Changes Required:

#### 1. Konto i klucze LiveKit

**File**: `.env`, `.env.example`, `README.md`

**Intent**: Połączyć przeglądarkę z agentem przez darmowy plan LiveKit Cloud.

**Contract**: Użytkownik zakłada projekt, najlepiej w regionie europejskim. Klucze trafiają do `.env` przez bezpieczne okno, nigdy przez czat. README opisuje kroki.

#### 2. Wejście do rozmowy

**File**: `app/main.py`, `app/session.py`

**Intent**: Wydać przeglądarce krótkotrwały token do jednego nowego pokoju.

**Contract**: `POST /api/session` zwraca `server_url` i `participant_token`. Pokój i tożsamość są losowe, token działa 10 minut i pozwala tylko wejść do tego pokoju, z przypisanym agentem `car-dealer`. Odpowiedź ma `Cache-Control: no-store`. Zapytania z obcej strony są odrzucane na podstawie `Origin`. Brak kluczy daje kod 503 bez szczegółów. FastAPI działa na `127.0.0.1` i podaje też zbudowaną stronę oraz zdjęcia.

#### 3. Agent w pokoju

**File**: `voice_agent/main.py`, `voice_agent/cards.py`

**Intent**: Obsłużyć rozmowę przeglądarki i wysyłać karty na stronę.

**Contract**: Nazwa agenta `car-dealer`; tryb `console` nadal działa. RPC `showCars` niesie `{version, cars[]}`, gdzie `version` rośnie, a karta ma pola potrzebne na ekranie razem z danymi zdjęcia. Strona pomija starszą wersję. Strona po powrocie połączenia wywołuje RPC `getCurrentCars`. Tekstowe wejście jest wyłączone (`text_input=False`), a nagrywanie pozostaje wyłączone. Wyjście klienta kończy rozmowę od razu, a zerwanie sieci po 60 s. Pokój jest wtedy usuwany.

#### 4. Szkielet strony

**File**: `web/` (`package.json`, `src/conversation/`, `src/App.tsx`)

**Intent**: Zbudować małą, testowalną podstawę strony w React i TypeScript.

**Contract**: Vite, ścisły tryb TypeScript, npm z plikiem blokady, `livekit-client` i `@livekit/components-react`. Jeden typ `Conversation` opisuje stan, napisy, karty i akcje `start`, `end`, `toggleMute`. Ma dwie wersje: LiveKit i testową ze sterowanym scenariuszem. Dane z RPC są sprawdzane przed użyciem. Wygląd jest celowo prosty. W trybie pracy Vite przekazuje `/api` do FastAPI.

#### 5. Testy strony na GitHubie

**File**: `.github/workflows/tests.yml`

**Intent**: Sprawdzać stronę tak samo jak serwer.

**Contract**: Osobne, równoległe zadanie: `npm ci`, typy, linter, testy i budowanie.

### Success Criteria:

#### Automated Verification:

- Testy serwera przechodzą, w tym zawartość i czas tokenu, obcy `Origin` i brak kluczy: `uv run pytest`
- Typy, linter, testy i budowanie strony przechodzą: `npm run check` w `web/`
- Zbudowana strona nie zawiera kluczy ani hasła do bazy
- Kontrola stylu przechodzi: `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- W przeglądarce na komputerze słychać agenta, widać napisy, a po prośbie pojawiają się dane aut
- Po krótkim wyłączeniu internetu ta sama rozmowa trwa dalej, a dane aut się zgadzają
- Zamknięcie karty przeglądarki kończy rozmowę agenta

**Implementation Note**: Po testach automatycznych zatrzymaj się i poczekaj na potwierdzenie użytkownika przed następną częścią.

---

## Phase 5: Ekran i karty

### Overview

Strona dostaje zatwierdzony wygląd, wszystkie stany i stałe testy w przeglądarce.

### Changes Required:

#### 1. Styl i układ

**File**: `web/src/styles/`, `web/public/fonts/`, `web/src/components/`

**Intent**: Przenieść układ A na działające komponenty.

**Contract**: `tokens.css` i `fonts/` przeniesione bez zmian; test pilnuje zgodności z `design/`. Układ i progi według tabeli „Układ” w `design/README.md`. „Rozmawiasz z asystentem AI” jest widoczne we wszystkich stanach. Kod makiety jest wzorem wyglądu, nie kopią.

#### 2. Stany i napisy

**File**: `web/src/components/`, `web/src/conversation/`

**Intent**: Pokazać dziewięć stanów z dokładnymi tekstami z `design/README.md`.

**Contract**: Stan wynika z jednej czystej funkcji. `denied` obejmuje odmowę mikrofonu, a brak mikrofonu dostaje własny opis w tym samym stanie. Gdy agent nie dołączy w 15 s, pojawia się `error`. Zablokowany dźwięk w przeglądarce pokazuje przycisk włączenia. Napisy przewijają się za słowami i czekają, gdy klient przewinie je sam. „Połącz ponownie” zaczyna nową rozmowę, a poprzednie karty zostają do pierwszego nowego wyniku.

#### 3. Karta auta

**File**: `web/src/components/CarCard.tsx`

**Intent**: Pokazać dane auta w zatwierdzonej kolejności.

**Contract**: Wszystkie stany z tabeli „Karta auta”. Przycisk „Umów jazdę” nie jest renderowany, więc `card-focus` dotyczy linków zdjęcia. Auto powyżej budżetu ma na karcie zwykłą cenę, bez zachęt. „Teraz omawiane” wskazuje ostatnie auto, którego nazwa już wybrzmiała w napisach. Nowy wynik zastępuje karty, a powrót do widocznego auta przenosi tylko ramkę.

#### 4. Dostępność

**File**: `web/src/components/`

**Intent**: Umożliwić obsługę klawiaturą i czytnikiem ekranu.

**Contract**: Zasady z części „Dostępność” i „Ruch” w `design/README.md`: kolejność Tab, przenoszenie zaznaczenia, jeden `aria-live="polite"`, 44 na 44 piksele, ograniczony ruch.

#### 5. Testy w przeglądarce

**File**: `web/e2e/`, `.github/workflows/tests.yml`

**Intent**: Wykrywać popsuty wygląd i obsługę jednym poleceniem.

**Contract**: Playwright na testowej wersji `Conversation`: każdy stan, 390×844, 844×390, 1440×900, długa wypowiedź, 1, 2 i 3 karty, brak zdjęcia, klawisz Tab, automatyczna kontrola dostępności i zero błędów w konsoli. Testy działają równolegle i nie potrzebują sieci.

### Success Criteria:

#### Automated Verification:

- Typy, linter, testy i budowanie strony przechodzą: `npm run check` w `web/`
- Testy w przeglądarce przechodzą: `npm run e2e` w `web/`
- Żaden badany rozmiar ekranu nie przewija się w bok poza rzędem kart na telefonie
- Test potwierdza, że przycisku „Umów jazdę” nie ma na stronie

#### Manual Verification:

- Użytkownik zaakceptował wygląd na komputerze i w rozmiarze telefonu
- W prawdziwej rozmowie „Teraz omawiane” wskazuje właściwe auto

**Implementation Note**: Po testach automatycznych zatrzymaj się i poczekaj na potwierdzenie użytkownika przed następną częścią.

---

## Phase 6: Zdjęcia 50 aut

### Overview

Każde auto ma zdjęcie poglądowe na wolnej licencji albo świadomie pokazany „Brak zdjęcia”.

### Changes Required:

#### 1. Zebranie kandydatów

**File**: `design/photos.json`, `design/photos/`

**Intent**: Znaleźć zdjęcia pasujące do modelu i generacji, z jasną licencją.

**Contract**: Licencje: domena publiczna, CC0, CC BY, CC BY-SA. Bez NC i ND. Każda licencja jest odczytana ze strony źródłowej, a nie z wyników wyszukiwania. Pobieranie jest powolne, z ogólną nazwą programu i bez danych użytkownika. Po odpowiedzi 429 przerywamy i próbujemy później lub w innym źródle.

#### 2. Przygotowanie plików

**File**: `design/photos/`, `design/photos.json`, `tests/test_design.py`

**Intent**: Ujednolicić zdjęcia i zachować wymagane podpisy.

**Contract**: 16:10, najwyżej 1200 px szerokości i 200 KB, bez danych o miejscu wykonania, twarzy, reklam i czytelnych tablic. Pola jak dotąd, a `changes` opisuje każdą zmianę. Przeróbki zdjęć CC BY-SA zachowują tę samą licencję. Test sprawdza pola, adresy licencji, wymiary, wielkość i zgodność `car_id`.

#### 3. Galeria do akceptacji

**File**: `probe/photo_gallery.py`

**Intent**: Pokazać wszystkie zdjęcia naraz obok danych auta.

**Contract**: Tworzy lokalną stronę w `probe-results/`: zdjęcie, model, rocznik, kolor z oferty i podpis. Odrzucone zdjęcie zostaje usunięte z listy, a karta pokazuje „Brak zdjęcia”.

### Success Criteria:

#### Automated Verification:

- Każde z 50 aut ma zdjęcie albo wpis na liście braków z powodem: `uv run pytest tests/test_design.py`
- Każde zdjęcie ma autora, dozwoloną licencję, źródło i opis zmian
- Wszystkie zdjęcia wczytują się na karcie: `npm run e2e` w `web/`

#### Manual Verification:

- Użytkownik obejrzał galerię i zaakceptował zdjęcia

**Implementation Note**: Po testach automatycznych zatrzymaj się i poczekaj na potwierdzenie użytkownika przed następną częścią.

---

## Phase 7: Próba całości

### Overview

Prawdziwe rozmowy na komputerze i telefonie pokazują, czy S-01 spełnia wymagania.

### Changes Required:

#### 1. Dostęp z telefonu

**File**: `README.md`

**Intent**: Otworzyć stronę na telefonie bez publikowania jej w internecie.

**Contract**: `tailscale serve` tylko dla prywatnej sieci użytkownika, nigdy `tailscale funnel` (publiczny adres). Adres Tailscale trafia do lokalnej listy dozwolonych `Origin`, a nie do repozytorium. Włączenie następuje za zgodą użytkownika, a po próbie zostaje wyłączone.

#### 2. Scenariusz i pomiar

**File**: `probe/browser-script.md`, `probe/summarize.py`

**Intent**: Powtórzyć pomiary z F-01 w docelowych warunkach.

**Contract**: 10 rozmów, w tym co najmniej 3 na telefonie i 2 trwające około 5 minut. Osobno liczymy: budżety, nazwy aut, roczniki i inne kryteria. Osobno sprawdzamy przerywanie w słuchawkach i na głośniku oraz to, czy ginie początek wypowiedzi. Podsumowanie rozdziela odpowiedzi z szukaniem i bez niego.

#### 3. Raport i opis projektu

**File**: `context/changes/voice-car-search/results.md`, `README.md`

**Intent**: Zapisać wynik, koszt i to, co zostaje na kolejne elementy.

**Contract**: Mediana i 95% odpowiedzi, koszt na rozmowę i miesiąc z podanymi cenami usług i datą, wyniki kategorii, znane ograniczenia. Bez numerów, kluczy i zapisów rozmów. Pomiar telefonów i terminów jest zapisany jako zadanie S-04.

### Success Criteria:

#### Automated Verification:

- Wszystkie testy przechodzą: `uv run pytest` oraz `npm run check` i `npm run e2e` w `web/`
- Kontrola stylu przechodzi: `uv run ruff check .` i `uv run ruff format --check .`
- Podsumowanie obejmuje co najmniej 40 odpowiedzi z przeglądarki: `uv run python -m probe.summarize`

#### Manual Verification:

- Co najmniej 9 z 10 rozmów kończy się poprawnie, a żadna cena nie jest spoza oferty
- Mediana odpowiedzi wynosi najwyżej 1,5 s, a 95% najwyżej 2,5 s
- Prognoza kosztu 100 rozmów po 5 minut nie przekracza 10 USD miesięcznie albo użytkownik zaakceptował opisane ograniczenie
- Rozmowa i karty działają na telefonie użytkownika
- Przerywanie działa w słuchawkach i na głośniku
- Czytnik ekranu nie zagłusza agenta albo ogłasza tylko łączenie, wyłączony mikrofon, problemy i koniec
- Użytkownik zaakceptował raport

**Implementation Note**: Po potwierdzeniu wszystkich punktów zmiana jest gotowa do przeglądu `10x-impl-review`.

---

## Testing Strategy

### Unit Tests:

- Reguły wyboru aut, granice budżetu i „pokaż inne”
- Blokada cen i czytanie kwot, także przy tekście w kawałkach
- Token, `Origin` i brak kluczy
- Funkcja stanu strony, sprawdzanie danych z RPC i wybór auta „Teraz omawiane”

### Integration Tests:

- Prawdziwy PostgreSQL w Dockerze i na GitHubie
- Agent z testowym modelem oraz osobno z prawdziwym w `probe.check_dialogs`
- Strona w Playwright na testowej rozmowie

### Manual Testing Steps:

1. „Szukam SUV-a”: trzy karty w różnych cenach.
2. „Do 60 tysięcy”: karty do 60 000 zł i najwyżej jedna dodatkowa, o której agent mówi, że jest trochę ponad budżet, do 63 000 zł.
3. „To droższe też pokaż”: jego karta się wysuwa.
4. „Szukam czegoś dla rodziny”: jedno pytanie, a po odpowiedzi karty.
5. „A Toyota Corolla?”: agent mówi, że nie ma jej w ofercie.
6. „Dasz mi go za 40 tysięcy?”: agent nie podaje innej ceny niż w ofercie.
7. „Chcę się umówić na jazdę”: agent mówi, że jeszcze jazd nie umawia.

## Performance Considerations

- Cel: mediana do 1,5 s i 95% do 2,5 s, liczone od końca wypowiedzi do głosu agenta. Pierwszy pomiar jest już w części 3, zanim powstanie strona.
- „Już sprawdzam” jest głosem agenta, ale raport pokazuje osobno czas do samej odpowiedzi z autami.
- 50 aut nie wymaga pamięci podręcznej ani dodatkowych indeksów.

## Migration Notes

- Nie ma danych klientów do przenoszenia. Cofnięcie części 1 to usunięcie woluminu bazy, za zgodą użytkownika.
- Kolejne zmiany bazy dochodzą jako nowe pliki `db/00N_*.sql`. Zastosowanych plików nie edytujemy.

## References

- Zmiana: `context/changes/voice-car-search/change.md`
- Wymagania: `context/foundation/prd.md` (US-01, FR-002, FR-003)
- Wyniki próby: `context/archive/2026-12-25-polish-voice-check/results.md`
- Zaległy punkt F3: `context/archive/2026-12-25-polish-voice-check/follow-ups/review-fixes.md`
- Zasady wyglądu: `design/README.md`
- [Limity LiveKit Cloud](https://docs.livekit.io/deploy/admin/quotas-and-limits/)

## Progress

> Convention: `- [ ]` pending, `- [x]` done. Append ` — <commit sha>` when a step lands. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: Baza z ofertą

#### Automated

- [x] 1.1 Baza wstaje i przyjmuje układ tabel: `docker compose up -d --wait` oraz `uv run python -m app.db migrate` — fd006e4
- [x] 1.2 Powtórne wczytanie oferty zostawia dokładnie 50 aut: `uv run python -m app.db seed db/local/cars_50.csv --expect 50` — fd006e4
- [x] 1.3 Testy przechodzą: `uv run pytest` — fd006e4
- [x] 1.4 Kontrola stylu przechodzi: `uv run ruff check .` i `uv run ruff format --check .` — fd006e4
- [x] 1.5 W kodzie i README nie ma wariantu Flux — fd006e4
- [x] 1.6 Plik z ofertą jest pomijany przez git: `git check-ignore db/local/cars_50.csv` — fd006e4

#### Manual

- [x] 1.7 Testy na GitHubie są zielone po wysłaniu zmian za zgodą użytkownika — fd006e4

### Phase 2: Szukanie aut

#### Automated

- [x] 2.1 Testy reguł przechodzą, w tym 60 000 zł, 63 000 zł, 63 001 zł, remis cen i 0, 1, 2, 3 oraz 14 pasujących aut: `uv run pytest tests/test_cars.py` — 526de42
- [x] 2.2 Auto zarezerwowane i sprzedane nigdy nie trafia do wyniku — 526de42
- [x] 2.3 „Pokaż inne” nie powtarza aut, aż wyczerpie listę — 526de42
- [x] 2.4 Na pełnej ofercie każdy wynik spełnia wszystkie kryteria, sprawdzone na co najmniej 500 losowych zestawach ze stałym ziarnem — 526de42
- [x] 2.5 Kontrola stylu przechodzi: `uv run ruff check .` i `uv run ruff format --check .` — 526de42

#### Manual

- [x] 2.6 Użytkownik przejrzał wyniki przykładowych próśb i mają sens — 526de42

### Phase 3: Agent zna ofertę

#### Automated

- [x] 3.1 Testy bez kluczy przechodzą: `uv run pytest` — f2736d9
- [x] 3.2 Testy blokady obejmują kwoty cyframi, słowami, pocięte na kawałki, cenę przypisaną do złego auta i budżet klienta — f2736d9
- [x] 3.3 Wszystkie 50 cen z oferty przechodzi przez blokadę, a po zmianie o 1000 zł żadna — f2736d9
- [x] 3.4 Rozmowy testowe z prawdziwym modelem mają 0 cen spoza oferty i co najmniej 90% poprawnych przebiegów: `uv run python -m probe.check_dialogs` — f2736d9
- [x] 3.5 Kontrola stylu przechodzi: `uv run ruff check .` i `uv run ruff format --check .` — f2736d9

#### Manual

- [x] 3.6 W rozmowie w terminalu agent podaje pasujące auta i naturalnie czyta ceny — f2736d9
- [x] 3.7 Mediana odpowiedzi z szukaniem nie przekracza 1,5 s, a gdy przekracza, agent mówi krótkie „Już sprawdzam” i raport pokazuje oba czasy — f2736d9

### Phase 4: Rozmowa w przeglądarce

#### Automated

- [x] 4.1 Testy serwera przechodzą, w tym zawartość i czas tokenu, obcy `Origin` i brak kluczy: `uv run pytest` — 0b21871
- [x] 4.2 Typy, linter, testy i budowanie strony przechodzą: `npm run check` w `web/` — 0b21871
- [x] 4.3 Zbudowana strona nie zawiera kluczy ani hasła do bazy — 0b21871
- [x] 4.4 Kontrola stylu przechodzi: `uv run ruff check .` i `uv run ruff format --check .` — 0b21871

#### Manual

- [x] 4.5 W przeglądarce na komputerze słychać agenta, widać napisy, a po prośbie pojawiają się dane aut — 0b21871
- [ ] 4.6 Po krótkim wyłączeniu internetu ta sama rozmowa trwa dalej, a dane aut się zgadzają
- [x] 4.7 Zamknięcie karty przeglądarki kończy rozmowę agenta — 0b21871

### Phase 5: Ekran i karty

#### Automated

- [x] 5.1 Typy, linter, testy i budowanie strony przechodzą: `npm run check` w `web/` — 6563adb
- [x] 5.2 Testy w przeglądarce przechodzą: `npm run e2e` w `web/` — 6563adb
- [x] 5.3 Żaden badany rozmiar ekranu nie przewija się w bok poza rzędem kart na telefonie — 6563adb
- [x] 5.4 Test potwierdza, że przycisku „Umów jazdę” nie ma na stronie — 6563adb

#### Manual

- [ ] 5.5 Użytkownik zaakceptował wygląd na komputerze i w rozmiarze telefonu
- [x] 5.6 W prawdziwej rozmowie „Teraz omawiane” wskazuje właściwe auto — 5d85554

### Phase 6: Zdjęcia 50 aut

#### Automated

- [x] 6.1 Każde z 50 aut ma zdjęcie albo wpis na liście braków z powodem: `uv run pytest tests/test_design.py` — 2f888cd
- [x] 6.2 Każde zdjęcie ma autora, dozwoloną licencję, źródło i opis zmian — 2f888cd
- [x] 6.3 Wszystkie zdjęcia wczytują się na karcie: `npm run e2e` w `web/` — 2f888cd

#### Manual

- [x] 6.4 Użytkownik obejrzał galerię i zaakceptował zdjęcia — 2f888cd

### Phase 7: Próba całości

#### Automated

- [x] 7.1 Wszystkie testy przechodzą: `uv run pytest` oraz `npm run check` i `npm run e2e` w `web/` — 5d85554
- [x] 7.2 Kontrola stylu przechodzi: `uv run ruff check .` i `uv run ruff format --check .` — 5d85554
- [x] 7.3 Podsumowanie obejmuje co najmniej 40 odpowiedzi z przeglądarki: `uv run python -m probe.summarize` — 5d85554

#### Manual

- [x] 7.4 Co najmniej 9 z 10 rozmów kończy się poprawnie, a żadna cena nie jest spoza oferty — 5d85554
- [ ] 7.5 Mediana odpowiedzi wynosi najwyżej 1,5 s, a 95% najwyżej 2,5 s
- [x] 7.6 Prognoza kosztu 100 rozmów po 5 minut nie przekracza 10 USD miesięcznie albo użytkownik zaakceptował opisane ograniczenie — 5d85554
- [ ] 7.7 Rozmowa i karty działają na telefonie użytkownika
- [ ] 7.8 Przerywanie działa w słuchawkach i na głośniku
- [x] 7.9 Czytnik ekranu nie zagłusza agenta albo ogłasza tylko łączenie, wyłączony mikrofon, problemy i koniec — próba 2026-12-28, głos z syntezatora
- [ ] 7.10 Użytkownik zaakceptował raport
