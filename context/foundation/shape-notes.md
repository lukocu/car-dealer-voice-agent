---
project: "Car Dealer Voice Agent"
context_type: greenfield
created: 2026-12-25
updated: 2026-12-25
product_type: web-app
target_scale:
  users: small
  qps: low
  data_volume: small
timeline_budget:
  mvp_weeks: 4
  hard_deadline: null
  after_hours_only: true
checkpoint:
  current_phase: 8
  phases_completed: [1, 2, 3, 4, 5, 6, 7]
  gray_areas_resolved:
    - topic: "budżet"
      decision: "tanie demo; LLM z kredytów Google Cloud (10 USD/mies.), reszta w darmowych limitach"
    - topic: "odbiorca demo"
      decision: "właściciele salonów"
    - topic: "główny problem"
      decision: "nikt nie odbiera po godzinach"
    - topic: "wejście klienta"
      decision: "link z kodem dostępu, bez konta"
    - topic: "dostęp do panelu"
      decision: "tylko pracownik, po haśle; bez podziału na role"
    - topic: "twardy termin"
      decision: "brak"
    - topic: "czas"
      decision: "działająca wersja w ok. 4 tygodnie; do 16 tygodni łącznie z ulepszeniami"
    - topic: "karty aut na ekranie"
      decision: "w głównym przebiegu"
    - topic: "oferta i zdjęcia"
      decision: "50 aut; zdjęcia poglądowe z Wikimedia Commons, wybierane przez użytkownika z miniatur"
    - topic: "jazdy równolegle"
      decision: "najwyżej dwie o tej samej godzinie, każda innym autem"
    - topic: "wyprzedzenie rezerwacji"
      decision: "od następnego dnia do 14 dni naprzód"
    - topic: "retencja danych jazdy"
      decision: "7 dni po terminie jazdy, także w kalendarzu"
    - topic: "limit linku"
      decision: "5 rozmów, 14 dni"
  frs_drafted: 9
  quality_check_status: accepted
---

# Shape notes

## Seed idea

Słowa użytkownika, bez zmian:

Chcę zbudować agenta głosowego AI dla salonu samochodowego, który rozmawia po polsku, umawia jazdy próbne i pokazuje w panelu, jak poszła rozmowa. Projekt ma trafić do mojego portfolio i udowodnić, że umiem dostarczyć działające rozwiązanie AI, a nie samą makietę.

Po skończeniu projektu:

1. Klient mówi, czego szuka, a agent podaje pasujące auta z oferty.
2. Agent umawia jazdę próbną na wolny termin i zapisuje ją w kalendarzu.
3. Agent nie zmyśla cen ani terminów. Gdy czegoś nie wie, przekazuje sprawę człowiekowi.
4. Po rozmowie w panelu są zapis, ocena i powód, jeśli klient się nie umówił.
5. Całość da się pokazać w 2-3 minuty.

Uznam projekt za udany, gdy:

- agent odpowiada zwykle w około 1,5 sekundy
- 9 z 10 testowych rozmów kończy się poprawnie
- w testach nie pada żadna zmyślona cena ani termin

Czego nie robię w pierwszej wersji: prawdziwego numeru telefonu, SMS-ów, połączenia z systemami salonu, serwisu, oddzwaniania i ankiet.

## Vision & Problem Statement

Gdy klient chce zapytać o auto po godzinach pracy salonu, nikt nie odbiera. Agent głosowy ma wtedy podać pasujące auta z oferty i umówić jazdę próbną.

Podstawa: użytkownik o tym czytał. Źródło i skala problemu nie są zapisane, a rozmów z salonami nie było.

## User & Persona

**Primary persona:** właściciel salonu samochodowego. Ogląda demo i ocenia, czy takie rozwiązanie przydałoby się u niego.

Z agentem rozmawia klient, który szuka auta po godzinach pracy salonu.

## Success Criteria

### Primary

- Klient przechodzi całą drogę: otwiera link, mówi, czego szuka, słyszy 2-3 auta i widzi ich karty, wybiera auto i termin, potwierdza powtórzone dane, a jazda zostaje zapisana. Wynik rozmowy jest widoczny w panelu.
- 9 z 10 testowych rozmów kończy się poprawnie.
- Całość da się pokazać w 2-3 minuty.

