---
project: "Car Dealer Voice Agent"
version: 1
status: draft
created: 2026-12-25
updated: 2026-12-28
prd_version: 1
main_goal: quality
top_blocker: time
milestone_id: after-hours-test-drive
milestone_seq: 1
milestone_status: open
---

# Roadmap: Car Dealer Voice Agent

> Na podstawie `context/foundation/prd.md` (v1), notatek z `shape-notes.md` i `tech-stack.md` oraz sprawdzonego stanu kodu.
> Dokument edytujemy w miejscu; kolejny etap kontynuuje ten plik. Do archiwum trafia tylko wtedy, gdy zastąpi go niezależna roadmapa.
> Elementy są w kolejności zależności. Tabela „At a glance” to spis treści.

## Milestone

**M-1: Jazda próbna po godzinach** — Status: open

- **Intent:** Klient po godzinach pracy salonu znajduje głosem auto i umawia jazdę próbną, a pracownik widzi wynik rozmowy. Całość działa naprawdę i dobrze wygląda.
- **Source materials:** `context/foundation/prd.md` (v1)
- **Done when:** każdy element F-NN i S-NN poniżej ma status `done`, a do tego spełnione są kryteria sukcesu z PRD: 9 z 10 testowych rozmów kończy się poprawnie, ani razu nie pada zmyślona cena lub termin, a całość da się pokazać w 2-3 minuty.
- **Scope anchors:** FR-001 do FR-010, US-01 do US-04

## Vision recap

Gdy klient chce zapytać o auto po godzinach pracy salonu, nikt nie odbiera. Agent głosowy podaje wtedy pasujące auta z prawdziwej oferty i umawia jazdę próbną. Projekt trafia do portfolio i ma pokazać działające rozwiązanie, a nie makietę.

## North star

**S-01: Klient mówi, czego szuka, słyszy 2-3 pasujące auta i widzi ich karty** — ten element sprawdza naraz polską rozmowę, prawdziwość cen i wygląd, czyli to, od czego zależy jakość całego projektu.

> „North star” (gwiazda przewodnia) to najmniejszy działający od początku do końca fragment, który dowodzi, że pomysł ma sens. Stoi tak wcześnie, jak pozwalają zależności, bo reszta liczy się tylko wtedy, gdy on działa.

## At a glance

| ID | Change ID | Outcome (user can …) | Prerequisites | PRD refs | Status |
| --- | --- | --- | --- | --- | --- |
| F-01 | polish-voice-check | (foundation) zmierzona próba rozmowy po polsku potwierdza jakość, szybkość i koszt | — | FR-002, NFR: czas odpowiedzi, NFR: koszt miesięczny | done |
| F-02 | visual-direction | (foundation) wybrany kierunek wyglądu na podstawie inspiracji | — | FR-003, Success Criteria: Secondary (UI/UX), NFR: komputer i telefon | done |
| S-01 | voice-car-search | klient mówi, czego szuka, słyszy 2-3 pasujące auta i widzi ich karty | F-01, F-02, dane 50 aut z folderu `car-sale-ads` | US-01, FR-002, FR-003 | in-progress |
| S-02 | access-link | klient zaczyna rozmowę z linku z kodem dostępu | S-01 | US-01, FR-001 | done |
| S-03 | no-match-guidance | klient słyszy, że nic nie pasuje, i ustala, z czego może zrezygnować | S-01 | US-02, FR-002 | done |
| S-04 | test-drive-booking | klient wybiera auto i wolny termin, potwierdza dane i zapisuje jazdę | S-01 | US-01, FR-004, FR-005 | in-progress |
| S-05 | staff-conversation-view | pracownik loguje się do panelu i czyta zapis rozmowy | S-01 | US-04, FR-007, FR-008 | in-progress |
| S-06 | contact-request | klient zostawia prośbę o kontakt, a pracownik widzi ją w panelu | S-05 | US-03, FR-006 | done |
| S-07 | sales-chance-summary | pracownik widzi szansę na sprzedaż z uzasadnieniem i powód braku rezerwacji | S-04, S-05 | US-04, FR-008 | done |
| S-08 | staff-calendar | pracownik widzi umówione jazdy w swoim kalendarzu | S-04 | US-01, FR-009 | done |
| S-09 | other-cars-list | klient przewija pod kartami listę innych aut i może o nie zapytać lub umówić nimi jazdę | S-01, S-04 | US-01, FR-010 | done |

