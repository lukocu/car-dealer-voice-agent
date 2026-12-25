# Próba rozmowy po polsku Implementation Plan

## Overview

Budujemy małego agenta głosowego, z którym da się porozmawiać po polsku w terminalu, oraz test rozpoznawania numerów telefonu, dat i marek aut. Wynikiem jest zmierzona decyzja, których usług mowy i modelu AI użyć w S-01.

## Current State Analysis

- Backend to jedna trasa `GET /health` (`app/main.py`) i jeden test (`tests/test_health.py`). Agenta głosowego nie ma.
- `.env.example` ma pola dla LiveKit, Deepgram i Google, ale kod ich jeszcze nie czyta.
- Użytkownik ma Google Cloud z płatnościami i Google AI Studio. Nie ma konta Deepgram.
- Projekt nie jest repozytorium git.
- Fakty o usługach pochodzą z dokumentacji i kodu wtyczek 1.9.7 (stan na 2026-12-25). Niczego jeszcze nie zmierzono.

## Desired End State

Użytkownik uruchamia agenta w terminalu, rozmawia z nim po polsku, a agent powtarza numer telefonu i termin do potwierdzenia. Raport `context/changes/polish-voice-check/results.md` podaje wyniki i jednoznaczną decyzję „bierzemy” albo „nie bierzemy”.

Progi decyzji:

| Co mierzymy | Próg |
| --- | --- |
| Numery telefonu bez błędu | co najmniej 90% |
| Daty i godziny bez błędu | co najmniej 90% |
| Marki i modele bez błędu | co najmniej 90% |
| Typowy czas odpowiedzi (mediana) | do 1,5 s |
| 95% odpowiedzi | do 2,5 s |
| Koszt miesięczny w scenariuszu z fazy 4 | do 10 USD |

### Key Discoveries:

- Domyślny wykrywacz końca wypowiedzi LiveKit obsługuje 14 języków, bez polskiego. Potrzebny jest tryb `vad` (cisza) albo `stt` (decyduje model Flux).
- Nazwa `flux-general-multi` prowadzi do wersji 1.0 bez polskiego. Polski jest w `flux-general-multi-v1.5`.
- Wtyczka Deepgram wysyła `language_hint` tylko dla dokładnej nazwy `flux-general-multi`. Przy v1.5 pomija podpowiedź i zapisuje ostrzeżenie, więc Flux sam rozpoznaje język.
- `google.LLM(vertexai=True)` korzysta z konta usługi Google Cloud, tego samego co głos. Darmowy klucz AI Studio pozwala Google używać treści do ulepszania produktów, dlatego go nie używamy.
- Czas odpowiedzi podaje `ChatMessage.metrics["e2e_latency"]` w zdarzeniu `conversation_item_added`. Zużycie podaje `session.usage`.
- Oferta testowa: `D:\Repos\car-sale-ads\salon\cars_50.csv` (50 aut, 20 marek).

## What We're NOT Doing

- Wyszukiwanie aut, baza danych, kalendarz, zapis jazd i ocena rozmowy.
- Strona w przeglądarce i wygląd aplikacji (F-02 i S-01).
- Wdrożenie do Google Cloud i praca przez LiveKit Cloud. Klucze LiveKit nie są tu potrzebne.
- Nagrywanie rozmów. Opcji `--record` nie używamy.
- Test trzeciego dostawcy mowy. Jeśli oba modele Deepgram nie przejdą, będzie to osobna decyzja.
- Strojenie głosu i charakteru agenta ponad to, czego wymaga krótka rozmowa.

## Implementation Approach

Agent mieszka w nowym pakiecie `voice_agent/` i zostaje w projekcie jako zalążek S-01. Narzędzia pomiarowe leżą osobno w `probe/`, więc można je później usunąć bez ruszania agenta. Oba korzystają z tej samej konfiguracji usług, dzięki czemu test sprawdza dokładnie to, czego użyje agent.

Mowę testową tworzy syntezator Google w kilku głosach. Taki dźwięk jest czystszy niż prawdziwa rozmowa, dlatego każde zdanie ma też wersję z szumem i pasmem telefonicznym. Wynik syntezatora jest wstępny, a potwierdza go rozmowa na żywo własnym głosem użytkownika.

## Critical Implementation Details

- **Numery w testach:** wszystkie numery telefonu są zmyślone. W rozmowie na żywo użytkownik też podaje zmyślone numery, bo ich zapis tekstowy trafia do lokalnych wyników.
- **Kolejność:** klient usługi nie może powstać przy imporcie modułu. Inaczej testy bez kluczy przestaną działać.
- **Pomiar czasu:** rozmowa w terminalu nie obejmuje przeglądarki i sieci LiveKit. S-01 musi powtórzyć pomiar.

