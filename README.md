# Car Dealer Voice Agent

Głosowy agent AI dla salonu samochodowego: po polsku podaje auta z oferty i umawia jazdy próbne.

**Stan:** działa próbna rozmowa po polsku w terminalu. Strony, bazy aut i prawdziwych rezerwacji jeszcze nie ma.

Wymagania i zakres: [context/foundation/prd.md](context/foundation/prd.md)

## Uruchomienie

Potrzebny jest [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run uvicorn app.main:app --reload
```

Sprawdzenie: http://127.0.0.1:8000/health

## Usługi głosu

1. Skopiuj `.env.example` do `.env`.
2. Załóż konto [Deepgram](https://console.deepgram.com), utwórz klucz i wpisz go w `DEEPGRAM_API_KEY`.
3. W projekcie [Google Cloud](https://console.cloud.google.com) z włączonymi płatnościami włącz Vertex AI API i Cloud Text-to-Speech API. Identyfikator projektu wpisz w `GOOGLE_CLOUD_PROJECT`.
4. Utwórz konto usługi tylko z rolą Vertex AI User (`roles/aiplatform.user`). Głos nie wymaga osobnej roli.
5. Pobierz klucz JSON tego konta do `secrets/voice-agent.json`.

Pliki `.env` i `secrets/` są pomijane przez git. Nie wysyłaj ich nikomu.

Sprawdzenie prawdziwych usług (zużywa ułamek centa):

```
uv run python -m probe.check_services
```

## Rozmowa próbna w terminalu

Najlepiej w słuchawkach, żeby mikrofon nie słyszał agenta.

```
uv run python -m voice_agent.main console --log-level warn
```

- Ctrl+C kończy rozmowę. Dźwięk nie jest nagrywany, więc nie dodawaj opcji `--record`.
- Po potwierdzeniu danych w terminalu pojawia się wiersz `DANE` w formacie JSON. Nie trafia on na dysk.
- Czasy odpowiedzi i zużycie usług trafiają do `probe-results/sessions/`.
- Listę mikrofonów i głośników pokazuje `--list-devices`. Wybór: `--input-device` i `--output-device` z nazwą.
- `STT_VARIANT=flux` włącza drugi model rozpoznawania mowy (domyślnie `nova`).
- `PROBE_SAVE_TRANSCRIPT=1` zapisuje też tekst rozmowy. Używaj tylko z wymyślonymi danymi.

Scenariusz rozmów do pomiaru jest w `probe/conversation-script.md`. Szybkość i koszt podsumowuje:

```
uv run python -m probe.summarize
```

## Testy

Testy nie potrzebują kluczy i nie łączą się z siecią.

```
uv run pytest
uv run ruff check .
```