## Streams

Pomoc w czytaniu: grupuje elementy w ścieżki, które mogą iść obok siebie. Wiążąca jest kolejność zależności opisana niżej.

| Stream | Theme | Chain | Note |
| --- | --- | --- | --- |
| A | Rozmowa o autach | `F-01` → `S-01` → `S-03` | Najpierw jakość rozmowy, bo od niej zależy cała reszta. |
| B | Wygląd | `F-02` | Łączy się ze ścieżką A w `S-01`. |
| C | Rezerwacja | `S-04` → `S-08` | Zaczyna się po `S-01` ze ścieżki A. |
| D | Panel pracownika | `S-05` → `S-06` → `S-07` | Zaczyna się po `S-01`; `S-07` potrzebuje też `S-04` ze ścieżki C, a nie potrzebuje `S-06`. |
| E | Dostęp klienta | `S-02` | Zaczyna się po `S-01`; potrzebny przed pokazaniem rozmowy komukolwiek z zewnątrz. |
| F | Inne auta | `S-09` | Zaczyna się po `S-01` i `S-04`; zmienia ekran rozmowy, więc najlepiej przed próbami na telefonie. |

## Baseline

Stan kodu na `2026-12-25`, sprawdzony w plikach i potwierdzony przez użytkownika.

- **Frontend:** absent — brak strony i jej konfiguracji
- **Backend / API:** partial — szkielet z adresem `/health` w `app/main.py` i jeden test w `tests/test_health.py`
- **Data:** absent — brak bazy w projekcie; dane 50 aut są gotowe w osobnym folderze `car-sale-ads`
- **Auth:** absent — brak logowania i kodów dostępu
- **Deploy / infra:** absent — brak repozytorium Git, automatycznych testów i konfiguracji wdrożenia
- **Observability:** absent — brak logów i pomiarów

## Foundations

### F-01: Próba rozmowy po polsku

- **Outcome:** (foundation) krótka próbna rozmowa po polsku działa, a zmierzone wyniki pokazują, czy usługi mowy i model AI spełniają cele jakości, szybkości i kosztu.
- **Change ID:** polish-voice-check
- **PRD refs:** FR-002, NFR: czas odpowiedzi, NFR: koszt miesięczny
- **Unlocks:** S-01; rozstrzyga pytanie, których usług mowy i modelu AI użyć; daje sposób mierzenia czasu odpowiedzi w kolejnych elementach
- **Prerequisites:** —
- **Parallel with:** F-02
- **Blockers:** —
- **Unknowns:**
  - Czy użytkownik ma już konta i klucze do usług wskazanych w `.env.example`? — Owner: user. Block: no.
  - Czy polskie numery telefonów, daty i marki aut są rozpoznawane wystarczająco dobrze? — Owner: team. Block: no.
- **Risk:** Stoi na początku, bo zbyt wolna lub niezrozumiała rozmowa zmienia dobór usług, a po zbudowaniu ekranów taka zmiana kosztuje więcej.
- **Status:** done

### F-02: Kierunek wyglądu

- **Outcome:** (foundation) kierunek wyglądu jest wybrany na podstawie inspiracji i spisany w krótkich zasadach dla ekranu rozmowy i karty auta, na telefon i komputer.
- **Change ID:** visual-direction
- **PRD refs:** FR-003, Success Criteria: Secondary (UI/UX), NFR: komputer i telefon
- **Unlocks:** S-01; daje wzorzec, z którym porównujemy wygląd kolejnych ekranów
- **Prerequisites:** —
- **Parallel with:** F-01
- **Blockers:** —
- **Unknowns:**
  - Które przykłady z Mobbin i podobnych galerii najlepiej oddają oczekiwany styl? — Owner: user. Block: no.