## Phase 1: Konta i połączenia

### Overview

Wszystkie trzy usługi odpowiadają po polsku z komputera użytkownika.

### Changes Required:

#### 1. Zależności

**File**: `pyproject.toml`, `uv.lock`

**Intent**: Dodać LiveKit Agents z wtyczkami Deepgram i Google oraz odczyt pliku `.env`.

**Contract**: `livekit-agents[deepgram,google]~=1.9`, `python-dotenv`. Python pozostaje 3.12 z `.python-version`.

#### 2. Konfiguracja usług

**File**: `voice_agent/__init__.py`, `voice_agent/config.py`, `voice_agent/services.py`

**Intent**: Jedno miejsce, które czyta ustawienia i tworzy usługi mowy, modelu i głosu. Brak klucza daje zrozumiały komunikat z nazwą brakującego pola.

**Contract**: `load_settings() -> Settings`; `build_stt(settings, variant)`, `build_llm(settings)`, `build_tts(settings)`; `variant` to `"nova"` albo `"flux"`.

- `nova`: `deepgram.STT(model="nova-3", language="pl", numerals=True, smart_format=True, keyterm=..., mip_opt_out=True)`
- `flux`: `deepgram.STTv2(model="flux-general-multi-v1.5", numerals=True, keyterm=..., mip_opt_out=True)`
- model: `google.LLM(model="gemini-3.5-flash-lite", vertexai=True, project=..., location=...)`
- głos: `google.TTS(language="pl-PL", voice_name=<głos Chirp 3 HD>)`, strumieniowanie włączone

`keyterm` zawiera marki i modele z oferty, do 100 haseł. Komunikaty błędów nigdy nie zawierają wartości kluczy.

#### 3. Opis ustawień

**File**: `.env.example`, `.gitignore`, `README.md`

**Intent**: Opisać, skąd wziąć klucze, i nie dopuścić plików pomiarowych do publicznego repozytorium.

**Contract**: Nowe pola `GOOGLE_CLOUD_PROJECT` i `GOOGLE_CLOUD_LOCATION`. `GOOGLE_API_KEY` i pola LiveKit opisane jako niepotrzebne w tej próbie. `.gitignore` dostaje `/probe-results/` i `/console-recordings/`. README dostaje kroki: konto Deepgram, włączenie Vertex AI i Text-to-Speech, konto usługi z najmniejszymi potrzebnymi uprawnieniami, plik w `secrets/`.

#### 4. Sprawdzenie połączeń

**File**: `probe/__init__.py`, `probe/check_services.py`

**Intent**: Jednym poleceniem sprawdzić głos, oba modele rozpoznawania i model AI.

**Contract**: `uv run python -m probe.check_services`. Głos czyta krótkie polskie zdanie, oba modele je zapisują, a Gemini odpowiada jednym zdaniem. Wypisuje OK albo BŁĄD dla każdej usługi i kończy się kodem różnym od zera, gdy któraś zawiedzie. Potwierdza też dostępność modelu Gemini w wybranym regionie Vertex AI i cenę z cennika Google Cloud.

### Success Criteria:

#### Automated Verification:

- Zależności instalują się: `uv sync`
- Testy konfiguracji przechodzą bez kluczy: `uv run pytest`
- Kod przechodzi kontrolę stylu: `uv run ruff check .`
- Wszystkie usługi odpowiadają: `uv run python -m probe.check_services`

#### Manual Verification:

- Konto Deepgram działa, a klucze są tylko w `.env` i `secrets/`
- Użytkownik wybrał polski głos agenta z odsłuchanych próbek

**Implementation Note**: Po fazie i zielonych sprawdzeniach automatycznych zatrzymaj się i poczekaj na ręczne potwierdzenie użytkownika.

---

## Phase 2: Test rozpoznawania

### Overview

Porównanie Nova-3 i Flux na identycznych polskich zdaniach.

### Changes Required:

#### 1. Zdania testowe

**File**: `probe/sentences.json`

**Intent**: 40 naturalnych zdań klienta: 15 z numerem telefonu, 10 z datą i godziną, 15 z marką i modelem z oferty.

**Contract**: Pola `id`, `category` (`phone`, `date`, `car`), `spoken`, `expected`. `spoken` zapisuje liczby słowami. Numery mają różne grupowanie cyfr. Daty obejmują formy typu „w przyszły wtorek” i „wpół do trzeciej”. Marki obejmują trudne nazwy, np. Škoda, Citroën, Hyundai, Qashqai.

