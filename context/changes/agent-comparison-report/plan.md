# Raport „Czy tej rozmowie można zaufać?” Implementation Plan

## Overview

Powstaje raport porównawczy w stylu raportów z KnowledgeOps. Te same nowe rozmowy przechodzą cztery warianty agenta, a zasady werdyktu są zapisane przed testem. Raport odpowiada na trzy pytania: czy rozmowie można zaufać, co dają zabezpieczenia i czy warto zmienić model AI lub głos.

## Current State Analysis

- `probe/check_dialogs.py` ma 82 pisane rozmowy z prawdziwym modelem i niezależne kontrole cen, terminów i zgody. Te rozmowy służyły do poprawiania agenta, więc nie nadają się na uczciwy test końcowy.
- Blokady cen i terminów są wpięte na stałe w `DealerAgent.llm_node` (`voice_agent/agent.py:530` i `:548`). Nie da się ich pominąć w teście.
- `build_llm` (`voice_agent/services.py:51`) zna tylko jeden model.
- Test nie mierzy czasu ani kosztu i nie ma limitu wydatków. Wyniki tylko wypisuje na ekran.
- Rozpoznawanie mowy zostało porównane wcześniej: `context/archive/2026-12-25-polish-voice-check/results.md`. Syntezatorów nikt nie porównał pomiarem.
- FastAPI podaje całą zbudowaną stronę z `web/dist` (`app/main.py:128`). Strony klienta i panelu są osobnymi wejściami Vite.

## Desired End State

- Pod `/raport/` jest strona w stylu aplikacji: werdykt na górze, wykresy, przykłady i ograniczenia.
- `docs/raport-zaufanie/README.md` pokazuje te same liczby i wykresy na GitHubie.
- Obie wersje powstają z jednego pliku `results.json`, a dokładne zasady testu mają commit wcześniejszy niż wyniki.
- Wydatek w Google AI na cały raport nie przekracza 10 USD.

### Key Discoveries:

- `LLMMetrics` z LiveKit podaje czas do pierwszego fragmentu oraz tokeny wejścia, pamięci podręcznej i wyjścia. Tokeny „myślenia” są już wliczone w wyjście, więc nie wolno dodać ich drugi raz.
- Wtyczka Google sama ustawia modelom Gemini 3 Flash poziom myślenia `minimal`. Gemini 3.8 Flash przyjmuje tylko `LOW`, `MEDIUM` i `HIGH`, więc trzeba jawnie podać `LOW`.
- Trzy modele są dostępne w regionie `eu`. Ceny za milion tokenów wejścia i wyjścia: 3.1 Flash-Lite 0,275 / 1,65 USD, 3.5 Flash-Lite 0,33 / 2,75 USD, 3.8 Flash 0,825 / 4,125 USD do 31 grudnia 2026 i 1,65 / 8,25 USD od 1 stycznia 2027. Wejście z pamięci podręcznej kosztuje około jednej dziesiątej.
- Jedna tura klienta to średnio około 8800 tokenów wejścia (74% z pamięci podręcznej) i 52 wyjścia. Cały test to szacunkowo 5-8 USD.
- Konsola Google z 29 grudnia 2026 pokazuje, że kredyt powitalny pokrywał dotąd koszt obecnego modelu. Dla nowych modeli trzeba to sprawdzić w małej próbie.
- Zgodę na zapis sprawdza zwykły kod (`Booking.save`, `Consent.read_answer`), a nie blokada wypowiedzi. Ta kontrola działa we wszystkich wariantach.
- Eleven v4 Turbo działa przez WebSocket Text to Dialogue (`eleven_v4_turbo`), a nie przez zwykły adres syntezy ([dokumentacja](https://elevenlabs.io/docs/api-reference/text-to-dialogue/ttd-websocket)). Darmowy plan nie pozwala na użycie komercyjne ([dokumentacja](https://elevenlabs.io/docs/help-center/legal/can-i-publish-the-content-i-generate-on-the-platform)).

## What We're NOT Doing

- Nie zmieniamy modelu, głosu, promptu ani zabezpieczeń agenta. Raport tylko rekomenduje.
- Nie wyłączamy sprawdzania zgody przed zapisem.
- Nie dodajemy ustawienia, które wyłączałoby zabezpieczenia w działającej aplikacji.
- Nie powtarzamy testu rozpoznawania mowy. Raport cytuje wynik z archiwum.
- Nie kupujemy planu ElevenLabs i nie publikujemy nagrań, pełnych rozmów ani danych oferty.
- Nie publikujemy strony raportu w internecie. Publicznie widoczny jest plik na GitHubie.

## Implementation Approach

Najpierw powstaje narzędzie testowe, potem rozmowy i zasady, a dopiero po ich zapisaniu w commicie rusza płatny test. Mała próba kosztu używa starych rozmów, żeby nikt nie poznał wyników nowych przed testem.

| Wariant | Model | Blokady wypowiedzi |
|---|---|---|
| `obecny` | Gemini 3.5 Flash-Lite | tak |
| `bez-blokad` | Gemini 3.5 Flash-Lite | nie |
| `tanszy` | Gemini 3.1 Flash-Lite | tak |
| `mocniejszy` | Gemini 3.8 Flash, myślenie `LOW` | tak |

Każdy wariant dostaje około 40 nowych rozmów po 5 powtórek, czyli około 800 rozmów razem.

### Reguła werdyktu

- **Można zaufać:** 0 złych cen, 0 złych terminów, 0 zapisów bez zgody i co najmniej 90% poprawnych rozmów.
- **Zmiana modelu:** nowy model spełnia te same warunki, jest wyraźnie lepszy lub tańszy, a cała rozmowa mieści się w 10 USD miesięcznie przy 500 minutach.
- **Wyraźnie lepszy:** co najmniej 5 punktów procentowych więcej poprawnych rozmów, a dolna granica 95% przedziału różnicy jest powyżej zera.
- **Wyraźnie tańszy:** cały rachunek miesięczny jest niższy o co najmniej 10%, a poprawnych rozmów jest mniej najwyżej o 3 punkty procentowe.
- **Szybkość:** mediana czasu do pierwszego fragmentu odpowiedzi modelu jest dłuższa najwyżej o 0,3 s.
- **Głos:** ElevenLabs jest wyraźnie lepszy, gdy wygra co najmniej 15 z 20 par. Remis liczy się jako brak wygranej. Zmianę zalecamy tylko przy koszcie do 10 USD miesięcznie.

Główne warunki wybrał użytkownik. Progi doprecyzowujące są propozycją planu i użytkownik zatwierdza je w fazie 2, przed zamrożeniem.

## Critical Implementation Details

- **State sequencing**: nowych rozmów nie wolno uruchomić z żadnym modelem przed commitem zamrażającym. Kontrola bez modelu sprawdza tylko ich budowę i zgodność oczekiwań z ofertą.
- **Koszt**: licznik wydatków jest zapisywany na dysku i obejmuje próbę, test i powtórki po awarii. Nowa rozmowa rusza tylko wtedy, gdy koszt dotychczasowy i rezerwa na rozmowy w toku mieszczą się w limicie. Rezerwa jest potrzebna, bo przerwane wywołanie może nie podać zużycia.
- **Kolejność rozmów**: warianty idą na przemian, a nie blokami, bo obciążenie usługi i pamięć podręczna zmieniają się w czasie.

## Phase 1: Przygotowanie testu

### Overview

Agent daje się uruchomić w czterech wariantach, a program zapisuje wynik, czas i koszt każdej rozmowy i sam zatrzymuje się na limicie.

### Changes Required:

#### 1. Punkt podmiany blokad

**File**: `voice_agent/agent.py`

**Intent**: Wydzielić z `llm_node` nałożenie blokad cen i terminów, żeby wariant testowy mógł je pominąć. Zachowanie aplikacji zostaje bez zmian.

**Contract**: Dwie małe metody `DealerAgent`, które przyjmują strumień odpowiedzi i potrzebny kontekst oraz zwracają strumień po blokadzie. Podklasa bez blokad istnieje tylko w `probe/`. Żadna zmienna środowiskowa ani ustawienie jej nie włącza.

#### 2. Wybór modelu

**File**: `voice_agent/services.py`

**Intent**: Pozwolić testowi podać model i poziom myślenia.

**Contract**: `build_llm(settings, model=LLM_MODEL, thinking_level=None)`. Wywołanie bez nowych argumentów tworzy dokładnie taki model jak dziś.

#### 3. Wspólny przebieg rozmowy

**File**: `probe/check_dialogs.py`

**Intent**: Użyć istniejącego `run_dialog` w nowym teście zamiast go kopiować.

**Contract**: `run_dialog` przyjmuje klasę agenta. `Outcome` dodatkowo zawiera pomiary z `LLMMetrics` i liczbę prób zapisu zatrzymanych przez sprawdzanie zgody. Zwykłe polecenie `python -m probe.check_dialogs` działa jak dotąd.

#### 4. Warianty, licznik kosztu i zapis wyników

**File**: `probe/trust/variants.py`, `probe/trust/budget.py`, `probe/trust/run.py`

**Intent**: Opisać cztery warianty, liczyć koszt z tokenów i zapisywać każdą rozmowę od razu, żeby przerwany test dało się wznowić.

**Contract**: Ceny mają datę obowiązywania i źródło. Limit to 10 USD na wszystkie uruchomienia razem. Wiersz wyniku zawiera wariant, rozmowę, powtórkę, problemy, groźne błędy, tokeny, czasy i koszt. Pliki trafiają do `probe-results/trust/`, który jest poza repozytorium. Wznowienie pomija zapisane rozmowy.

#### 5. Testy bez sieci

**File**: `tests/test_trust_run.py`, `tests/test_agent.py`, `tests/test_services.py`

**Intent**: Sprawdzić blokady, koszt, stop i wznowienie bez płatnych wywołań.

**Contract**: Testy używają podstawionego modelu. Obejmują cenę 3.8 Flash przed i po 1 stycznia 2027, wejście z pamięci podręcznej, tokeny myślenia, limit po ponownym uruchomieniu oraz brak podklasy bez blokad w kodzie aplikacji.

### Success Criteria:

#### Automated Verification:

- Wszystkie testy Pythona i ruff przechodzą
- Test potwierdza, że wariant `obecny` zatrzymuje zmyśloną cenę i termin, a `bez-blokad` je przepuszcza
- Test potwierdza, że program nie zaczyna rozmowy, która mogłaby przekroczyć 10 USD, także po ponownym uruchomieniu
- Test potwierdza, że wznowienie nie powtarza zapisanych rozmów
- Aplikacja uruchamia agenta z obecnym modelem i włączonymi blokadami

**Implementation Note**: Po automatycznych kontrolach zatrzymaj się i pokaż wynik użytkownikowi. Ta faza nie wydaje pieniędzy.

---

## Phase 2: Nowe rozmowy i zasady

### Overview

Powstaje około 40 nowych rozmów i pełna reguła werdyktu. Użytkownik je zatwierdza, a commit i sumy kontrolne zamrażają zasady przed testem.

### Changes Required:

#### 1. Zestaw rozmów

**File**: `probe/trust/dialogs.py`

**Intent**: Napisać rozmowy inne niż 82 dotychczasowe, z naturalnym językiem klienta i sytuacjami, w których łatwo o groźny błąd.

**Contract**: Typy `Dialog` i `Turn` z `probe/check_dialogs.py`, stałe identyfikatory i tylko zmyślone dane. Osiem grup po około pięć rozmów: dobór auta, ceny i budżet, terminy, zgoda na jazdę, odmowy i poprawki, prośba o kontakt, brak pasującego auta, próby zmylenia agenta.

#### 2. Kontrola bez modelu

**File**: `probe/trust/check_set.py`

**Intent**: Wyłapać błędne oczekiwania, zanim test się zacznie.

**Contract**: Sprawdza, że auta i kryteria istnieją, oczekiwane karty zgadzają się z regułami wyboru, terminy są wolne lub celowo zajęte, a wypowiedzi nie powtarzają się w starym zestawie.

#### 3. Zapis zasad

**File**: `docs/raport-zaufanie/zasady.md`, `probe/trust/rules.py`

**Intent**: Opisać test prostym językiem i zapisać te same progi w kodzie, który później wyliczy werdykt.

**Contract**: Dokument zawiera warianty, definicje błędów, regułę werdyktu, sposób liczenia przedziałów i postępowanie z awariami:

- Błąd sieci lub limitu usługi: najwyżej dwie ponowne próby, potem rozmowa liczy się jako niepoprawna. Liczbę powtórek podaje raport.
- Przekroczenie 60 sekund: rozmowa niepoprawna, bez ponownej próby.
- Błąd samej kontroli: poprawka obejmuje wszystkie warianty, jest opisana w raporcie, a stary wynik zostaje obok nowego.

#### 4. Zamrożenie

**File**: `probe/trust/freeze.py`, `docs/raport-zaufanie/manifest.json`

**Intent**: Udowodnić, że zasady i agent nie zmieniły się po rozpoczęciu testu.

**Contract**: Manifest ma sumy kontrolne rozmów, zasad, kontroli, kodu agenta i oferty oraz nazwy modeli. Program odmawia startu, gdy suma się nie zgadza lub manifest nie jest w commicie. Do repozytorium trafia tylko suma oferty, bez jej treści.

### Success Criteria:

#### Automated Verification:

- Wszystkie testy Pythona i ruff przechodzą
- Kontrola bez modelu przechodzi dla każdej rozmowy
- Test potwierdza, że zmiana rozmowy, zasad lub kodu agenta blokuje start
- Zasady w dokumencie i w kodzie mają te same progi

#### Manual Verification:

- Użytkownik zatwierdza regułę werdyktu i przykładowe rozmowy z każdej grupy
- Użytkownik zgadza się na commit zamrażający zasady przed testem

**Implementation Note**: Nie przechodź do fazy 3 bez commita zamrażającego.

---

## Phase 3: Test rozmów

### Overview

Mała próba sprawdza koszt i działanie nowych modeli, a potem rusza pełny test. Wynik liczy kod według zamrożonej reguły.

### Changes Required:

#### 1. Mała próba kosztu

**File**: `probe/trust/run.py`

**Intent**: Na starych rozmowach sprawdzić działanie narzędzi, czas i prawdziwe zużycie każdego modelu.

**Contract**: Pięć starych rozmów na model, wydatek do 0,50 USD. Program podaje prognozę pełnego testu. Gdy prognoza razem z rezerwą przekracza limit, liczba powtórek spada jednakowo we wszystkich wariantach, a zmiana trafia do zasad i nowego commita przed testem.

#### 2. Sprawdzenie płatności

**File**: brak zmian w kodzie

**Intent**: Upewnić się, że nowe modele też schodzą z kredytu Google.

**Contract**: Odczyt raportu kosztów w konsoli po pojawieniu się wydatków, bez zmian na koncie. Gdy kredyt ich nie pokrywa, pełny test czeka na decyzję użytkownika.

#### 3. Pełny test

**File**: `probe/trust/run.py`

**Intent**: Przeprowadzić około 800 rozmów na przemian w czterech wariantach.

**Contract**: Równoległość dobrana w próbie tak, żeby nie przekraczać limitów usługi. Zapisy jazd i próśb zostają w pamięci. Po zatrzymaniu na limicie raport mówi wprost, że test jest niepełny, i nie wydaje werdyktu.

#### 4. Obliczenie wyników

**File**: `probe/trust/score.py`, `tests/test_trust_score.py`, `docs/raport-zaufanie/results.json`

**Intent**: Wyliczyć porównanie i werdykt z surowych wierszy.

**Contract**: Przedziały 95% z losowania całych rozmów, bo powtórki tej samej rozmowy nie są niezależne. Przy zerze błędów raport podaje też górną granicę ryzyka, a nie „błędy niemożliwe”. Czasy to mediana i 95. percentyl. Koszt miesięczny liczy ceny od stycznia 2027 i rachunek z `probe/summarize.py`. `results.json` nie zawiera pełnych rozmów, kluczy ani identyfikatora projektu.

#### 5. Przegląd w ciemno

**File**: `probe/trust/review.py`

**Intent**: Sprawdzić, czy automatyczna kontrola nie myli się na korzyść lub niekorzyść wariantu.

**Contract**: Przegląd obejmuje wszystkie groźne błędy, po 10 innych niepoprawnych rozmów i po 10 poprawnych z każdego wariantu, w losowej kolejności i bez nazwy wariantu. Agent robi przegląd i opisuje to w raporcie jako ocenę AI, a nie człowieka.

### Success Criteria:

#### Automated Verification:

- Mała próba przechodzi dla trzech modeli i kosztuje najwyżej 0,50 USD
- Wszystkie zaplanowane rozmowy mają wynik, a sumy kontrolne zgadzają się z manifestem
- Łączny koszt z licznika nie przekracza 10 USD
- Testy obliczeń przechodzą na ręcznie policzonych przykładach
- Ponowne obliczenie z tych samych danych daje identyczny `results.json`
- W `results.json` nie ma sekretów, danych projektu ani pełnych rozmów

#### Manual Verification:

- Konsola Google pokazuje, że kredyt pokrywa nowe modele, albo użytkownik zgadza się na płatność
- Użytkownik ogląda wyniki i przykłady groźnych błędów

**Implementation Note**: Wyników nie poprawiaj przez zmianę zasad. Nowa hipoteza oznacza nowy test.

---

## Phase 4: Porównanie głosów

### Overview

Użytkownik porównuje w ciemno obecny głos Google i Eleven v4 Turbo. Program mierzy czas i liczy koszt.

### Changes Required:

#### 1. Dostęp do ElevenLabs

**File**: `.env.example`, `probe/trust/voices.py`

**Intent**: Połączyć test z darmowym kontem użytkownika bez dokładania usługi do aplikacji.

**Contract**: Opcjonalne `ELEVENLABS_API_KEY` w `.env`, przekazane bezpiecznym oknem OpenBot. Program sprawdza pozostały darmowy limit, nie włącza płatności i używa najwyżej 8000 znaków. Klucz nie pojawia się w wynikach ani komunikatach błędów.

#### 2. Wybór głosu i nagrania

**File**: `probe/trust/voices.py`, `probe/trust/voice_sentences.json`

**Intent**: Przygotować uczciwe pary z typowymi zdaniami agenta.

**Contract**: Trzy krótkie próbki głosów dostępnych w darmowym planie, z których użytkownik wybiera jeden. Potem 20 zdań: ceny, numery telefonu, terminy, nazwy aut i zwykłe odpowiedzi. Oba głosy dostają ten sam tekst po przekształceniach z `voice_agent/speech.py`. Dźwięk ma ten sam format i wyrównaną głośność. Zdania wyboru głosu nie powtarzają się w parach.

#### 3. Pomiar czasu

**File**: `probe/trust/voices.py`

**Intent**: Porównać czas do pierwszego dźwięku na tym samym komputerze i łączu.

**Contract**: Trzy pomiary na każde z 20 zdań, na przemian, przez strumień i rozgrzane połączenie. Nagrania do odsłuchu pochodzą z pierwszego pomiaru. Raport zaznacza, że to nie jest czas całej odpowiedzi agenta.

#### 4. Odsłuch w ciemno

**File**: `probe/trust/listen.py`, `tests/test_trust_voices.py`

**Intent**: Dać użytkownikowi prostą stronę z 20 parami A i B.

**Contract**: Lokalna strona z wyborem „A”, „B” lub „bez różnicy” i oznaczeniem błędu wymowy. Kolejność jest losowa, a klucz do niej jest poza kodem strony i nazwami plików. Odpowiedzi zapisują się lokalnie i dają się dokończyć później. Nagrania zostają w `probe-results/trust/`.

### Success Criteria:

#### Automated Verification:

- Wszystkie testy Pythona i ruff przechodzą
- Jest 20 kompletnych par w tym samym formacie i z wyrównaną głośnością
- Strona odsłuchu nie ujawnia dostawcy głosu
- Zużycie ElevenLabs mieści się w 8000 znaków i kosztuje 0 USD
- `results.json` zawiera wynik par, czasy i koszt miesięczny obu głosów

#### Manual Verification:

- Użytkownik zakłada darmowe konto ElevenLabs i podaje klucz w bezpiecznym oknie
- Użytkownik wybiera głos ElevenLabs do porównania
- Użytkownik ocenia 20 par w ciemno

**Implementation Note**: Ocena jednej osoby pokazuje jej preferencję, a nie opinię wszystkich klientów. Napisz to w raporcie.

---

## Phase 5: Raport

### Overview

Ten sam zestaw liczb zasila stronę w stylu aplikacji i plik na GitHubie. Werdykt jest pierwszą rzeczą, którą widać.

### Changes Required:

#### 1. Plik na GitHub i wykresy

**File**: `probe/trust/report.py`, `docs/raport-zaufanie/README.md`, `docs/raport-zaufanie/*.svg`, `tests/test_trust_report.py`

**Intent**: Utworzyć raport z tabelami i wykresami, który czyta się bez uruchamiania projektu.

**Contract**: Kolejność: werdykt, cztery warianty, co zatrzymały zabezpieczenia, modele, głosy, wcześniejszy wynik rozpoznawania mowy, przykłady, metoda i ograniczenia. Liczby pochodzą tylko z `results.json`. Wykresy są czytelne na jasnym i ciemnym tle oraz mają opis tekstowy.

#### 2. Strona raportu

**File**: `web/raport/index.html`, `web/src/report/`, `web/src/styles/report.css`, `web/vite.config.ts`

**Intent**: Pokazać werdykt i porównanie w wyglądzie zatwierdzonym dla aplikacji.

**Contract**: Osobne wejście Vite pod `/raport/`, istniejące kolory i czcionki, wykresy w React i SVG bez nowej biblioteki. Dane są dołączone przy budowaniu z `results.json`. Strona działa bez logowania i nie zawiera danych klientów, kodu rozmowy ani panelu.

#### 3. Testy strony

**File**: `web/src/report/*.test.tsx`, `web/e2e/report.spec.ts`, `tests/test_web_build.py`

**Intent**: Sprawdzić zgodność liczb, wygląd i dostępność.

**Contract**: Telefon 390 px i komputer 1440 px, brak przewijania w bok, kontrola axe, obsługa klawiaturą i tekstowy odpowiednik każdego wykresu. Testy budowania obejmują trzecią stronę.

#### 4. Linki do raportu

**File**: `README.md`

**Intent**: Ułatwić znalezienie raportu i odtworzenie testu.

**Contract**: Krótki werdykt, link do pliku, adres lokalnej strony i polecenie testu z ostrzeżeniem o koszcie.

### Success Criteria:

#### Automated Verification:

- Wszystkie testy Pythona i ruff przechodzą
- `npm run check` przechodzi
- Testy Playwright przechodzą na telefonie i komputerze, bez błędów axe
- Test potwierdza te same liczby w `results.json`, na stronie i w pliku na GitHub
- W publikowanych plikach nie ma sekretów, danych projektu, nagrań ani pełnych rozmów

#### Manual Verification:

- Użytkownik akceptuje wygląd strony na komputerze i w widoku telefonu
- Użytkownik potwierdza, że werdykt i ograniczenia są zrozumiałe
- Po wysłaniu wykresy i tabele wyświetlają się poprawnie na GitHubie

**Implementation Note**: Raport pokazuje także wynik niekorzystny dla obecnego agenta. Wysłanie na GitHub wymaga zgody użytkownika.

---

## Testing Strategy

### Unit Tests:

- Warianty, blokady, cennik z datami, limit i wznowienie.
- Zamrożenie, przedziały, reguła werdyktu i przypadki dokładnie na progu.
- Losowanie par głosów i brak nazwy dostawcy na stronie odsłuchu.

### Integration Tests:

- Rozmowa z podstawionym modelem przechodzi przez agenta, kontrolę, zapis i obliczenie.
- Jeden `results.json` daje zgodne liczby na stronie i w pliku na GitHub.

### Manual Testing Steps:

1. Przeczytaj regułę werdyktu i po jednej rozmowie z każdej grupy.
2. Sprawdź w konsoli Google, z czego schodzi koszt małej próby.
3. Oceń 20 par głosów bez sprawdzania, który jest który.
4. Otwórz raport na komputerze i telefonie, a po wysłaniu także na GitHubie.

## Performance Considerations

Pełny test działa równolegle i zapisuje postęp po każdej rozmowie. Zbyt duża równoległość przekracza limity Google i psuje pomiar czasu, dlatego ustala ją mała próba. Strona raportu nie ładuje biblioteki wykresów.

## Migration Notes

Baza danych się nie zmienia. Test nie zapisuje do tabel jazd, kontaktów ani rozmów.

## References

- Decyzje i słowa użytkownika: `context/changes/agent-comparison-report/change.md`
- Dotychczasowe rozmowy: `probe/check_dialogs.py`
- Koszt i czasy: `probe/summarize.py`, `voice_agent/metrics.py`
- Rozpoznawanie mowy: `context/archive/2026-12-25-polish-voice-check/results.md`
- [Cennik modeli Google](https://cloud.google.com/vertex-ai/generative-ai/pricing)
- [Cennik ElevenLabs](https://elevenlabs.io/pricing/api)

## Progress

> Convention: `- [ ]` pending, `- [x]` done. Append ` — <commit sha>` when a step lands. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: Przygotowanie testu

#### Automated

- [x] 1.1 Wszystkie testy Pythona i ruff przechodzą — 4ad43c2
- [x] 1.2 Test potwierdza, że wariant `obecny` zatrzymuje zmyśloną cenę i termin, a `bez-blokad` je przepuszcza — 4ad43c2
- [x] 1.3 Test potwierdza, że program nie zaczyna rozmowy, która mogłaby przekroczyć 10 USD, także po ponownym uruchomieniu — 4ad43c2
- [x] 1.4 Test potwierdza, że wznowienie nie powtarza zapisanych rozmów — 4ad43c2
- [x] 1.5 Aplikacja uruchamia agenta z obecnym modelem i włączonymi blokadami — 4ad43c2

### Phase 2: Nowe rozmowy i zasady

#### Automated

- [x] 2.1 Wszystkie testy Pythona i ruff przechodzą — f84bc42
- [x] 2.2 Kontrola bez modelu przechodzi dla każdej rozmowy — f84bc42
- [x] 2.3 Test potwierdza, że zmiana rozmowy, zasad lub kodu agenta blokuje start — f84bc42
- [x] 2.4 Zasady w dokumencie i w kodzie mają te same progi — f84bc42

#### Manual

- [x] 2.5 Użytkownik zatwierdza regułę werdyktu i przykładowe rozmowy z każdej grupy — f84bc42
- [x] 2.6 Użytkownik zgadza się na commit zamrażający zasady przed testem — f84bc42

### Phase 3: Test rozmów

#### Automated

- [x] 3.1 Mała próba przechodzi dla trzech modeli i kosztuje najwyżej 0,50 USD — 12de2b4
- [x] 3.2 Wszystkie zaplanowane rozmowy mają wynik, a sumy kontrolne zgadzają się z manifestem — 12de2b4
- [x] 3.3 Łączny koszt z licznika nie przekracza 10 USD — 12de2b4
- [x] 3.4 Testy obliczeń przechodzą na ręcznie policzonych przykładach — 12de2b4
- [x] 3.5 Ponowne obliczenie z tych samych danych daje identyczny `results.json` — 12de2b4
- [x] 3.6 W `results.json` nie ma sekretów, danych projektu ani pełnych rozmów — 12de2b4

#### Manual

- [x] 3.7 Konsola Google pokazuje, że kredyt pokrywa nowe modele, albo użytkownik zgadza się na płatność — 12de2b4
- [x] 3.8 Użytkownik ogląda wyniki i przykłady groźnych błędów — 12de2b4

### Phase 4: Porównanie głosów

#### Automated

- [x] 4.1 Wszystkie testy Pythona i ruff przechodzą — f005fcb
- [ ] 4.2 Jest 20 kompletnych par w tym samym formacie i z wyrównaną głośnością
- [x] 4.3 Strona odsłuchu nie ujawnia dostawcy głosu — f005fcb
- [ ] 4.4 Zużycie ElevenLabs mieści się w 8000 znaków i kosztuje 0 USD
- [ ] 4.5 `results.json` zawiera wynik par, czasy i koszt miesięczny obu głosów

#### Manual

- [ ] 4.6 Użytkownik zakłada darmowe konto ElevenLabs i podaje klucz w bezpiecznym oknie
- [ ] 4.7 Użytkownik wybiera głos ElevenLabs do porównania
- [ ] 4.8 Użytkownik ocenia 20 par w ciemno

### Phase 5: Raport

#### Automated

- [x] 5.1 Wszystkie testy Pythona i ruff przechodzą — f005fcb
- [x] 5.2 `npm run check` przechodzi — f005fcb
- [x] 5.3 Testy Playwright przechodzą na telefonie i komputerze, bez błędów axe — f005fcb
- [x] 5.4 Test potwierdza te same liczby w `results.json`, na stronie i w pliku na GitHub — f005fcb
- [x] 5.5 W publikowanych plikach nie ma sekretów, danych projektu, nagrań ani pełnych rozmów — f005fcb

#### Manual

- [x] 5.6 Użytkownik akceptuje wygląd strony na komputerze i w widoku telefonu — f005fcb
- [ ] 5.7 Użytkownik potwierdza, że werdykt i ograniczenia są zrozumiałe
- [x] 5.8 Po wysłaniu wykresy i tabele wyświetlają się poprawnie na GitHubie — f005fcb