- **Risk:** Stoi przed pierwszym ekranem, żeby nie przerabiać go później; obejmuje tylko ekran rozmowy i kartę auta, bo projektowanie wszystkiego naraz pochłonęłoby czas.
- **Status:** done

## Slices

### S-01: Rozmowa z kartami aut

- **Outcome:** klient mówi, czego szuka, słyszy 2-3 pasujące auta i widzi ich karty. Na początku słyszy i widzi, że rozmawia z asystentem AI.
- **Change ID:** voice-car-search
- **PRD refs:** US-01, FR-002, FR-003
- **Prerequisites:** F-01, F-02, dane 50 aut z folderu `car-sale-ads`
- **Parallel with:** —
- **Blockers:** —
- **Unknowns:**
  - Które zdjęcia poglądowe z podanym autorem i licencją pasują do 50 aut? — Owner: user. Block: no.
- **Risk:** Agent może podać cenę spoza oferty, dlatego automatyczny test zgodności z ofertą powstaje już tutaj, a nie na końcu.
- **Status:** in-progress

### S-02: Wejście z linku

- **Outcome:** klient zaczyna rozmowę z linku z kodem dostępu, bez zakładania konta. Link pozwala na 5 rozmów i działa 14 dni.
- **Change ID:** access-link
- **PRD refs:** US-01, FR-001
- **Prerequisites:** S-01
- **Parallel with:** S-03, S-04, S-05, S-06, S-07, S-08
- **Blockers:** —
- **Unknowns:** —
- **Risk:** Bez limitu rozmów przesłany dalej link mógłby przekroczyć budżet, więc ten element musi być gotowy przed pierwszym pokazem na zewnątrz.
- **Status:** done

### S-03: Gdy nic nie pasuje

- **Outcome:** klient słyszy wprost, że nie ma takiego auta, i ustala z agentem, z czego może zrezygnować.
- **Change ID:** no-match-guidance
- **PRD refs:** US-02, FR-002
- **Prerequisites:** S-01
- **Parallel with:** S-02, S-04, S-05, S-06, S-07, S-08
- **Blockers:** —
- **Unknowns:** —
- **Risk:** Przy braku wyników agent najłatwiej zmyśla, więc ten przypadek ma własny element i własne testy.
- **Status:** done

### S-04: Umówienie jazdy próbnej

- **Outcome:** klient wybiera auto i wolny termin, potwierdza powtórzone dane i zapisuje jazdę. Dane jazdy znikają 7 dni po jej terminie.
- **Change ID:** test-drive-booking
- **PRD refs:** US-01, FR-004, FR-005
- **Prerequisites:** S-01
- **Parallel with:** S-02, S-03, S-05, S-06
- **Blockers:** —
- **Unknowns:** —
- **Risk:** Dwie osoby mogą wybrać to samo auto i godzinę jednocześnie, dlatego blokada podwójnej jazdy musi działać przy samym zapisie, a nie tylko w rozmowie.
- **Status:** in-progress

### S-05: Panel z zapisem rozmowy

- **Outcome:** pracownik loguje się hasłem do panelu i czyta zapis zakończonej rozmowy. Zapisy i numery telefonów znikają po 7 dniach.
- **Change ID:** staff-conversation-view
- **PRD refs:** US-04, FR-007, FR-008
- **Prerequisites:** S-01
- **Parallel with:** S-02, S-03, S-04, S-08
- **Blockers:** —
- **Unknowns:** —
- **Risk:** Zapisy zawierają dane klientów, więc logowanie i usuwanie danych powstają razem z panelem, a nie po nim.
- **Status:** in-progress

### S-06: Prośba o kontakt