### Secondary

- Nowoczesny wygląd i wygodna obsługa (UI/UX).

### Guardrails

- Ani razu nie pada zmyślona cena lub termin.
- Ani razu nie powstają dwie jazdy tym samym autem w tym samym czasie.
- Agent odpowiada zwykle w około 1,5 sekundy.

## Timeline acknowledgment

2026-12-25: użytkownik podał do 16 tygodni pracy po godzinach. Po ostrzeżeniu o koszcie długiego projektu wybrał działającą wersję w ok. 4 tygodnie, a resztę czasu na ulepszenia.

## User Stories

### US-01: Klient umawia jazdę próbną po godzinach

- **Given** klient z ważnym linkiem i salon z wolnym terminem
- **When** mówi, czego szuka, wybiera jedno z podanych aut i termin oraz potwierdza powtórzone dane
- **Then** jazda jest zapisana w kalendarzu, a pracownik widzi rozmowę w panelu

Warunki: jazdę można umówić od następnego dnia do 14 dni naprzód; o tej samej godzinie odbywają się najwyżej dwie jazdy, każda innym autem.

## Functional Requirements

### Rozmowa

- FR-001: Klient can rozpocząć rozmowę głosową z linku z kodem dostępu. Priority: must-have
  > Socrates: Ryzyko: ktoś prześle link dalej albo kod zniechęci właściciela salonu. Decyzja: zostaje; kod jest w linku, więc nic się nie wpisuje, a link ma limit rozmów i datę ważności.
- FR-002: Klient can powiedzieć, czego szuka, i usłyszeć 2-3 pasujące auta z oferty. Priority: must-have
  > Socrates: Ryzyko: nic dokładnie nie pasuje. Decyzja: zostaje; agent mówi, że nie ma takiego auta, i dopytuje, z czego klient może zrezygnować.
- FR-003: Klient can zobaczyć na ekranie karty aut, o których mówi agent. Priority: must-have
  > Socrates: Ryzyko: karty wydłużają pracę, a w danych nie ma zdjęć. Decyzja: zostaje; karta ma zdjęcie poglądowe z podpisem „zdjęcie poglądowe” oraz autora i licencję. Oferta zmniejszona do 50 aut.
- FR-004: Klient can wybrać auto i wolny termin jazdy próbnej. Priority: must-have
  > Socrates: Ryzyko: nieznane godziny jazd. Decyzja: zostaje; jazdy pon.-pt. 9-17 i sob. 9-13, po 60 minut.
- FR-005: Klient can potwierdzić powtórzone dane i zapisać jazdę. Priority: must-have
  > Socrates: Ryzyko: każda dodatkowa informacja wydłuża rozmowę i zwiększa ryzyko błędu. Decyzja: zostaje; agent zbiera tylko imię i numer telefonu.
- FR-006: Klient can zostać przekazany do człowieka, gdy agent czegoś nie wie. Priority: must-have
  > Socrates: Ryzyko: po godzinach nikt nie odbierze. Decyzja: zostaje; powstaje prośba o kontakt widoczna w panelu. Powody: klient o to prosi; negocjacja ceny, kredyt lub zamiana auta; agent dwa razy nie zrozumiał klienta; brak odpowiedzi w bazie, jeśli klient zgodzi się na kontakt.

### Panel

- FR-007: Pracownik can wejść do panelu po haśle. Priority: must-have
  > Socrates: Ryzyko: właściciel salonu nie zobaczy panelu sam. Decyzja: zostaje; użytkownik pokazuje panel na spotkaniu i w filmie, hasło zna tylko on.
- FR-008: Pracownik can zobaczyć zapis rozmowy, ocenę i powód braku rezerwacji. Priority: must-have
  > Socrates: Ryzyko: ocena liczbowa jest niejasna. Decyzja: zostaje; ocena mówi o szansie na sprzedaż (gorący, ciepły lub zimny klient) i ma uzasadnienie.
- FR-009: Pracownik can zobaczyć umówione jazdy w Google Calendar. Priority: must-have
  > Socrates: Ryzyko: dodatkowa integracja. Decyzja: zostaje; jazdy są widoczne w Google Calendar.

