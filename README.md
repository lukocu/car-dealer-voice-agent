# Car Dealer Voice Agent

Głosowy agent AI dla salonu samochodowego: po polsku podaje auta z oferty i umawia jazdy próbne.

**Stan:** w terminalu działa rozmowa po polsku o autach z oferty. Strony i rezerwacji jazd jeszcze nie ma.

Wymagania i zakres: [context/foundation/prd.md](context/foundation/prd.md)

## Uruchomienie

Potrzebny jest [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run uvicorn app.main:app --reload
```

Sprawdzenie: http://127.0.0.1:8000/health

## Baza aut

Potrzebny jest działający [Docker](https://docs.docker.com/get-started/get-docker/).

1. Skopiuj `.env.example` do `.env`, jeśli jeszcze go nie masz, i wpisz własne hasło w `POSTGRES_PASSWORD`. Użyj tylko liter i cyfr.
2. Uruchom bazę i utwórz tabele:

```
docker compose up -d --wait
uv run python -m app.db migrate
```

3. Wczytaj ofertę. Polecenie zastępuje wszystkie auta w bazie:

```
uv run python -m app.db seed db/local/cars_50.csv --expect 50
```

4. Zobacz, jakie auta program wybiera dla przykładowych próśb:

```
uv run python -m app.cars
```

Pliku z ofertą nie ma w repozytorium, bo licencja danych nie jest potwierdzona. Możesz użyć własnego pliku CSV z kolumnami: `id`, `source_index`, `brand`, `model`, `version`, `year`, `price_pln`, `mileage_km`, `power_hp`, `engine_cm3`, `fuel`, `transmission`, `drive`, `body_type`, `doors`, `colour`, `features` (wyposażenie rozdzielone średnikami).

## Usługi głosu

1. Skopiuj `.env.example` do `.env`, jeśli jeszcze go nie masz.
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

Potrzebna jest działająca baza z ofertą i usługi głosu. Najlepiej w słuchawkach, żeby mikrofon nie słyszał agenta.

```
uv run python -m voice_agent.main console --log-level warn
```

- Ctrl+C kończy rozmowę. Dźwięk nie jest nagrywany, więc nie dodawaj opcji `--record`.
- Wiersz `KARTY` pokazuje auta, które klient zobaczy później na stronie.
- Agent podaje tylko ceny z oferty. Program zatrzymuje inną kwotę, zanim klient ją usłyszy.
- Tekst rozmowy, czasy odpowiedzi i zużycie usług trafiają do `probe-results/sessions/`, tylko na tym komputerze. Podawaj wymyślone dane.
- Tekst starszy niż 7 dni znika przy następnej rozmowie. `PROBE_SAVE_TRANSCRIPT=0` wyłącza jego zapis.
- Listę mikrofonów i głośników pokazuje `--list-devices`. Wybór: `--input-device` i `--output-device` z nazwą.

Scenariusz rozmów do pomiaru jest w `probe/conversation-script.md`. Szybkość i koszt podsumowuje:

```
uv run python -m probe.summarize
```

Rozmowy tekstowe z prawdziwym modelem AI, bez głosu. Sprawdzają szukanie, karty i ceny:

```
uv run python -m probe.check_dialogs
```

## Testy

Testy nie potrzebują kluczy i nie łączą się z internetem. Testy bazy tworzą osobną bazę `car_dealer_test`, więc nie ruszają oferty. Bez `DATABASE_URL` są pomijane.

```
uv run pytest
uv run ruff check .
uv run ruff format --check .
```