- **Outcome:** klient zostawia prośbę o kontakt z człowiekiem, a pracownik widzi ją w panelu.
- **Change ID:** contact-request
- **PRD refs:** US-03, FR-006
- **Prerequisites:** S-05
- **Parallel with:** S-02, S-03, S-04, S-07, S-08
- **Blockers:** —
- **Unknowns:** —
- **Risk:** Prośba, której nikt nie widzi, jest pustą obietnicą, dlatego element stoi po panelu.
- **Status:** done

### S-07: Ocena szansy na sprzedaż

- **Outcome:** pracownik widzi przy rozmowie szansę na sprzedaż (gorący, ciepły lub zimny klient) z uzasadnieniem oraz powód, jeśli klient się nie umówił.
- **Change ID:** sales-chance-summary
- **PRD refs:** US-04, FR-008
- **Prerequisites:** S-04, S-05
- **Parallel with:** S-02, S-03, S-06, S-08
- **Blockers:** —
- **Unknowns:** —
- **Risk:** Ocena bez informacji o rezerwacji byłaby zgadywaniem, dlatego element czeka na rezerwację i panel.
- **Status:** done

### S-08: Jazdy w kalendarzu pracownika

- **Outcome:** pracownik widzi umówione jazdy w kalendarzu, z którego już korzysta. Wpis znika 7 dni po terminie jazdy.
- **Change ID:** staff-calendar
- **PRD refs:** US-01, FR-009
- **Prerequisites:** S-04
- **Parallel with:** S-02, S-03, S-05, S-06, S-07
- **Blockers:** —
- **Unknowns:** —
- **Risk:** Zewnętrzny kalendarz może chwilowo nie działać, więc stoi po rezerwacji, która musi zapisać się poprawnie także bez niego.
- **Status:** done

### S-09: Inne auta, które mogą zainteresować

- **Outcome:** klient widzi pod kartami od agenta estetyczną listę innych aut z oferty, przewija ją i może zapytać o każde z nich albo umówić nim jazdę. Agent wie, które auta są na liście, ale nie czyta jej sam z siebie.
- **Change ID:** other-cars-list
- **PRD refs:** US-01, FR-010
- **Prerequisites:** S-01, S-04
- **Parallel with:** S-02, S-05
- **Blockers:** —
- **Unknowns:** —
- **Risk:** Agent zna dziś tylko auta, które sam podał, więc lista bez połączenia z rozmową byłaby ozdobą, która psuje zaufanie, gdy klient o nią zapyta. Nie może też zasłaniać aut, o których mówi agent, ani spowalniać odpowiedzi.
- **Status:** done

## Backlog Handoff

| Roadmap ID | Change ID | Suggested issue title | Ready for `/10x-plan` | Notes |
| --- | --- | --- | --- | --- |
| F-01 | polish-voice-check | Sprawdzić rozmowę po polsku: jakość, szybkość, koszt | yes | Uruchom `/10x-plan polish-voice-check` |
| F-02 | visual-direction | Wybrać kierunek wyglądu na podstawie inspiracji | yes | Uruchom `/10x-plan visual-direction` |
| S-01 | voice-car-search | Rozmowa głosowa z kartami pasujących aut | no | Czeka na F-01 i F-02 |
| S-02 | access-link | Wejście do rozmowy z linku z kodem | yes | Plan gotowy: `context/changes/access-link/plan.md` |
| S-03 | no-match-guidance | Rozmowa, gdy żadne auto nie pasuje | no | Czeka na S-01 |
| S-04 | test-drive-booking | Umówienie jazdy próbnej głosem | no | Czeka na S-01 |
| S-05 | staff-conversation-view | Panel pracownika z zapisem rozmowy | no | Czeka na S-01 |
| S-06 | contact-request | Prośba o kontakt z człowiekiem | no | Czeka na S-05 |
| S-07 | sales-chance-summary | Szansa na sprzedaż i powód braku rezerwacji | no | Czeka na S-04 i S-05 |
| S-08 | staff-calendar | Umówione jazdy w kalendarzu pracownika | yes | Plan gotowy: `context/changes/staff-calendar/plan.md` |
| S-09 | other-cars-list | Lista innych aut pod kartami od agenta | yes | Plan gotowy: `context/changes/other-cars-list/plan.md` |