## Business Logic

Aplikacja dopasowuje prośbę klienta do prawdziwej oferty i wolnych terminów, a po rozmowie ocenia szansę na sprzedaż i podaje powód braku rezerwacji.

- Gdy nic nie pasuje, agent mówi o tym i dopytuje, z czego klient może zrezygnować.
- Gdy odpowiedzi nie ma w bazie, agent mówi, że nie wie, i proponuje kontakt z handlowcem. Decyduje klient.
- Jazda jest zapisywana dopiero po potwierdzeniu danych przez klienta.

## Non-Functional Requirements

- Od końca wypowiedzi klienta do głosu agenta mija zwykle najwyżej 1,5 s, a w 95% przypadków najwyżej 2,5 s. Cele do sprawdzenia pomiarem.
- Klient na początku rozmowy słyszy i widzi, że rozmawia z asystentem AI.
- Zapisy rozmów i numery telefonów znikają po 7 dniach. Dane umówionej jazdy, także w kalendarzu, znikają 7 dni po jej terminie. Wyjątek: przykładowe rozmowy na demo, w całości zmyślone, nie są usuwane.
- Każde zdjęcie auta jest podpisane jako poglądowe i ma podanego autora oraz licencję.
- Nie powstają nagrania dźwięku.
- Rozmowa i karty aut działają na komputerze i na telefonie.
- Miesięczny koszt działania nie przekracza 10 USD.

## Access Control

- **Klient:** wchodzi przez link z kodem dostępu. Nie zakłada konta. Link pozwala na 5 rozmów i działa 14 dni. Bez ważnego kodu nie zacznie rozmowy.
- **Pracownik:** wchodzi do panelu po haśle. Jedno konto, bez podziału na role.
- Klient nie ma dostępu do panelu.

## Non-Goals

- Prawdziwy numer telefonu: rozmowa odbywa się w przeglądarce.
- SMS-y: potwierdzenie pada w rozmowie.
- Połączenie z systemami salonu: demo działa na własnej, fikcyjnej ofercie.
- Umawianie serwisu: v1 dotyczy tylko sprzedaży aut.
- Oddzwanianie przez agenta: prośba o kontakt trafia do panelu.
- Ankiety po rozmowie: nie są potrzebne, żeby pokazać główny przebieg.
- Obsługa wielu salonów: demo pokazuje jeden salon.
- Zmiana i odwołanie jazdy głosem: odłożone na później.
- Inne języki niż polski: odłożone na później.

## Open Questions

1. Ile kontaktów po godzinach tracą salony i ile je to kosztuje? Potrzebne źródło albo rozmowa z salonem. Nie blokuje budowy.

## Quality cross-check

Brak luk: dostęp, zasada działania, czas i lista rzeczy poza zakresem są zapisane.

## Forward: technical notes

Poza PRD; do wykorzystania przy wyborze stacku. Propozycje do sprawdzenia, nie decyzje.

- Dane demo: `D:\Repos\car-sale-ads\salon\cars_50.sql`, 50 używanych aut, ceny z ogłoszeń z 2021 r. Pełna lista 150 aut: `cars.sql`.
- Zdjęcia: w etapie budowy skrypt zbiera propozycje z Wikimedia Commons z autorem i licencją, użytkownik wybiera z miniatur. Nazwa pliku od numeru auta. Zamazanie tablicy trzeba oznaczyć jako zmianę zdjęcia.
- Kalendarz pracownika z FR-009: Google Calendar (wybór użytkownika).
- Wybrane: Python, FastAPI, PostgreSQL, React z TypeScript, publiczne repozytorium GitHub.
- Kandydaci do potwierdzenia pomiarem: Deepgram Nova-3 (STT), Gemini Flash-Lite (LLM), Google Chirp 3 HD (TTS). Rozmowę prowadzi LiveKit Agents z LiveKit Cloud Build.
- Uruchomienie: najpierw komputer użytkownika z linkiem przez tunel, potem Google Cloud.
- Do zmierzenia najpierw: polskie STT (numery, daty, marki) oraz opóźnienia LLM i TTS.
- Azure TTS odpada w pierwszym wyborze: wtyczka LiveKit bez streamingu.