#### 2. Dźwięk testowy

**File**: `probe/make_audio.py`

**Intent**: Wygenerować każde zdanie w dwóch polskich głosach innych niż głos agenta, w wersji czystej i pogorszonej.

**Contract**: 160 plików WAV w `probe-results/audio/`. Wersja pogorszona powstaje przez `ffmpeg`: pasmo 300-3400 Hz i stały szum o zapisanym poziomie. Ponowne uruchomienie nie generuje istniejących plików.

#### 3. Ocena

**File**: `probe/scoring.py`, `tests/test_scoring.py`

**Intent**: Porównać zapis z oczekiwaną wartością niezależnie od sposobu zapisu.

**Contract**: `score(category, transcript, expected) -> bool`. Numer: identyczne 9 cyfr. Data: ten sam dzień i godzina wypowiedziane przez klienta. Auto: ta sama marka i model, bez znaczenia wielkości liter i znaków diakrytycznych. „pięćset” i „500” są równe. Testy obejmują też błędne zapisy, które muszą nie przejść.

#### 4. Uruchomienie porównania

**File**: `probe/run_stt.py`

**Intent**: Przepuścić pliki przez oba modele strumieniowo, w tempie rozmowy, i podać wyniki.

**Contract**: `uv run python -m probe.run_stt --variant nova|flux|both`. Zapisuje `probe-results/stt-<variant>.json` i tabelę: model, kategoria, wersja dźwięku, liczba prób, procent bez błędu. Błąd połączenia to osobna pozycja, a nie błąd rozpoznania.

Wygrywa model, który osiąga co najmniej 90% w każdej kategorii, licząc obie wersje dźwięku razem. Gdy przejdą oba, do fazy 3 wchodzą oba, a wybór rozstrzyga szybkość i płynność rozmowy.

### Success Criteria:

#### Automated Verification:

- Testy oceny przechodzą: `uv run pytest tests/test_scoring.py`
- Kod przechodzi kontrolę stylu: `uv run ruff check .`
- Powstaje komplet 160 plików: `uv run python -m probe.make_audio`
- Oba modele mają wynik dla każdego pliku: `uv run python -m probe.run_stt --variant both`

#### Manual Verification:

- Użytkownik odsłuchał kilka plików i brzmią jak zrozumiała polska mowa
- Użytkownik przejrzał listę błędów i zgadza się z oceną

**Implementation Note**: Po fazie zatrzymaj się na ręczne potwierdzenie. Jeśli żaden model nie osiąga progu, pokaż, które kategorie zawodzą, i zapytaj użytkownika o dalszy krok, zanim zaczniesz fazę 3.

---

## Phase 3: Próbna rozmowa

### Overview

Agent rozmawia po polsku w terminalu i zapisuje czasy odpowiedzi.

### Changes Required:

#### 1. Zachowanie agenta

**File**: `voice_agent/prompt.py`, `voice_agent/agent.py`

**Intent**: Krótka rozmowa: agent przedstawia się jako asystent AI, pyta o szukane auto, imię, telefon i termin, a potem powtarza dane do potwierdzenia.

**Contract**: `DealerAgent(Agent)`. Odpowiedzi mają jedno lub dwa zdania. Agent powtarza numer cyfra po cyfrze i czeka na potwierdzenie. Nie wymyśla aut, cen ani wolnych terminów i mówi, że to próba bez dostępu do oferty.

#### 2. Uruchamianie rozmowy

**File**: `voice_agent/main.py`

**Intent**: Połączyć usługi w sesję i pozwolić wybrać wariant rozpoznawania mowy.

**Contract**: `AgentServer` z jedną funkcją `rtc_session`. Zmienna `STT_VARIANT` wybiera `nova` albo `flux`. Wariant `flux` ustawia `turn_handling={"turn_detection": "stt"}`, a `nova` ustawia `"vad"`. Rozmowę uruchamia `lk agent console` (instalacja: `winget install LiveKit.LiveKitCLI`). Zapas to przestarzałe, ale wciąż dostępne `uv run python -m voice_agent.main console`.

#### 3. Zapis czasów i zużycia

**File**: `voice_agent/metrics.py`, `tests/test_metrics.py`

**Intent**: Zapisywać pomiary każdej odpowiedzi w sposób, który przyda się także w S-01.

**Contract**: Nasłuch `conversation_item_added` zapisuje `e2e_latency`, `llm_node_ttft`, `tts_node_ttfb`, `transcription_delay` i `end_of_turn_delay`. Na końcu sesji dopisuje `session.usage`. Plik: `probe-results/sessions/<czas>-<variant>.jsonl`. `summarize(values)` zwraca liczbę prób, medianę i 95. percentyl. Dźwięk nie jest zapisywany. Zapis tekstowy rozmowy powstaje tylko przy `PROBE_SAVE_TRANSCRIPT=1`.