## Open Roadmap Questions

1. **Ile kontaktów po godzinach tracą salony i ile je to kosztuje?** — Owner: user. Potrzebne źródło albo rozmowa z salonem. Block: nic, nie wstrzymuje budowy.

## Parked

- **Prawdziwy numer telefonu** — Why parked: PRD §Non-Goals; rozmowa odbywa się w przeglądarce.
- **SMS-y** — Why parked: PRD §Non-Goals; potwierdzenie pada w rozmowie.
- **Połączenie z systemami salonu** — Why parked: PRD §Non-Goals; demo działa na własnej, fikcyjnej ofercie.
- **Umawianie serwisu** — Why parked: PRD §Non-Goals; pierwsza wersja dotyczy tylko sprzedaży aut.
- **Oddzwanianie przez agenta** — Why parked: PRD §Non-Goals; prośba o kontakt trafia do panelu.
- **Ankiety po rozmowie** — Why parked: PRD §Non-Goals; nie są potrzebne, żeby pokazać główny przebieg.
- **Obsługa wielu salonów** — Why parked: PRD §Non-Goals; demo pokazuje jeden salon.
- **Zmiana i odwołanie jazdy głosem** — Why parked: PRD §Non-Goals; odłożone na później.
- **Inne języki niż polski** — Why parked: PRD §Non-Goals; odłożone na później.
- **Przeniesienie do chmury** — Why parked: `tech-stack.md`; najpierw wszystko ma działać na komputerze użytkownika.

## Milestone History

## Done

- **F-01: (foundation) krótka próbna rozmowa po polsku działa, a zmierzone wyniki pokazują, czy usługi mowy i model AI spełniają cele jakości, szybkości i kosztu.** — Archived 2026-12-25 → `context/archive/2026-12-25-polish-voice-check/`. Lesson: —.
- **F-02: (foundation) kierunek wyglądu jest wybrany na podstawie inspiracji i spisany w krótkich zasadach dla ekranu rozmowy i karty auta, na telefon i komputer.** — Archived 2026-12-25 → `context/archive/2026-12-25-visual-direction/`. Lesson: —.
- **S-03: klient słyszy wprost, że nie ma takiego auta, i ustala z agentem, z czego może zrezygnować.** — Archived 2026-12-26 → `context/archive/2026-12-26-no-match-guidance/`. Lesson: —.
- **S-06: klient zostawia prośbę o kontakt z człowiekiem, a pracownik widzi ją w panelu.** — Archived 2026-12-27 → `context/archive/2026-12-26-contact-request/`. Lesson: —.
- **S-07: pracownik widzi przy rozmowie szansę na sprzedaż (gorący, ciepły lub zimny klient) z uzasadnieniem oraz powód, jeśli klient się nie umówił.** — Archived 2026-12-27 → `context/archive/2026-12-27-sales-chance-summary/`. Lesson: —.
- **S-08: pracownik widzi umówione jazdy w kalendarzu, z którego już korzysta. Wpis znika 7 dni po terminie jazdy.** — Archived 2026-12-27 → `context/archive/2026-12-27-staff-calendar/`. Lesson: —.
- **S-02: klient zaczyna rozmowę z linku z kodem dostępu, bez zakładania konta. Link pozwala na 5 rozmów i działa 14 dni.** — Archived 2026-12-27 → `context/archive/2026-12-27-access-link/`. Lesson: —.
- **S-09: klient widzi pod kartami od agenta estetyczną listę innych aut z oferty, przewija ją i może zapytać o każde z nich albo umówić nim jazdę. Agent wie, które auta są na liście, ale nie czyta jej sam z siebie.** — Archived 2026-12-28 → `context/archive/2026-12-27-other-cars-list/`. Lesson: —.
