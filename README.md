# Car Dealer Voice Agent

Głosowy agent AI dla salonu samochodowego: po polsku podaje auta z oferty i umawia jazdy próbne.

**Stan:** działa rozmowa po polsku o autach z oferty, w przeglądarce i w terminalu. Strona pokazuje pasujące auta na kartach, a pod nimi listę „Posiadamy również:”. Klient może o nie zapytać głosem albo przyciskiem, a agent umawia jazdy próbne i zapisuje je w bazie.

**Czy tej rozmowie można zaufać?** Tak, według zasad piątego testu: w 275 rozmowach próbnych najnowszej wersji nie było groźnych błędów, poprawnych było 95,6%, a w samych terminach 95%. Próg to 90%. Zobacz [raport](docs/raport-zaufanie/README.md). Gdy działa strona, ten sam raport jest też pod adresem http://127.0.0.1:8000/raport/.

Wymagania i zakres: [context/foundation/prd.md](context/foundation/prd.md)

## Uruchomienie

Potrzebne są [uv](https://docs.astral.sh/uv/) i [Node.js](https://nodejs.org) 24.

```
uv sync
cd web
npm ci
npm run build
```

Potem przygotuj [bazę aut](#baza-aut), [usługi głosu](#usługi-głosu) i [rozmowę w przeglądarce](#rozmowa-w-przeglądarce).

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

## Jazdy próbne

Klient prosi o jazdę głosem albo wybiera „Umów jazdę” na karcie auta. Agent pyta o dzień, godzinę, imię i numer telefonu, czyta podsumowanie i zapisuje jazdę dopiero po wyraźnej zgodzie.

- **Kiedy:** od jutra do 14 dni naprzód. Od poniedziałku do piątku od 9 do 17, w soboty od 9 do 13. W niedziele i święta salon jest zamknięty.
- **Jak długo:** godzinę, więc ostatnia jazda zaczyna się godzinę przed zamknięciem.
- **Ile naraz:** najwyżej dwie jazdy o tej samej godzinie, każda innym autem.
- **Na jeden numer telefonu:** najwyżej dwie nadchodzące jazdy, o różnych godzinach.
- **Zmiana lub odwołanie:** agent tego nie robi, ale może przekazać pracownikowi prośbę o kontakt.
- **Dane klienta:** imię i numer są w bazie na tym komputerze. Znikają, gdy od dnia jazdy minie ponad 7 dni: przy starcie strony, potem raz na dobę i na początku każdej rozmowy.

## Prośby o kontakt

Gdy klient prosi o człowieka albo o coś, czego agent nie załatwi (np. rabat, kredyt, auto w rozliczeniu), agent proponuje kontakt. Pyta o imię i numer, czyta podsumowanie i zapisuje prośbę dopiero po wyraźnej zgodzie. Nie obiecuje, kiedy ktoś się odezwie.

- **Gdzie:** na górze panelu pracownika. „Załatwione” zdejmuje prośbę z listy.
- **Dane klienta:** imię, numer i sprawa są w bazie na tym komputerze. Znikają po 7 dniach.

## Zapis rozmów

Rozmowa z przeglądarki trafia po zakończeniu do bazy na tym komputerze: wypowiedzi z godzinami oraz umówione jazdy z imieniem i numerem. Zapisuje się tylko wtedy, gdy klient coś powiedział. Dźwięk nie jest nagrywany.

- **Usuwanie:** rozmowa znika, gdy od jej końca minie ponad 7 dni, razem z danymi klienta.
- **Wyłączenie:** zmienna środowiskowa `PROBE_SAVE_TRANSCRIPT=0`, ustawiona przed uruchomieniem agenta, wyłącza zapis treści do bazy i do plików.

Po aktualizacji ze starszej wersji uruchom `uv run python -m app.db migrate`, a potem ponownie stronę i agenta. Ponowne wczytanie oferty nie usuwa jazd ani rozmów.

## Ocena rozmów

Serwer strony sam ocenia zakończone rozmowy: szansę na sprzedaż (gorący, ciepły, zimny albo za mało danych) i powód, dla którego klient nie umówił jazdy. Umówiona jazda zawsze oznacza „gorący” i nie wymaga AI. Ocenę widać w panelu na liście, a jej wyjaśnienie po otwarciu rozmowy.

- **Dokąd trafia tekst:** do tej samej usługi Google, z której korzysta agent podczas rozmowy. Numery telefonów zapisane cyframi są wcześniej ukrywane, a pola z imieniem i telefonem nie są wysyłane. Imię wypowiedziane w rozmowie może zostać w tekście.
- **Usuwanie:** ocena znika razem z rozmową, po 7 dniach.
- **Awaria:** serwer próbuje ponownie, razem najwyżej 5 razy.
- **Koszt:** około 0,06 USD za 100 krótkich rozmów.
- **Wyłączenie:** `RATE_CONVERSATIONS=0` w pliku `.env`, a potem ponowne uruchomienie strony.

Pomiar trafności na zmyślonych rozmowach, kosztuje kilka centów:

```
uv run python -m probe.check_ratings
```

## Panel pracownika

### PIN do panelu pracownika

Rozmowy może czytać tylko osoba, która zna PIN. Ustaw go w PowerShell na tym komputerze:

```
uv run python -m app.staff set-pin
```

- PIN ma 4 cyfry. Nie widać go podczas wpisywania i nie zapisuje się w żadnym pliku, a w bazie jest tylko jego skrót.
- To samo polecenie zmienia PIN i wylogowuje wszystkich.
- Panel jest pod adresem `http://127.0.0.1:8000/panel/`, gdy działa strona z części „Rozmowa w przeglądarce”. Na telefonie dopisz `/panel/` do adresu strony.
- Po zalogowaniu dostęp trwa 12 godzin. Po 5 błędnych próbach z jednego urządzenia trzeba odczekać 15 minut.
- Krótki PIN wystarcza do pokazu na własnym komputerze i w prywatnej sieci. Przed publikacją w internecie potrzebne jest długie hasło.

### Linki dla klientów

Po zalogowaniu wybierz „Linki”, wpisz podpis, na przykład imię klienta, i utwórz link.

- Jeden link wystarcza na 5 rozmów i działa 14 dni od utworzenia.
- Skopiuj link od razu. W bazie jest tylko jego skrót, więc później nie da się go pokazać. Zgubiony link wyłącz i utwórz nowy.
- Wyłączonego linku nie można włączyć ponownie.
- Link i podpis znikają 7 dni po wygaśnięciu lub wyłączeniu.
- Link ma adres, pod którym otwarto panel. Utworzony pod `127.0.0.1` lub `localhost` działa tylko na tym komputerze.
- Rozmowa liczy się dopiero wtedy, gdy asystent do niej dołączy. Bez ważnego linku rozmowa się nie zaczyna.
- „Rozmowa próbna” na liście rozmów nie zużywa linków. Wymaga zalogowania i trafia do panelu jak każda inna.

### Przykładowe rozmowy

```
uv run python -m app.examples
```

Polecenie dodaje cztery zmyślone rozmowy z gotowymi ocenami i jedną prośbę o kontakt, wszystkie z podpisem „Przykład”. Uruchom je ponownie przed pokazem, żeby odświeżyć daty: wymienia tylko przykłady, a prawdziwych rozmów i kalendarza jazd nie dotyka. Przykłady nie znikają po 7 dniach.

Próba całego panelu krok po kroku jest w `probe/conversation-script.md`.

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

### ElevenLabs zamiast Deepgram i głosu Google

Słuchanie i głos można przełączyć na [ElevenLabs](https://elevenlabs.io). Odpowiedzi nadal układa Gemini, a karty, terminy i zapisy działają tak samo.

1. Utwórz klucz ElevenLabs z dostępem Speech to Text i Text to Speech. Wpisz go w `.env` w `ELEVENLABS_API_KEY`.
2. Ustaw `SPEECH_PROVIDER=elevenlabs` i uruchom agenta ponownie.

Agent mówi wtedy polskim głosem Julia. Powrót: `SPEECH_PROVIDER=google` i ponowne uruchomienie. Klucze Deepgram i Google zostają w `.env`, bo agent sprawdza je przy starcie.

Do ElevenLabs trafia wtedy głos klienta i tekst odpowiedzi, także imię i numer telefonu. Firma może je przechowywać, a tryb bez przechowywania daje tylko w planie Enterprise. Gdy ElevenLabs zawiedzie, np. po wyczerpaniu środków, rozmowę przejmują Deepgram i głos Google. Polecenie `probe.check_services` sprawdza wtedy oba zestawy.

## Test zaufania

Polecenie prowadzi 800 rozmów próbnych i **kosztuje około 4 USD**. Rusza tylko, gdy [zasady](docs/raport-zaufanie/zasady.md) są zamrożone, a wydatki wszystkich prób nie przekraczają 10 USD.

```
uv run python -m probe.trust.run test
```

Drugi test ma 225 rozmów, osobne [zasady](docs/raport-zaufanie/runda-2/zasady.md) i kosztuje około 0,5 USD:

```
uv run python -m probe.trust.run test-2
```

Trzeci test też ma 225 rozmów i własne [zasady](docs/raport-zaufanie/runda-3/zasady.md). Kosztuje około 0,9 USD:

```
uv run python -m probe.trust.run test-3
```

Czwarty test ma 275 rozmów, osobne [zasady](docs/raport-zaufanie/runda-4/zasady.md) i kosztuje około 1 USD:

```
uv run python -m probe.trust.run test-4
```

Piąty test ma 275 rozmów, osobne [zasady](docs/raport-zaufanie/runda-5/zasady.md) i kosztuje około 1 USD:

```
uv run python -m probe.trust.run test-5
```

Wynik i raport liczy się potem za darmo:

```
uv run python -m probe.trust.score
uv run python -m probe.trust.second.score
uv run python -m probe.trust.third.score
uv run python -m probe.trust.fourth.score
uv run python -m probe.trust.fifth.score
uv run python -m probe.trust.report
```

## Kalendarz pracownika

Program łączy się z osobnym kalendarzem Google „Jazdy próbne” tym samym kontem usługi co głos. Bez tego ustawienia reszta działa normalnie.

1. W projekcie Google Cloud włącz Google Calendar API. Jest bezpłatne.
2. Na komputerze otwórz [Kalendarz Google](https://calendar.google.com) i utwórz kalendarz „Jazdy próbne”.
3. W ustawieniach tego kalendarza, w części „Udostępnione dla”, dodaj adres konta usługi (pole `client_email` w `secrets/voice-agent.json`) z prawem „Wprowadzanie zmian i wyświetlanie szczegółów wydarzeń”.
4. Z części „Integrowanie kalendarza” skopiuj identyfikator kalendarza do `GOOGLE_CALENDAR_ID` w `.env`. Puste pole lub `0` wyłącza kalendarz.

Próba dodaje jeden zmyślony wpis, przenosi go i usuwa. Innych wpisów nie zmienia:

```
uv run python -m probe.check_calendar
```

Gdy działa strona, każda umówiona jazda pojawia się w kalendarzu zwykle w ciągu minuty. Awaria Google nie przeszkadza w umawianiu, a zaległe wpisy pojawią się po jej ustąpieniu.

Zmiany w kalendarzu działają też w drugą stronę:

- Przeciągnięcie wpisu zmienia termin jazdy. Musi to być pełna, wolna godzina, w której salon jest otwarty. Inaczej wpis wraca na poprzednie miejsce.
- Dwóch jazd tym samym autem nie da się od razu zamienić godzinami. Najpierw przenieś jedną na wolną godzinę, a każdy następny ruch zrób po około minucie.
- Usunięcie wpisu odwołuje jazdę i zwalnia godzinę. Przez minutę można je cofnąć, więc inną jazdę przenieś w to miejsce dopiero po około dwóch minutach.
- Przeniesienie wpisu do innego kalendarza działa jak usunięcie, więc też odwołuje jazdę.
- Usunięcie wpisu jazdy, która się już odbyła, niczego nie odwołuje.
- Program nie powiadamia klienta o zmianie. Robi to pracownik.
- Panel pokazuje przy rozmowie, czy jazda jest umówiona, przeniesiona czy odwołana. Na górze mówi o jazdach bez wpisu, braku połączenia, zmianach odrzucanych przez Google i przeniesieniach, których nie dało się przyjąć.
- Wpisy dodane ręcznie nie tworzą jazd, a zmiana tytułu, opisu lub długości nie zmienia danych jazdy.

Dane klientów w kalendarzu:

- Do Google trafiają: auto, termin, imię i telefon klienta.
- Po 7 dniach od jazdy program usuwa te dane z wpisu, także z kosza, a potem usuwa wpis. Robi to tylko wtedy, gdy strona działa.
- Kopie wpisów i wpisy przeniesione do innego kalendarza trzeba usunąć ręcznie.
- Przed wyłączeniem albo zmianą kalendarza usuń w Google cały kalendarz „Jazdy próbne”, bo program przestanie go czyścić.

`kod 404` oznacza zły identyfikator albo brak udostępnienia, a `kod 403` za małe uprawnienia lub wyłączone API.

## Rozmowa w przeglądarce

Dźwięk między stroną a agentem przenosi [LiveKit Cloud](https://cloud.livekit.io). Darmowy plan wystarcza do prób.

1. Załóż konto i projekt, najlepiej w regionie europejskim.
2. W ustawieniach projektu utwórz klucz. Adres projektu, klucz i sekret wpisz do `.env` w `LIVEKIT_URL`, `LIVEKIT_API_KEY` i `LIVEKIT_API_SECRET`.
3. Uruchom bazę, a potem w dwóch osobnych terminalach stronę i agenta:

```
uv run uvicorn app.main:app
uv run python -m voice_agent.main dev --log-level info
```

4. Zaloguj się w panelu http://127.0.0.1:8000/panel/, wybierz „Rozmowa próbna”, a potem „Zacznij rozmowę”. Klient wchodzi z linku, który tworzysz w zakładce „Linki”.

- Zamknięcie strony kończy rozmowę od razu. Po zerwaniu internetu agent czeka na powrót 60 s.
- Rozmowa trwa najwyżej 15 minut. Minutę przed końcem agent o tym uprzedza, a na koniec się żegna. Próby w terminalu nie mają limitu.
- Dźwięk nie jest nagrywany. Tekst zostaje tylko na tym komputerze, jak w rozmowie w terminalu.
- Strona działa tylko na tym komputerze. Inne adresy strony dopisuje się w `ALLOWED_ORIGINS`.
- Pomiar 10 rozmów według scenariusza opisuje [probe/browser-script.md](probe/browser-script.md).
- Próbę umawiania jazd, z porównaniem zapisów w bazie, opisuje [probe/booking-script.md](probe/booking-script.md).
- Przy zmianach strony wygodniej uruchomić `npm run dev` w `web/` i otworzyć http://127.0.0.1:5173/panel/.

### Na telefonie

[Tailscale](https://tailscale.com) otwiera stronę na Twoim telefonie bez publikowania jej w internecie. Komputer i telefon muszą być zalogowane na to samo konto Tailscale.

1. Udostępnij stronę tylko swoim urządzeniom. Polecenie wypisze adres zaczynający się od `https://`:

```
tailscale serve --bg 8000
```

2. Wpisz ten adres, bez ukośnika na końcu, do `ALLOWED_ORIGINS` w `.env` i uruchom stronę ponownie. Na telefonie otwórz ten adres z dopiskiem `/panel/`, zaloguj się i wybierz „Rozmowa próbna”.
3. Po próbie wyłącz udostępnianie:

```
tailscale serve reset
```

Nie używaj `tailscale funnel`, bo otwiera stronę całemu internetowi, a każda rozmowa kosztuje.

## Rozmowa próbna w terminalu

Potrzebna jest działająca baza z ofertą i usługi głosu, bez LiveKit. Najlepiej w słuchawkach, żeby mikrofon nie słyszał agenta.

```
uv run python -m voice_agent.main console --log-level warn
```

- Ctrl+C kończy rozmowę. Dźwięk nie jest nagrywany, więc nie dodawaj opcji `--record`.
- Wiersz `KARTY` pokazuje auta, które klient zobaczyłby na stronie.
- Agent podaje tylko ceny z oferty. Program zatrzymuje inną kwotę, zanim klient ją usłyszy.
- Tekst rozmowy, czasy odpowiedzi i zużycie usług trafiają do `probe-results/sessions/`, tylko na tym komputerze. Podawaj wymyślone dane.
- Tekst starszy niż 7 dni znika przy następnej rozmowie albo przy starcie strony, a potem raz na dobę. `PROBE_SAVE_TRANSCRIPT=0` wyłącza jego zapis.
- Listę mikrofonów i głośników pokazuje `--list-devices`. Wybór: `--input-device` i `--output-device` z nazwą.

Scenariusz rozmów do pomiaru jest w `probe/conversation-script.md`. Szybkość i koszt podsumowuje:

```
uv run python -m probe.summarize
```

Rozmowy tekstowe z prawdziwym modelem AI, bez głosu. Sprawdzają szukanie, karty, ceny i umawianie jazd (jazdy są tylko w pamięci):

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

Strona, w folderze `web/`: typy, styl, testy i budowanie.

```
npm run check
```

Ekran w prawdziwej przeglądarce, na komputerze i telefonie: wszystkie stany rozmowy, karty, klawiatura i dostępność. Rozmowa jest wtedy udawana. Pierwsze polecenie wystarczy raz:

```
npx playwright install --only-shell chromium
npm run e2e
```