### Success Criteria:

#### Automated Verification:

- Testy pomiarów i zachowania agenta przechodzą bez kluczy: `uv run pytest`
- Kod przechodzi kontrolę stylu: `uv run ruff check .`

#### Manual Verification:

- Agent przedstawia się jako AI i prowadzi rozmowę po polsku
- Agent powtarza numer i termin, a po poprawce użytkownika powtarza poprawione dane
- Agent milknie, gdy użytkownik wejdzie mu w słowo
- Po rozmowie powstaje plik z czasami, a na dysku nie ma żadnego nagrania

**Implementation Note**: Po fazie zatrzymaj się na ręczne potwierdzenie użytkownika.

---

## Phase 4: Pomiar i decyzja

### Overview

Rozmowy próbne dają liczby, a raport zamyka wybór usług.

### Changes Required:

#### 1. Podsumowanie pomiarów

**File**: `probe/summarize.py`, `tests/test_summarize.py`

**Intent**: Policzyć szybkość i koszt z zapisanych sesji.

**Contract**: `uv run python -m probe.summarize`. Podaje medianę i 95. percentyl czasu odpowiedzi, koszt minuty rozmowy i koszt miesiąca. Ceny są w jednym miejscu z datą i adresem źródła. Scenariusz miesięczny to założenie planu: 100 rozmów po 5 minut. Raport pokazuje koszt według cennika i osobno koszt po darmowych limitach.

#### 2. Rozmowy próbne

**File**: `probe/conversation-script.md`

**Intent**: Powtarzalny scenariusz, w którym użytkownik sprawdza własnym głosem to, co wcześniej mówił syntezator.

**Contract**: 4 rozmowy po około 10 wypowiedzi na wariant, który przeszedł fazę 2. Każdy wariant daje co najmniej 40 zmierzonych odpowiedzi. Scenariusz obejmuje 10 zmyślonych numerów, 10 dat i 10 aut oraz pauzę w środku numeru. Użytkownik zaznacza błędy i przypadki, gdy agent przerwał mu za wcześnie.

#### 3. Raport i decyzja

**File**: `context/changes/polish-voice-check/results.md`, `context/foundation/tech-stack.md`

**Intent**: Zapisać wyniki, decyzję i jej ograniczenia, a wybrane usługi dopisać do opisu technologii.

**Contract**: Raport zawiera tabelę progów z wynikami, liczbę prób, wybrany wariant, ustawienia, ograniczenia pomiaru i listę rzeczy do powtórzenia w S-01. Nie zawiera numerów telefonu ani zapisów rozmów. `tech-stack.md` zmienia się dopiero po akceptacji użytkownika.

Zasady decyzji:

- Oba warianty spełniają progi: wybieramy ten z mniejszą liczbą przedwczesnych przerwań, a przy remisie tańszy.
- Mowa na żywo wypada poniżej 90%, choć syntezator przeszedł: ważniejszy jest wynik na żywo.
- Zawodzi szybkość: raport wskazuje najwolniejszy etap i jedną proponowaną zmianę.
- Zawodzi rozpoznawanie w obu wariantach: decyzja brzmi „nie bierzemy”, a kolejnym krokiem jest osobna próba innego dostawcy, np. Soniox.

### Success Criteria:

#### Automated Verification:

- Wszystkie testy przechodzą: `uv run pytest`
- Kod przechodzi kontrolę stylu: `uv run ruff check .`
- Podsumowanie liczy się z co najmniej 40 odpowiedzi na wariant: `uv run python -m probe.summarize`

#### Manual Verification:

- Użytkownik przeprowadził rozmowy według scenariusza i ocenił błędy
- Użytkownik zaakceptował decyzję w raporcie
- Raport nie zawiera kluczy, numerów telefonu ani zapisów rozmów

**Implementation Note**: Po akceptacji raportu F-01 jest gotowe do przeglądu, a S-01 czeka jeszcze na F-02.

---

## Testing Strategy

### Unit Tests:

- Konfiguracja: brakujący klucz daje nazwę pola, a nie jego wartość.
- Ocena: różne zapisy tego samego numeru, daty i auta oraz przypadki błędne.
- Pomiary: mediana, 95. percentyl, brak danych, brak pola `e2e_latency`.
- Koszt: ręcznie policzony przykład dla znanych cen.

### Integration Tests:

