# Panel pracownika z zapisem rozmowy — Plan Brief

> Full plan: `context/changes/staff-conversation-view/plan.md`

## What & Why

Pracownik loguje się hasłem i czyta, o czym klient rozmawiał z asystentem. Bez tego salon wie o umówionej jeździe, ale nie wie, czego klient szukał i dlaczego zrezygnował.

## Starting Point

Rozmowy zapisują się dziś w plikach do pomiarów na komputerze. Nie widać w nich, czy rozmowa się skończyła ani jaką jazdę umówiono. Projekt nie ma logowania.

## Desired End State

Pod `/panel/` jest lista rozmów z ostatnich 7 dni. Po otwarciu widać całą rozmowę, a przy umówionej jeździe także imię i numer. Bez hasła nie da się odczytać niczego.

## Key Decisions Made

| Decision | Choice | Why (1 sentence) | Source |
|---|---|---|---|
| Co jest na liście | Rozmowy, w których klient coś powiedział, także urwane | Nie ma pustych wpisów, a widać, kto zrezygnował. | Plan |
| Imię i numer | Dopiero po otwarciu rozmowy | Listę można pokazać na spotkaniu i w filmie. | Plan |
| Rozmowy na pokaz | Gotowy zestaw zmyślonych przykładów | Panel nie jest pusty, a dane klientów na pewno znikają. | Plan |
| Długość logowania | 12 godzin, „Wyloguj” działa od razu | Jedno logowanie na dzień pracy. | Plan |
| Konto | Jedno, z hasłem, bez ról | Tak ustala PRD. | PRD |
| Usuwanie | 7 dni od końca rozmowy | Tak ustala PRD, a panel pilnuje tego też przy odczycie. | PRD |
| Miejsce zapisu | Baza, jeden wiersz po końcu rozmowy | Panel nie zależy od plików do pomiarów i nie widzi trwających rozmów. | Plan |
| PIN zamiast hasła | 4 cyfry, użytkownik wpisuje je sam na komputerze, w bazie jest tylko skrót | Wystarcza do pokazu, bo aplikacja nie jest publikowana. | Plan |
| Zgadywanie hasła | 5 prób, potem 15 minut przerwy dla tego adresu | Zatrzymuje zgadywanie, a nie wyrzuca zalogowanych. | Plan |
| Strona | Osobna od strony klienta | Klient nie pobiera kodu panelu. | Plan |

## Scope

**In scope:**

- zapis zakończonych rozmów w bazie i usuwanie po 7 dniach
- logowanie, sesje, wylogowanie i ochrona przed zgadywaniem
- lista i rozmowa na komputerze i telefonie
- cztery zmyślone rozmowy na pokaz

**Out of scope:**

- ocena szansy (S-07), prośba o kontakt (S-06), kalendarz (S-08)
- role, wiele kont i odzyskiwanie hasła
- podgląd na żywo, nagrania, wyszukiwanie, edycja i eksport

## Architecture / Approach

Agent zbiera wypowiedzi w pamięci i po końcu rozmowy zapisuje je w PostgreSQL razem z kopią umówionej jazdy. Osobna strona panelu czyta je przez adresy `/api/staff`, które wymagają czynnej sesji. Istniejące codzienne sprzątanie usuwa też stare rozmowy.

## Phases at a Glance

| Phase | What it delivers | Key risk |
|---|---|---|
| 1. Zapis rozmowy | Rozmowa w bazie i usuwanie po 7 dniach | Zgubiona ostatnia wypowiedź przy rozłączeniu |
| 2. Logowanie i dostęp do danych | Hasło, sesja i zamknięte adresy | Adres, który zapomni sprawdzić sesję |
| 3. Ekrany panelu | Logowanie, lista i rozmowa | Czytelność długiej rozmowy na telefonie |
| 4. Przykłady i próba | Zestaw na pokaz i sprawdzenie na żywo | Wymaga czasu przy komputerze |

**Prerequisites:** działająca baza w Dockerze i rozmowa z S-01. Hasło i część 4 wymagają użytkownika przy komputerze.
**Estimated effort:** 4 osobne części. Trzy pierwsze można zatwierdzać z telefonu.

## Open Risks & Assumptions

- Próby na żywo z S-01 i S-04 są odłożone. Ich wynik może jeszcze zmienić rozmowę, którą pokazuje panel.
- Gdy proces agenta padnie albo baza nie działa w chwili zakończenia, rozmowa nie trafi do panelu. Zostanie w pliku do pomiarów.
- Klient może sam powiedzieć imię w pierwszym zdaniu, które widać na liście. Numer telefonu jest tam zakrywany, imię nie.
- Licznik błędnych haseł zeruje się po ponownym uruchomieniu serwera.

## Success Criteria (Summary)

- Zakończona rozmowa jest w panelu w ciągu 15 sekund, z poprawnym imieniem, numerem i terminem.
- Bez hasła żaden adres nie oddaje treści rozmowy.
- Po 7 dniach rozmowa klienta nie jest widoczna i znika z bazy.
