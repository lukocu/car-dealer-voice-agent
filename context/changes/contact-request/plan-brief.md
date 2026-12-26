# Prośba o kontakt z pracownikiem — Plan Brief

> Full plan: `context/changes/contact-request/plan.md`

## What & Why

Klient może poprosić o kontakt z człowiekiem, gdy agent sam nie pomoże. Pracownik widzi prośbę w panelu, więc sprawa nie ginie razem z rozmową.

## Starting Point

Agent umawia jazdy, a panel pokazuje zakończone rozmowy. Przy kredycie, negocjacji lub odwołaniu jazdy agent nie ma dokąd przekazać sprawy.

## Desired End State

Po zgodzie klienta prośba od razu trafia na górę panelu. Pracownik widzi imię i sprawę, po rozwinięciu numer, a po kontakcie klika „Załatwione”.

## Key Decisions Made

| Decision | Choice | Why | Source |
|---|---|---|---|
| Miejsce w panelu | „Do kontaktu” nad rozmowami | Prośby nie da się przeoczyć | Użytkownik |
| Zbierane dane | Imię, numer i sprawa z rozmowy | Krótka rozmowa, a pracownik wie, po co dzwoni | Użytkownik |
| Niezrozumienia | Dwa z rzędu | Pojedyncze błędy w długiej rozmowie nie przeszkadzają | Użytkownik |
| Zmiana jazdy | Agent proponuje przekazanie prośby | Sam nie może zmienić kalendarza | Użytkownik |
| Kolejność | Panel przed rozmową | Agent nie przyjmie prośby, której nikt nie widzi | Użytkownik |
| Chwila zapisu | Od razu po zgodzie | Zerwana rozmowa nie gubi prośby | Plan |
| Numer w panelu | Dopiero po rozwinięciu | Tak samo jak w zapisie rozmowy | Plan, wzór S-05 |
| Pomyłka pracownika | „Cofnij” po „Załatwione” | Przypadkowe kliknięcie nie gubi klienta | Plan |
| Próby w terminalu | Bez zapisu w bazie | Nie zaśmiecają panelu | Plan |

## Scope

**In scope:** propozycja kontaktu, zgoda, zapis, karta klienta, lista w panelu, „Załatwione”, usuwanie po 7 dniach, zmyślony przykład.

**Out of scope:** dzwonienie i SMS-y, pora kontaktu, powiadomienia, zmiana jazd, przypisywanie pracowników, ochrona przed nadużyciami (S-02).

## Architecture / Approach

```text
Klient: "tak" -> zgoda sprawdzona w kodzie -> prośba w bazie -> panel (do ok. 10 s)
                                                 ^
Koniec rozmowy -> zapis rozmowy -> powiązanie ---+
Po 7 dniach   -> usunięcie prośby i rozmowy
```

## Phases at a Glance

| Phase | What it delivers | Key risk |
|---|---|---|
| 1. Zapis prośby | Baza, powiązanie i usuwanie | Podwójny zapis po awarii |
| 2. Panel pracownika | „Do kontaktu”, „Załatwione”, przykład | Odświeżanie w trakcie czytania |
| 3. Rozmowa i ekran klienta | Propozycja, zgoda i karta | Pomylenie zgody na jazdę i na prośbę |

**Prerequisites:** S-05 jest gotowe w kodzie. Do fazy 3 potrzebne są rozmowa na żywo i ustawiony PIN panelu.

**Estimated effort:** trzy osobne etapy, każdy z testami i krótkim sprawdzeniem ręcznym.

## Open Risks & Assumptions

- Niezałatwiona prośba też znika po 7 dniach, bo tego wymaga PRD.
- Prośba o odwołanie nie zwalnia terminu. Panel nie ma jeszcze zmiany jazd.
- Dwa niezrozumienia ocenia model AI. Sprawdzą to pisane rozmowy i rozmowa na żywo.
- Na ekranie klienta jest jedna karta naraz. Prośba może zastąpić kartę zapisanej jazdy.

## Success Criteria (Summary)

- Każda zapisana prośba ma wyraźną zgodę i trafia do panelu.
- Agent nie obiecuje, kiedy ktoś się odezwie.
- Pracownik dociera do numeru jednym rozwinięciem i może zamknąć sprawę.
