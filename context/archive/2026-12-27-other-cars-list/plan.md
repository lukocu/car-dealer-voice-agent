# Lista innych aut Implementation Plan

## Overview

Pod kartami od asystenta pojawia się lista do 6 innych, podobnych aut z oferty. Klient może zapytać o każde z nich albo umówić nim jazdę, głosem lub przyciskiem. Asystent zna listę, ale nie czyta jej sam z siebie.

Plan powstał bez dodatkowych agentów. Kod i ofertę sprawdzono bezpośrednio, a limit wiadomości w dokumentacji LiveKit.

## Current State Analysis

- `Offer.search` (`app/cars.py`) wybiera do 3 aut, najwyżej jedno trochę droższe i najwyżej dwa najbliższe. Reszta oferty nie wychodzi poza to zapytanie.
- `DealerAgent` (`voice_agent/agent.py`) zna tylko auta z `self._cars`. `start_booking`, `show_car` i `check_drive` odrzucają inne, a blokada cen zatrzymuje ceny aut spoza tego zbioru.
- `show_car` dla auta spoza ekranu zastępuje wszystkie karty jedną.
- `CardSender` (`voice_agent/cards.py`) wysyła stronie wersjonowaną wiadomość `showCars`. Po powrocie sieci strona pyta o ostatnią przez `getCurrentCars`.
- Strona odsłania kartę, gdy asystent powie nazwę auta (`web/src/conversation/currentCar.ts`). Porównuje przy tym obiekty, a nie numery aut, więc ta sama karta w nowej wiadomości jest dla niej nowa.
- Na komputerze przewija się `.cards`. Na telefonie w pionie karty idą w bok, a w dół przewija się `.results`.

## Desired End State

Klient mówi „Szukam SUV-a do 60 tysięcy” i dostaje karty jak dziś. Gdy wszystkie są widoczne, pod nimi pojawia się lista „Posiadamy również:”. Klient naciska „Zapytaj” przy jednym z nich. Asystent przerywa, podaje jego nazwę i cenę i pyta, co klient chce wiedzieć, a auto dostaje dużą kartę obok obecnych. To samo działa po słowach „a to Audi z listy?”. Nowe szukanie dobiera listę od nowa.

### Key Discoveries:

- W ofercie jest 50 dostępnych aut i każde ma inną nazwę, więc marka z modelem wskazuje dokładnie jedno auto.
- Jedna wiadomość RPC może mieć 15 KiB ([LiveKit RPC](https://docs.livekit.io/transport/data/rpc/)). Największe 11 aut z oferty, razem z opisem zdjęć, zajmuje 8,8 kB, więc karty i lista mieszczą się w jednej.
- `Offer._find_near` już zwraca wszystkie dostępne auta z listą niespełnionych wymagań. Dobór listy może z tego korzystać.
- `session.say` omija model AI, więc odpowiedź na „Zapytaj” ma zawsze cenę z oferty i nie czeka na model.
- `parseCars` pomija nieznane pola, więc faza 1 nie psuje obecnej strony.

## What We're NOT Doing

- Lista nie jest widoczna przed pierwszymi kartami i nie zawiera całej oferty.
- Nie ma filtrów, sortowania, porównywania ani osobnej strony auta.
- Asystent nie zachęca do listy i nie wymienia jej sam.
- Nie zmieniamy zasad wyboru aut na karty ani wzmianki o aucie trochę droższym.
- Panel pracownika nie pokazuje listy.
- Nie zmieniamy bazy danych, usług mowy ani modelu AI.

## Implementation Approach

Lista idzie w tej samej wiadomości co karty. Dzięki temu zawsze do nich pasuje, a powrót po zerwaniu sieci działa bez nowego mechanizmu. Najpierw powstaje dobór, potem rozmowa o aucie z listy, a ekran na końcu. Klient widzi listę dopiero wtedy, gdy asystent umie o niej rozmawiać.

Model AI nie dostaje listy przy każdym wyniku szukania. Pobiera ją lub jedno auto z niej narzędziem, gdy klient o nią zapyta. Nie ma więc czego czytać z własnej inicjatywy, a zwykłe odpowiedzi nie są dłuższe.

### Zasady doboru

1. Kandydaci to dostępne auta, których nie ma na obecnych kartach.
2. Gdy klient podał budżet, odpadają auta droższe o ponad 5%, tak jak przy kartach.
3. Najpierw idą auta spełniające wszystkie wymagania poza budżetem, potem pozostałe.
4. W obu grupach auta już pokazane przy tych samych wymaganiach są na końcu.
5. Dalej decyduje podobieństwo do najbliższej karty: względna różnica ceny, plus 0,5 za inne nadwozie, plus 0,25 za inne paliwo. Mniej znaczy lepiej. Remis rozstrzyga niższa cena, potem numer auta.
6. Lista ma najwyżej 6 aut. Gdy pasuje mniej, jest krótsza. Pustej listy nie widać.

### Zasady ekranu i rozmowy

| Sytuacja | Co się dzieje |
|---|---|
| Nowe szukanie z wynikiem | Nowa lista razem z nowymi kartami |
| Szukanie bez żadnej karty | Karty i lista zostają bez zmian |
| „Zapytaj”, „Umów jazdę” lub pytanie głosem o auto z listy | Auto dostaje kartę na końcu obecnych i znika z listy |
| Pytanie o następne auto z listy | Zastępuje poprzednie dodane, a tamto wraca na listę |
| „To pierwsze”, „to ostatnie” | Karty, chyba że klient mówi „z listy” lub „na dole” |
| Koniec rozmowy | Karty i lista zostają, bez przycisków |

## Critical Implementation Details

- **Kolejność na ekranie.** Karty czekają na nazwę auta w głosie. Nowa lista zastępuje starą dopiero, gdy widać wszystkie nowe karty, także te odsłonięte po ciszy. Inaczej lista zdradziłaby wynik przed asystentem.
- **Karty muszą zostać.** Po dodaniu auta z listy strona dostaje te same karty jako nowe obiekty. Musi rozpoznawać je po numerze, bo inaczej znikną do chwili, gdy asystent znowu powie ich nazwy.
- **Stary przycisk.** Klient może nacisnąć auto z listy, która właśnie się zmieniła. Asystent pamięta więc auta ze wszystkich list tej rozmowy, a nie tylko z ostatniej.
- **Niepotwierdzone dane.** „Zapytaj” odkłada podsumowanie jazdy lub prośby. Późniejsze „tak” nie może go zapisać bez nowego podsumowania.

## Phase 1: Dobór aut

### Overview

Asystent razem z kartami dobiera listę i wysyła ją stronie. Klient jeszcze nic nowego nie widzi.

### Changes Required:

#### 1. Podobne auta z oferty

**File**: `app/cars.py`

**Intent**: Wybrać auta, które naprawdę mogą zainteresować klienta, bez dodatkowego wyszukiwania po kartach.

**Contract**: `SearchResult` dostaje pole `others`: do 6 aut według „Zasad doboru”. Dobór jest częścią `Offer.search` i używa tego samego połączenia. Wynik zawiera auta tylko wtedy, gdy są karty. Ta sama prośba daje zawsze tę samą kolejność. Pozostałe pola wyniku się nie zmieniają. `python -m app.cars` wypisuje też listę.

#### 2. Pamięć asystenta i wiadomość

**File**: `voice_agent/agent.py`, `voice_agent/cards.py`, `voice_agent/main.py`

**Intent**: Wysłać listę razem z kartami i pamiętać, co było na ekranie.

**Contract**: `on_cards` dostaje karty i listę. Wiadomość `showCars` ma nowe pole `others` w tym samym formacie co `cars`, a `getCurrentCars` zwraca obie części. Auto nigdy nie jest jednocześnie na karcie i na liście. Asystent trzyma auta z list osobno od `self._cars`, więc blokada cen działa jak dotąd, dopóki klient o takie auto nie zapyta. Terminal wypisuje listę pod kartami. Wynik `search_cars` dla modelu AI się nie zmienia.

#### 3. Testy

**File**: `tests/test_cars.py`, `tests/test_agent.py`, `tests/test_cards.py`, `tests/test_main.py`

**Intent**: Utrwalić zasady doboru i zgodność listy z kartami.

**Contract**: Testy obejmują budżet i granicę 5%, brak budżetu, rzadkie paliwo, mniej niż 6 aut, auto sprzedane, „pokaż inne” i szukanie bez wyniku. Sprawdzają, że największa możliwa wiadomość mieści się w 15 KiB.

### Success Criteria:

#### Automated Verification:

- Lista trzyma się budżetu, nie powtarza kart i ma stałą kolejność: `uv run pytest tests/test_cars.py`
- Karty i lista idą w jednej wiadomości poniżej 15 KiB, a wynik dla modelu AI się nie zmienia: `uv run pytest tests/test_agent.py tests/test_cards.py tests/test_main.py`
- Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Listy dla przykładowych próśb zawierają auta, które mają sens dla klienta

**Implementation Note**: Pokaż użytkownikowi listy dla kilku próśb w tabeli. Poczekaj na potwierdzenie przed fazą 2.

---

## Phase 2: Rozmowa o aucie z listy

### Overview

Asystent odpowiada na pytanie o auto z listy i umawia nim jazdę. Strona nadal nie pokazuje listy, więc fazę sprawdzają testy i pisane rozmowy.

### Changes Required:

#### 1. Auto z listy staje się kartą

**File**: `voice_agent/agent.py`

**Intent**: Mieć jedno przejście z listy na kartę dla głosu i obu przycisków.

**Contract**: Auto trafia do `self._cars` i na koniec obecnych kart, a pozostałe karty zostają na swoich miejscach. Naraz jest najwyżej jedno tak dodane auto. Przed przejściem `Offer.get_car` sprawdza, czy auto jest nadal dostępne. Gdy nie jest, znika z listy, a klient słyszy to wprost. Gdy bazy nie da się sprawdzić, asystent mówi to, co dziś przy awarii oferty.

#### 2. Przycisk „Zapytaj”

**File**: `voice_agent/agent.py`, `voice_agent/cards.py`, `voice_agent/main.py`

**Intent**: Odpowiedzieć od razu i z pewną ceną.

**Contract**: Strona wywołuje `askCar` z `car_id`, sprawdzanym jak w `bookDrive`. Kody błędów są te same. Asystent przerywa wypowiedź, zapisuje w historii, który przycisk naciśnięto, i mówi zdanie z programu: nazwa, rocznik, cena oraz pytanie, co klient chce wiedzieć. Podwójne kliknięcie nie powtarza zdania, a po kliknięciu dwóch aut liczy się ostatnie. Niepotwierdzone podsumowanie zostaje odłożone. Trwający zapis i pożegnanie działają tak samo jak przy „Umów jazdę”.

#### 3. „Umów jazdę” z listy

**File**: `voice_agent/agent.py`

**Intent**: Umówić jazdę autem, o którym asystent jeszcze nie mówił.

**Contract**: `start_booking` przyjmuje też auta z list tej rozmowy i pokazuje ich kartę. Auto spoza kart i list nadal daje `UNKNOWN_CAR`. Dalszy przebieg umawiania się nie zmienia.

#### 4. Pytanie głosem

**File**: `voice_agent/agent.py`, `voice_agent/prompt.py`

**Intent**: Rozpoznać auto po nazwie lub miejscu na liście, w jednym kroku.

**Contract**: Nowe narzędzie `show_other_car` przyjmuje opcjonalnie markę, model i numer miejsca na obecnej liście. Gdy pasuje jedno auto, pokazuje kartę i zwraca jego dane. Gdy pasuje kilka lub nic nie podano, zwraca nazwy z listy i prośbę o wybór. Gdy listy nie ma, mówi to wprost. Narzędzie należy do `SLOW_TOOLS`. Instrukcja mówi, że lista jest pod kartami, że asystent nie wspomina o niej sam i kiedy „pierwsze” oznacza listę. Gdy klient pyta, co jest na liście, asystent podaje najwyżej trzy nazwy bez cen i pyta, które auto omówić. Gdy klient podaje samą nazwę auta bez słowa o liście, asystent używa `search_cars`, tak jak dziś. Jeśli jedynym wynikiem jest auto z obecnej listy, program dodaje jego kartę do obecnych, zamiast je zastępować, i nie dobiera nowej listy.

#### 5. Testy i pisane rozmowy

**File**: `tests/test_agent.py`, `tests/test_cards.py`, `tests/test_main.py`, `probe/check_dialogs.py`

**Intent**: Sprawdzić przyciski w trudnych chwilach oraz zachowanie prawdziwego modelu AI.

**Contract**: Testy obejmują stary przycisk, podwójne kliknięcie, auto sprzedane, brak bazy, podsumowanie przed zgodą, trwający zapis i pożegnanie. Pisane rozmowy: pytanie o auto z listy po nazwie, „to drugie z listy”, „to pierwsze” o karcie, „co jest na dole?”, jazda autem z listy oraz zwykłe szukanie, w którym asystent nie wspomina o liście. Każda powtarzana jest 3 razy. Nie zapisują nic w prawdziwej bazie jazd.

### Success Criteria:

#### Automated Verification:

- Oba przyciski działają dla aut z listy, a obce i sprzedane auta są odrzucane: `uv run pytest tests/test_agent.py tests/test_cards.py tests/test_main.py`
- „Zapytaj” nie zapisuje niepotwierdzonych danych i nie gubi trwającego zapisu: `uv run pytest tests/test_agent.py`
- Pisane rozmowy o liście przechodzą 3 razy z rzędu, a wcześniejsze nadal działają: `uv run python -m probe.check_dialogs`
- Wszystkie testy i kontrola stylu przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Zdanie po naciśnięciu „Zapytaj” brzmi naturalnie na próbce głosu

**Implementation Note**: Próbka używa obecnego głosu i zmyślonej sytuacji. Poczekaj na potwierdzenie użytkownika przed fazą 3.

---

### Dopisek po wdrożeniu (2026-12-28)

W rozmowie próbnej klient zapytał o auto z listy po nazwie, a asystent odpowiedział, że takiego nie ma. Dlatego, gdy klient nazwie auto, którego danych asystent jeszcze nie ma, program dopisuje do jego słów przypomnienie, żeby najpierw je sprawdzić: przez `show_other_car`, gdy auto jest na obecnej liście, a w innym razie przez `search_cars`. To zmienia punkt 4, który kazał wtedy zawsze używać `search_cars`. Oba narzędzia dodają kartę auta z listy do obecnych kart.

Po przeglądzie: szukanie dodaje kartę do obecnych tylko wtedy, gdy klient podał markę lub model i nie prosił o inne auta. „Pokaż inne” pomija auta, które dostały kartę z listy.

## Phase 3: Lista na ekranie

### Overview

Klient widzi listę pod kartami i korzysta z niej na komputerze i telefonie.

### Changes Required:

#### 1. Stan listy

**File**: `web/src/conversation/cars.ts`, `web/src/conversation/conversation.ts`, `web/src/conversation/currentCar.ts`, `web/src/conversation/livekit.ts`, `web/src/conversation/scripted.ts`

**Intent**: Pokazać listę we właściwej chwili i nie zgubić kart.

**Contract**: `parseCars` sprawdza `others` tak samo ściśle jak `cars`. Brak pola to pusta lista, a złe pole odrzuca wiadomość. `ConversationView` ma listę widoczną na ekranie, zmienianą według „Critical Implementation Details”. Karty są rozpoznawane po numerze auta. Auta z widocznej listy można umówić tak jak auta z kart. `Conversation` dostaje `askAbout(carId)`, które nic nie robi w czasie przerwy w połączeniu, tak jak `bookDrive`. Nowa rozmowa zostawia starą listę bez przycisków do pierwszego nowego wyniku.

#### 2. Wygląd listy

**File**: `web/src/components/OtherCars.tsx`, `web/src/components/CarCard.tsx`, `web/src/components/Results.tsx`, `web/src/App.tsx`, `web/src/styles/card.css`

**Intent**: Dać wybór, który nie konkuruje z autami od asystenta.

**Contract**: Nagłówek „Posiadamy również:” i zwykła lista. Pozycja ma małe zdjęcie, nazwę, rok, przebieg, paliwo, cenę, „Zapytaj” i „Umów jazdę” oraz autora i licencję zdjęcia. Pod nagłówkiem jest napis „Zdjęcia poglądowe”. Przyciski są drugorzędne, bez zielonego tła i ramki „Teraz omawiane”. Czytnik ekranu słyszy przy przycisku nazwę auta. Brak zdjęcia i zepsuty plik wyglądają jak na karcie. Kolory i rozmiary pochodzą z `tokens.css`. Pole dotyku ma co najmniej 44 na 44 px.

#### 3. Przewijanie i telefon

**File**: `web/src/components/Results.tsx`, `web/src/styles/screen.css`

**Intent**: Zmieścić listę bez zasłaniania kart i paska rozmowy.

**Contract**: Na komputerze i telefonie w poziomie karty i lista przewijają się razem w `.results`, a lista jest w dwóch kolumnach, gdy jest miejsce. W pionie karty nadal idą w bok, lista jest pod nimi w jednej kolumnie, a pasek rozmowy zostaje na dole. Strona nie przewija się w bok. Gdy klient przegląda listę, kolejne zdania asystenta nie przewijają ekranu z powrotem. Nowy wynik szukania i naciśnięcie przycisku na liście przewijają do właściwej karty. Pojawienie się listy nie przesuwa kart ani zaznaczenia. Gdy naciśnięta pozycja znika z listy, zaznaczenie przechodzi na kartę tego auta.

#### 4. Testy i opis

**File**: `web/src/conversation/cars.test.ts`, `web/src/conversation/currentCar.test.ts`, `web/src/conversation/livekit.test.ts`, `web/src/App.test.tsx`, `web/e2e/screen.spec.ts`, `design/README.md`, `README.md`, `probe/browser-script.md`

**Intent**: Sprawdzić listę we wszystkich układach i dopisać ją do zasad wyglądu.

**Contract**: Testy obejmują 0, 1 i 6 aut, zmianę listy w trakcie mówienia, powrót po zerwaniu sieci, koniec rozmowy, klawiaturę, czytnik ekranu, ograniczony ruch i zepsute zdjęcie. Skrypt próby używa zmyślonych danych.

### Success Criteria:

#### Automated Verification:

- Lista pojawia się po ostatniej nowej karcie, a karty nie znikają po pytaniu o auto z listy: `npm run check` w `web/`
- Lista działa na komputerze i telefonie, także z klawiatury i bez zdjęcia: `npm run e2e` w `web/`
- Zbudowana strona i wszystkie testy Pythona przechodzą: `uv run pytest`, `uv run ruff check .` i `uv run ruff format --check .`

#### Manual Verification:

- Na komputerze lista wygląda spokojniej niż karty i nie przeszkadza w rozmowie
- „Zapytaj”, „Umów jazdę” i pytanie głosem o auto z listy działają w prawdziwej rozmowie
- Na telefonie listę wygodnie się przewija, a karty i pasek rozmowy zostają dostępne
- Czas do pierwszego głosu nie jest wyraźnie dłuższy niż przed zmianą

**Implementation Note**: Przed próbą zatrzymaj starego agenta, zbuduj stronę i uruchom ponownie oba programy. Próbę na telefonie można połączyć z odłożonymi próbami S-01.

---

## Testing Strategy

### Unit Tests:

- Dobór: budżet, kolejność, remisy, mało kandydatów.
- Asystent: przejście z listy na kartę, przyciski, narzędzie, odłożone podsumowanie.
- Strona: sprawdzanie danych, chwila pokazania listy, karty rozpoznawane po numerze.

### Integration Tests:

- Szukanie na bazie testowej razem z listą.
- Pisane rozmowy z prawdziwym modelem AI.
- Pełny ekran w obu orientacjach telefonu i na komputerze.

### Manual Testing Steps:

1. Powiedz „Szukam SUV-a do 60 tysięcy” i poczekaj, aż pojawią się karty i lista.
2. Naciśnij „Zapytaj” przy aucie z listy, a potem zapytaj o jego przebieg.
3. Zapytaj głosem o inne auto z listy i sprawdź, że pierwsze karty zostały.
4. Naciśnij „Umów jazdę” na liście i odpowiedz na pytanie o dzień. Nie potwierdzaj zapisu.
5. Powtórz na telefonie w pionie i w poziomie.

## Performance Considerations

Dobór czyta 50 wierszy z lokalnej bazy w tym samym wątku co szukanie. Porównaj czas `Offer.search` przed zmianą i po niej. Różnica ma być mniejsza niż 20 ms, bo dłuższej klient mógłby usłyszeć jako ciszę. Małe zdjęcia wczytują się dopiero, gdy są blisko ekranu.

## Migration Notes

Baza się nie zmienia. Stara strona pominie pole `others`, a nowa strona przyjmie wiadomość bez niego. Każdą fazę można wycofać osobno, od ostatniej.

## References

- Roadmapa: `context/foundation/roadmap.md`, S-09; wymagania: FR-010 w `context/foundation/prd.md`
- Zasady wyglądu: `design/README.md`
- Wzór przycisku: `start_booking` w `voice_agent/agent.py` i `accept_bookings` w `voice_agent/cards.py`
- LiveKit: [RPC](https://docs.livekit.io/transport/data/rpc/)

## Progress

> Convention: `- [ ]` pending, `- [x]` done. Append ` — <commit sha>` when a step lands. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: Dobór aut

#### Automated

- [x] 1.1 Lista trzyma się budżetu, nie powtarza kart i ma stałą kolejność — 8470a8b
- [x] 1.2 Karty i lista idą w jednej wiadomości poniżej 15 KiB, a wynik dla modelu AI się nie zmienia — 8470a8b
- [x] 1.3 Wszystkie testy i kontrola stylu przechodzą — 8470a8b

#### Manual

- [x] 1.4 Listy dla przykładowych próśb zawierają auta, które mają sens dla klienta — 8470a8b

### Phase 2: Rozmowa o aucie z listy

#### Automated

- [x] 2.1 Oba przyciski działają dla aut z listy, a obce i sprzedane auta są odrzucane — b648ca9
- [x] 2.2 „Zapytaj” nie zapisuje niepotwierdzonych danych i nie gubi trwającego zapisu — b648ca9
- [x] 2.3 Pisane rozmowy o liście przechodzą 3 razy z rzędu, a wcześniejsze nadal działają — b648ca9
- [x] 2.4 Wszystkie testy i kontrola stylu przechodzą — b648ca9

#### Manual

- [x] 2.5 Zdanie po naciśnięciu „Zapytaj” brzmi naturalnie na próbce głosu — b648ca9

### Phase 3: Lista na ekranie

#### Automated

- [x] 3.1 Lista pojawia się po ostatniej nowej karcie, a karty nie znikają po pytaniu o auto z listy — 67f54e1
- [x] 3.2 Lista działa na komputerze i telefonie, także z klawiatury i bez zdjęcia — 67f54e1
- [x] 3.3 Zbudowana strona i wszystkie testy Pythona przechodzą — 67f54e1

#### Manual

- [ ] 3.4 Na komputerze lista wygląda spokojniej niż karty i nie przeszkadza w rozmowie
- [x] 3.5 „Zapytaj”, „Umów jazdę” i pytanie głosem o auto z listy działają w prawdziwej rozmowie — próba 2026-12-28, głos z syntezatora
- [ ] 3.6 Na telefonie listę wygodnie się przewija, a karty i pasek rozmowy zostają dostępne
- [x] 3.7 Czas do pierwszego głosu nie jest wyraźnie dłuższy niż przed zmianą — próba 2026-12-28, głos z syntezatora
