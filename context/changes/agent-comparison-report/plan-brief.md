# Raport „Czy tej rozmowie można zaufać?” — Plan Brief

> Full plan: `context/changes/agent-comparison-report/plan.md`

## What & Why

Sprawdzamy na nowych rozmowach, czy agent podaje prawdziwe ceny i terminy oraz zapisuje dane tylko za zgodą. Raport pokaże też, co dają zabezpieczenia i czy warto zmienić model AI lub głos.

## Starting Point

Projekt ma 82 pisane rozmowy testowe, ale posłużyły one do poprawiania agenta. Brakuje niezależnego zestawu, porównania modeli, pomiaru kosztu w teście i wspólnego raportu.

## Desired End State

Strona `/raport/` i plik na GitHubie zaczynają się od jasnego werdyktu. Pokazują te same liczby, wykresy, przykłady i ograniczenia. Zasady testu mają commit wcześniejszy niż wyniki.

## Key Decisions Made

| Decision | Choice | Why (1 sentence) |
| --- | --- | --- |
| Warianty | Obecny model z blokadami i bez nich, 3.1 Flash-Lite, 3.8 Flash | Widać wpływ zabezpieczeń oraz tańszego i mocniejszego modelu. |
| Dane | Około 40 nowych rozmów po 5 powtórek | Stare rozmowy służyły do poprawek, więc zawyżałyby wynik. |
| Werdykt | 0 złych cen, 0 złych terminów, 0 zapisów bez zgody, co najmniej 90% poprawnych | Groźny błąd liczy się bardziej niż średnia. |
| Zmiana modelu | Te same warunki, wyraźny zysk i do 10 USD miesięcznie | Drobna różnica nie uzasadnia zmiany. |
| Limit testu | 10 USD i automatyczny stop | Koszt nie wymknie się spod kontroli. |
| Bez zabezpieczeń | Wyłączone tylko blokady wypowiedzi, tylko w teście | Aplikacja nie dostaje ryzykownego przełącznika. |
| Głos | 20 par w ciemno na darmowym planie ElevenLabs | Nazwa dostawcy nie wpływa na ocenę. |
| Forma | Strona i plik na GitHub z jednego zestawu liczb | Obie wersje zawsze mówią to samo. |

## Scope

**In scope:** narzędzie testowe, nowe rozmowy, zamrożone zasady, porównanie modeli i głosów, strona, plik na GitHub.

**Out of scope:** zmiana agenta, wyłączanie kontroli zgody, płatny plan ElevenLabs, ponowny test rozpoznawania mowy, publikacja nagrań i pełnych rozmów.

## Architecture / Approach

```
nowe rozmowy + zasady ──► commit ──► test 4 wariantów ──► results.json ──┬──► strona /raport/
                                     porównanie głosów ──►               └──► plik na GitHub
```

Test używa prawdziwego agenta i modelu, ale zapisy trzyma tylko w pamięci. Werdykt liczy kod według zasad z commita.

## Phases at a Glance

| Phase | What it delivers | Key risk |
| --- | --- | --- |
| 1. Przygotowanie testu | Cztery warianty, pomiar i stop na 10 USD | Zmiana kodu agenta nie może osłabić blokad. |
| 2. Nowe rozmowy i zasady | Zatwierdzony i zamrożony zestaw | Błędne oczekiwanie w rozmowie zaniży wynik. |
| 3. Test rozmów | Około 800 wyników i werdykt | Limity Google lub wyższe zużycie 3.8 Flash. |
| 4. Porównanie głosów | 20 ocenionych par, czas i koszt | Darmowy plan może ograniczać wybór głosu. |
| 5. Raport | Strona i plik na GitHub | Zbyt mocne wnioski z małej próby. |

**Prerequisites:** działająca baza i Google Cloud. Do fazy 4 darmowe konto ElevenLabs. Commity i wysyłka za zgodą użytkownika.
**Estimated effort:** średnia zmiana w 5 fazach. Użytkownik zatwierdza zasady, ocenia głosy i ogląda raport.

## Open Risks & Assumptions

- Szacunek 5-8 USD potwierdzi dopiero mała próba. Od 1 stycznia 2027 model 3.8 Flash kosztuje dwa razy więcej.
- Kredyt Google pokrywał obecny model. Dla nowych sprawdzimy to przed pełnym testem.
- Mocniejszy model i ElevenLabs mogą wygrać jakością, ale według obecnych wyliczeń prawdopodobnie przekroczą 10 USD miesięcznie.
- Dokładne progi „wyraźnie lepszy” i „wyraźnie tańszy” użytkownik zatwierdza w fazie 2.
- Zero błędów w teście nie oznacza zerowego ryzyka. Raport poda jego górną granicę.

## Success Criteria (Summary)

- Raport daje jednoznaczny werdykt według zasad zapisanych przed testem.
- Test kosztuje najwyżej 10 USD i nie dotyka prawdziwych zapisów.
- Strona i GitHub pokazują te same, zrozumiałe wyniki razem z ograniczeniami.
