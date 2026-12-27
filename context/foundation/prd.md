---
project: "Car Dealer Voice Agent"
version: 1
status: draft
created: 2026-12-25
context_type: greenfield
product_type: web-app
target_scale:
  users: small
  qps: low
  data_volume: small
timeline_budget:
  mvp_weeks: 4
  hard_deadline: null
  after_hours_only: true
---

# Car Dealer Voice Agent

## Vision & Problem Statement

Gdy klient chce zapytać o auto po godzinach pracy salonu, nikt nie odbiera. Agent głosowy ma wtedy podać pasujące auta z oferty i umówić jazdę próbną.

Projekt trafia do portfolio i ma udowodnić, że autor umie dostarczyć działające rozwiązanie AI, a nie samą makietę. Skala problemu nie jest potwierdzona (zobacz Open Questions).

## User & Persona

**Primary persona:** właściciel salonu samochodowego. Ogląda demo i ocenia, czy takie rozwiązanie przydałoby się u niego.

### Secondary persona

Klient, który szuka auta po godzinach pracy salonu i rozmawia z agentem.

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

## User Stories

### US-01: Klient umawia jazdę próbną po godzinach

- **Given** klient z ważnym linkiem i salon z wolnym terminem
- **When** mówi, czego szuka, wybiera jedno z podanych aut i termin oraz potwierdza powtórzone dane
- **Then** jazda jest zapisana w kalendarzu, a pracownik widzi rozmowę w panelu

#### Acceptance Criteria

- Agent podaje 2-3 auta, a ich karty są widoczne na ekranie.
- Agent proponuje tylko wolne terminy: pon.-pt. 9-17 i sob. 9-13, po 60 minut.
- Jazdę można umówić od następnego dnia do 14 dni naprzód.
- O tej samej godzinie odbywają się najwyżej dwie jazdy, każda innym autem.
- Agent zbiera imię i numer telefonu i powtarza dane przed zapisem.
- Bez potwierdzenia klienta jazda nie zostaje zapisana.

### US-02: Żadne auto nie pasuje

- **Given** klient, którego wymagań nie spełnia żadne auto z oferty
- **When** mówi, czego szuka
- **Then** agent mówi, że nie ma takiego auta, i dopytuje, z czego klient może zrezygnować

### US-03: Sprawa trafia do człowieka

- **Given** klient, który prosi o człowieka, chce negocjować cenę, pyta o kredyt lub zamianę auta, albo którego agent dwa razy nie zrozumiał
- **When** agent rozpoznaje taką sytuację
- **Then** powstaje prośba o kontakt widoczna w panelu

#### Acceptance Criteria

- Gdy odpowiedzi nie ma w danych salonu, agent mówi, że nie wie, i proponuje kontakt. Prośba powstaje tylko za zgodą klienta.
- Agent nie obiecuje, że ktoś odbierze od razu.

### US-04: Pracownik sprawdza rozmowę

- **Given** zakończona rozmowa i pracownik zalogowany do panelu
- **When** otwiera tę rozmowę
- **Then** widzi zapis, szansę na sprzedaż (gorący, ciepły lub zimny klient) z uzasadnieniem oraz powód, jeśli klient się nie umówił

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
- FR-010: Klient can przewinąć pod kartami od agenta listę innych aut z oferty, które mogą go zainteresować, i zapytać o nie albo umówić nimi jazdę. Priority: must-have
  > Socrates: Ryzyko: lista odciągnie uwagę od aut, o których mówi agent, albo klient zapyta o auto, którego agent nie zna z rozmowy. Decyzja: zostaje; lista jest spokojniejsza niż karty od agenta, pochodzi z tej samej oferty, a agent nie czyta jej sam z siebie, ale wie, co na niej jest.

### Panel

- FR-007: Pracownik can wejść do panelu po haśle. Priority: must-have
  > Socrates: Ryzyko: właściciel salonu nie zobaczy panelu sam. Decyzja: zostaje; użytkownik pokazuje panel na spotkaniu i w filmie, hasło zna tylko on.
- FR-008: Pracownik can zobaczyć zapis rozmowy, ocenę i powód braku rezerwacji. Priority: must-have
  > Socrates: Ryzyko: ocena liczbowa jest niejasna. Decyzja: zostaje; ocena mówi o szansie na sprzedaż (gorący, ciepły lub zimny klient) i ma uzasadnienie.
- FR-009: Pracownik can zobaczyć umówione jazdy w swoim kalendarzu. Priority: must-have
  > Socrates: Ryzyko: dodatkowa integracja. Decyzja: zostaje; jazdy są widoczne w kalendarzu, z którego pracownik już korzysta.

## Non-Functional Requirements

- Od końca wypowiedzi klienta do głosu agenta mija zwykle najwyżej 1,5 s, a w 95% przypadków najwyżej 2,5 s. Cele do sprawdzenia pomiarem.
- Klient na początku rozmowy słyszy i widzi, że rozmawia z asystentem AI.
- Zapisy rozmów i numery telefonów znikają po 7 dniach. Dane umówionej jazdy, także w kalendarzu, znikają 7 dni po jej terminie. Wyjątek: przykładowe rozmowy na demo, w całości zmyślone, nie są usuwane.
- Nie powstają nagrania dźwięku.
- Rozmowa i karty aut działają na komputerze i na telefonie.
- Każde zdjęcie auta jest podpisane jako poglądowe i ma podanego autora oraz licencję.
- Miesięczny koszt działania nie przekracza 10 USD.

## Business Logic

Aplikacja dopasowuje prośbę klienta do prawdziwej oferty i wolnych terminów, a po rozmowie ocenia szansę na sprzedaż i podaje powód braku rezerwacji.

Na wejściu są słowa klienta, oferta 50 aut i wolne terminy. Na wyjściu są pasujące auta, zapisana jazda lub prośba o kontakt oraz ocena rozmowy.

Ceny i terminy, które słyszy klient, zawsze pochodzą z oferty i grafiku salonu. Gdy nic nie pasuje albo brakuje odpowiedzi, aplikacja mówi o tym wprost.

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

1. **Ile kontaktów po godzinach tracą salony i ile je to kosztuje?** Decyduje: użytkownik. Potrzebne źródło albo rozmowa z salonem. Nie blokuje budowy.