- `probe.check_services` i `probe.run_stt` używają prawdziwych usług i uruchamia się je świadomie. `uv run pytest` nigdy nie łączy się z siecią.

### Manual Testing Steps:

1. Uruchom agenta i przywitaj się.
2. Podaj zmyślony numer z pauzą w połowie i sprawdź, czy agent poczekał.
3. Popraw jedną cyfrę i sprawdź, czy agent powtórzył cały poprawiony numer.
4. Wejdź agentowi w słowo.
5. Zapytaj o cenę konkretnego auta i sprawdź, czy agent niczego nie zmyśla.

## Performance Considerations

Cel to mediana do 1,5 s i 95% odpowiedzi do 2,5 s. Zapis poszczególnych etapów pokazuje, czy opóźnia rozpoznawanie, wykrycie końca wypowiedzi, model czy głos. Usługi w odległym regionie wydłużają odpowiedź, więc raport podaje użyty region.

## Migration Notes

Nie ma danych do przeniesienia. Po S-01 folder `probe/` można usunąć, a `voice_agent/` zostaje.

## References

- Wymagania: `context/foundation/prd.md`
- Roadmapa: `context/foundation/roadmap.md`, element F-01
- Technologia: `context/foundation/tech-stack.md`
- Koniec wypowiedzi: https://docs.livekit.io/agents/logic/turns/turn-detector.md
- Deepgram w LiveKit: https://docs.livekit.io/agents/models/stt/deepgram.md
- Wersje i języki Deepgram: https://developers.deepgram.com/docs/models-languages-overview
- Ceny Deepgram: https://deepgram.com/pricing
- Ceny Gemini: https://ai.google.dev/gemini-api/docs/pricing
- Ceny głosów Google: https://cloud.google.com/text-to-speech/pricing
- Pomiary LiveKit: https://docs.livekit.io/testing/observability/data.md

## Progress

> Convention: `- [ ]` pending, `- [x]` done. Append ` — <commit sha>` when a step lands. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: Konta i połączenia

#### Automated

- [x] 1.1 Zależności instalują się: `uv sync`
- [x] 1.2 Testy konfiguracji przechodzą bez kluczy: `uv run pytest`
- [x] 1.3 Kod przechodzi kontrolę stylu: `uv run ruff check .`
- [x] 1.4 Wszystkie usługi odpowiadają: `uv run python -m probe.check_services`

#### Manual

- [x] 1.5 Konto Deepgram działa, a klucze są tylko w `.env` i `secrets/`
- [x] 1.6 Użytkownik wybrał polski głos agenta z odsłuchanych próbek

### Phase 2: Test rozpoznawania

#### Automated

- [x] 2.1 Testy oceny przechodzą: `uv run pytest tests/test_scoring.py`
- [x] 2.2 Kod przechodzi kontrolę stylu: `uv run ruff check .`
- [x] 2.3 Powstaje komplet 160 plików: `uv run python -m probe.make_audio`
- [x] 2.4 Oba modele mają wynik dla każdego pliku: `uv run python -m probe.run_stt --variant both`

#### Manual

- [x] 2.5 Użytkownik odsłuchał kilka plików i brzmią jak zrozumiała polska mowa
- [x] 2.6 Użytkownik przejrzał listę błędów i zgadza się z oceną

### Phase 3: Próbna rozmowa

#### Automated

- [x] 3.1 Testy pomiarów i zachowania agenta przechodzą bez kluczy: `uv run pytest`
- [x] 3.2 Kod przechodzi kontrolę stylu: `uv run ruff check .`

#### Manual

- [x] 3.3 Agent przedstawia się jako AI i prowadzi rozmowę po polsku
- [x] 3.4 Agent powtarza numer i termin, a po poprawce użytkownika powtarza poprawione dane
- [x] 3.5 Agent milknie, gdy użytkownik wejdzie mu w słowo
- [x] 3.6 Po rozmowie powstaje plik z czasami, a na dysku nie ma żadnego nagrania

### Phase 4: Pomiar i decyzja

#### Automated

- [x] 4.1 Wszystkie testy przechodzą: `uv run pytest`
- [x] 4.2 Kod przechodzi kontrolę stylu: `uv run ruff check .`
- [x] 4.3 Podsumowanie liczy się z co najmniej 40 odpowiedzi na wariant: `uv run python -m probe.summarize`

#### Manual

- [x] 4.4 Użytkownik przeprowadził rozmowy według scenariusza i ocenił błędy
- [x] 4.5 Użytkownik zaakceptował decyzję w raporcie
- [x] 4.6 Raport nie zawiera kluczy, numerów telefonu ani zapisów rozmów
