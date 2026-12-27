# Ocena szansy na sprzedaż — Plan Brief

> Full plan: `context/changes/sales-chance-summary/plan.md`

## What & Why

Pracownik widzi przy rozmowie, czy klient jest gorący, ciepły czy zimny, i dlaczego. Gdy klient nie umówił jazdy, widzi też powód. Szybciej wie, komu poświęcić czas.

## Starting Point

Panel pokazuje zapis rozmów, jazdy i prośby o kontakt. O rozmowie bez jazdy mówi tylko „Bez umówionej jazdy”.

## Desired End State

Zwykle w ciągu minuty po rozmowie lista pokazuje znacznik oceny i krótkie hasło powodu. Po otwarciu rozmowy są po jednym zdaniu uzasadnienia oceny i powodu. Wszystko znika razem z rozmową po 7 dniach.

## Key Decisions Made

| Decision | Choice | Why | Source |
|---|---|---|---|
| Umówiona jazda | Zawsze „Gorący”, bez pytania AI | To pewny fakt, a nie opinia | Użytkownik |
| Za krótka rozmowa | „Za mało danych” | Lepsze niż zgadywanie | Użytkownik |
| Powód braku jazdy | Hasło ze stałej listy i jedno zdanie | Szybko się czyta i nie gubi szczegółu | Użytkownik |
| Lista | Według czasu, ze znacznikiem | Znany układ zostaje | Użytkownik |
| Kolejność prac | Najpierw trafność | Panel nie pokaże niesprawdzonych ocen | Użytkownik |
| Miejsce oceny | Serwer panelu, w tle | Agent ma za mało czasu przy końcu rozmowy | Plan |
| Klient nie podał powodu | „Nie podano powodu” | AI nie zgaduje | Plan |
| Model AI | Ten sam co w rozmowie | Bez nowej usługi, a próba dała dobry układ odpowiedzi | Plan |
| Telefon | Ukryty przed wysłaniem do oceny | Nie jest do niej potrzebny | Plan |

## Scope

**In scope:** cztery wyniki oceny, dziewięć powodów, pomiar trafności, ocena w tle z ponawianiem, lista i otwarta rozmowa, gotowe oceny przykładów.

**Out of scope:** liczby i procenty, filtry i sortowanie, ręczna zmiana oceny, powiadomienia, raporty, zmiany w rozmowie z klientem.

## Architecture / Approach

```text
Koniec rozmowy -> zapis w bazie -> jazda? -- tak -> "Gorący"
                                     |
                                    nie -> AI -> kontrola w kodzie -> zapis oceny -> panel
                                            ^            |
                                            +-- ponów <--+ (awaria lub zła odpowiedź)
Po 7 dniach -> rozmowa i ocena znikają razem
```

## Phases at a Glance

| Phase | What it delivers | Key risk |
|---|---|---|
| 1. Trafność oceny | Zasady, kontrola i pomiar na zmyślonych rozmowach | AI ocenia zbyt surowo |
| 2. Ocena w tle | Zapis, ponawianie i usuwanie | Testy nie mogą wysyłać prawdziwych rozmów |
| 3. Panel i przykłady | Znaczniki, hasła i uzasadnienia | Ocena przychodzi po otwarciu rozmowy |

**Prerequisites:** S-04 i S-05 są gotowe. Pomiar i ocenianie używają działającego już dostępu do Google.

**Estimated effort:** trzy osobne etapy, każdy z testami i krótkim sprawdzeniem ręcznym.

## Open Risks & Assumptions

- W próbie na sześciu rozmowach AI dała „zimny” klientom z prawdziwą potrzebą. Faza 1 ma to naprawić, zanim powstanie reszta.
- Zmyślone rozmowy są prostsze niż prawdziwe. Kilka ocen trzeba porównać z rozmowami na żywo.
- Ocena to pomoc dla pracownika, a nie pewna informacja. Dlatego ma dopisek „Ocena AI na podstawie rozmowy”.
- Imię wypowiedziane w rozmowie może trafić do oceny w tej samej usłudze Google, która prowadzi rozmowę.
- Koszt to szacunkowo 0,13 USD za 100 rozmów.

## Success Criteria (Summary)

- Co najmniej 90% ocen i powodów zgadza się z oczekiwanymi, a „gorący” nigdy nie myli się z „zimny”.
- Pracownik rozumie ocenę bez czytania całej rozmowy.
- Awaria AI nie psuje panelu ani rozmowy z klientem.
