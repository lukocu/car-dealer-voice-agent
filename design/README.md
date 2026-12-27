# Zasady wyglądu dla S-01

Wzór: [`layout-a.html`](layout-a.html), przegląd stanów: [`index.html`](index.html). Skąd te zasady: [inspiracje](../context/archive/2026-12-25-visual-direction/research.md), [wybór układu](../context/archive/2026-12-25-visual-direction/decision.md). Kod makiety jest wzorem wyglądu, nie gotowym kodem aplikacji.

## Styl

- Jasny premium: jasnoszare tło, białe karty, prawie czarny tekst, dużo miejsca.
- Jeden zielony akcent: głos, główny przycisk i auto, o którym mowa. Czerwony tylko dla problemu.
- Wszystkie wartości są w [`tokens.css`](tokens.css). S-01 przenosi ten plik i folder `fonts/` bez zmian i nie wpisuje kolorów ani rozmiarów poza nim. Wyjątek: wymiary jednego miejsca, np. znaku głosu.
- Czcionka Manrope, z plików projektu.

## Układ

| Część | Komputer i telefon w poziomie | Telefon w pionie |
|---|---|---|
| Informacja o AI | góra lewego panelu | góra ekranu |
| Rozmowa | lewy panel 25 rem, wszystkie napisy | pasek na dole, ostatnia wypowiedź |
| Jazda próbna lub prośba o kontakt | w panelu, nad napisami | w pasku na dole, nad napisem |
| Auta | po prawej, trzy obok siebie, gdy jest miejsce | rząd przesuwany w bok |
| „Posiadamy również:” | pod kartami, dwie kolumny, gdy jest miejsce | pod kartami, jedna kolumna |
| Duży znak głosu | w miejscu aut | nad paskiem rozmowy |

- „Rozmawiasz z asystentem AI” jest widoczne zawsze, także przed zgodą na mikrofon.
- Duży znak głosu jest widoczny do pierwszej karty. Potem zostaje mały, obok stanu słowami.
- Układ zmienia się sam. Pionowy obowiązuje do 899 px szerokości. Wyjątek: szerokość od 600 px i wysokość do 500 px, wtedy układ jak na komputerze, tylko ciaśniejszy.
- Nowa karta nie przesuwa napisów, które klient czyta. Karty same przewijają się do auta, o którym mówi agent. Gdy klient przegląda listę pod kartami, kolejne zdania agenta jej nie przewijają. Do kart wraca dopiero nowy wynik albo auto wybrane z listy.
- Napisy przewijają się za wypowiadanym słowem. Gdy klient sam je przewinie, czekają do następnej wypowiedzi.
- Karty pojawiają się po kolei, każda dopiero wtedy, gdy agent wypowie nazwę auta. Gdy klient przerwie, pozostałe pojawiają się po sekundzie ciszy.
- Nowe wyszukiwanie zastępuje karty, gdy agent wypowie nazwę pierwszego nowego auta. Powrót do auta z ekranu wysuwa jego kartę, a pozostałe zostają. Auto z listy pod kartami dostaje kartę obok nich.
- Na niskim telefonie karty przewija się w pionie, a pasek rozmowy zostaje na miejscu.

## Stany rozmowy

| Stan | Co widać i jaki jest tekst |
|---|---|
| `start` | „Opowiedz, jakiego auta szukasz”, trzy przykłady, „Zacznij rozmowę” |
| `connecting` | „Łączę”, „Zezwól na mikrofon, jeśli przeglądarka o to zapyta.” |
| `listening` | „Słucham”, spokojny ruch znaku głosu |
| `muted` | „Mikrofon wyłączony”, przekreślona ikona, znak głosu stoi |
| `thinking` | „Sprawdzam auta”, pięć kropek |
| `speaking` | „Mówię”, znak głosu na zielono, szybszy ruch |
| `denied` | „Brak zgody na mikrofon”, jak ją włączyć, „Spróbuj ponownie” |
| `error` | „Połączenie przerwane”, „Sprawdź internet i połącz się ponownie.”, „Połącz ponownie” |
| `ended` | „Rozmowa zakończona”, „Dziękujemy za rozmowę.”, „Zacznij nową rozmowę” |

- Przy `denied`, `error` i `ended` komunikat zastępuje znak głosu i przyciski. Auta zostają na ekranie.
- Czy po przerwaniu agent pamięta rozmowę, rozstrzyga S-01. Makieta pokazuje tylko wygląd.

## Karta auta

Kolejność: zdjęcie, marka i model, rok, przebieg i kolor, paliwo, moc i skrzynia, cena, „Umów jazdę”, autor zdjęcia. Na telefonie cena stoi obok nazwy.

| Stan | Co widać |
|---|---|
| zwykła | bez ramki |
| wskazana przez agenta | karta wysuwa się do przodu, pozostałe lekko się cofają; zielona ramka i napis „Teraz omawiane”. Makieta pokazuje tylko ramkę |
| `card-focus` | gruba czarna ramka wokół zaznaczonego przycisku |
| `card-loading` | „Wczytuję auto” i szare pola w układzie karty |
| `card-no-photo` | rysunek auta i „Brak zdjęcia”, także gdy plik się nie wczyta |

- „Umów jazdę” zaczyna umawianie głosem. Widać go tylko w trwającej rozmowie, na autach, które agent w niej podał. W czasie łączenia jest szary i nic nie robi. Czytnik ekranu słyszy też nazwę auta.

## „Posiadamy również:”

Do 6 innych aut pod kartami. Lista jest spokojniejsza niż karty: małe zdjęcia, cienkie linie, przyciski bez zielonego tła i bez „Teraz omawiane”.

- Kolejność w pozycji: zdjęcie, marka i model, cena, rok, przebieg i paliwo, „Zapytaj” i „Umów jazdę”, autor zdjęcia. Napis „Zdjęcia poglądowe” jest raz, pod nagłówkiem.
- Pojawia się, gdy widać wszystkie nowe karty, i niczego nie przesuwa. Pustej listy nie widać. Auto z kartą nie jest jednocześnie na liście.
- Po naciśnięciu przycisku agent mówi o aucie, a ono dostaje kartę. Zaznaczenie przechodzi z listy na tę kartę.
- Po końcu rozmowy lista zostaje bez przycisków, także na początku nowej rozmowy, do pierwszego wyniku.

## Jazda próbna i prośba o kontakt

| Stan | Co widać |
|---|---|
| jazda do sprawdzenia | zielona ramka, „Sprawdź dane”, auto, termin, imię, cały numer telefonu w trójkach, „Powiedz „tak”, jeśli wszystko się zgadza.” |
| jazda zapisana | jasnozielone tło i ptaszek, „Jazda umówiona”, auto, termin i imię, bez numeru |
| prośba do sprawdzenia | jak przy jeździe, ale „Sprawdź prośbę”, sprawa, imię i numer |
| prośba zapisana | jak przy jeździe, ale „Prośba zapisana”, sprawa i imię, bez numeru |

- Na ekranie jest najwyżej jedna z nich: dane do sprawdzenia albo to, co zapisano ostatnio.
- Nie ma przycisku zgody, bo klient zgadza się głosem.
- Po zapisie i po końcu rozmowy numer znika też z napisów. Zapisana jazda lub prośba zostaje na ekranie do nowej rozmowy, a niezapisane dane znikają.
- Na telefonie dane do sprawdzenia zastępują napisy, żeby auta i przyciski zostały widoczne. W pionie zapisane dane są krótsze, bez nazw pól.

## Panel pracownika

Osobna strona `/panel/`, z tymi samymi kolorami i czcionką. Kod: `web/src/panel/`, wygląd: `web/src/styles/panel.css`.

- Od 900 px szerokości lista jest po lewej (25 rem), a rozmowa po prawej. Na mniejszym ekranie widać jedno albo drugie, a link „Rozmowy” zostaje na górze.
- Lista ma dni, godzinę, długość, pierwsze słowa klienta oraz umówioną jazdę albo powód jej braku. Imię i numer są dopiero po otwarciu rozmowy.
- Prośby o kontakt są nad rozmowami w jasnozielonym polu, tylko gdy jakaś czeka. Numer pojawia się po rozwinięciu. Załatwiona prośba zostaje z przyciskiem „Cofnij” do odświeżenia strony.
- Szansa na sprzedaż to znacznik przy godzinie: „Gorący” na zielonym tle, „Ciepły” na jasnozielonym, „Zimny” na szarym, „Za mało danych” w samej ramce. Rozmowa bez oceny nie ma znacznika. Czerwony zostaje tylko dla problemów.
- W otwartej rozmowie część „Szansa na sprzedaż” wyjaśnia ocenę i powód braku jazdy. Ocena od AI jest podpisana. Przez 15 minut od rozmowy brak oceny to „Ocena w przygotowaniu”, a nowa ocena nie przesuwa czytanego tekstu.
- Jazda ma podpis „Jazda umówiona”, „Jazda przeniesiona” albo „Jazda odwołana” i aktualny termin. Odwołana ma szare tło i krzyżyk. Na liście zwykła jazda ma tylko ptaszek, auto i termin.
- Problem z kalendarzem jest nad prośbami: jazdy bez wpisu, brak połączenia albo przeniesienia, których nie da się przyjąć, z autem, obowiązującym terminem i powodem. Bez problemu nie ma tam nic.
- Rozmowa zaczyna się od oceny, umówionej jazdy i prośby o kontakt. Wypowiedzi klienta są w białych polach po prawej, a agenta zwykłym tekstem po lewej. Każda jest podpisana.
- Urwana wypowiedź ma dopisek „przerwane”. Zmyślona rozmowa ma napis „Przykład”, a jej numeru nie da się kliknąć.
- Wczytywanie, pusta lista, brak rozmowy i awaria mają osobne napisy. Awaria nigdy nie wygląda jak pusta lista.
- Po powrocie z rozmowy zaznaczenie wraca na link, który ją otworzył.
- Zakładka „Linki” zajmuje miejsce otwartej rozmowy, a lista rozmów zostaje obok. Nowy link jest w jasnozielonym polu z przyciskiem „Kopiuj” i znika po wyjściu z zakładki. Stan linku to słowo, a zielone tło ma tylko „Działa”. Wyłączenie wymaga drugiego kliknięcia.

## Ruch

- Porusza się tylko znak głosu, nowa karta, wysuwana karta i pojawiające się słowa.
- Przy ustawieniu ograniczonego ruchu nic się nie animuje.

## Dostępność

- Klawisz Tab idzie tak, jak wygląda ekran: na komputerze rozmowa i auta, na telefonie auta i rozmowa.
- Gdy przycisk znika, zaznaczenie przechodzi na główny przycisk nowego stanu.
- Zmianę stanu ogłasza jeden ukryty element `aria-live="polite"`. Ogłasza też jazdę próbną i prośbę o kontakt, bez numeru telefonu. Napisów nie ogłaszamy, bo agent mówi je na głos.
- S-01 sprawdza to z prawdziwym czytnikiem ekranu. Jeśli zagłusza agenta, ogłasza tylko łączenie, wyłączony mikrofon, problemy i koniec.
- Przyciski mają co najmniej 44 na 44 piksele. Linki w podpisie zdjęcia są zwykłym tekstem i są mniejsze.
- Kolor nigdy nie jest jedyną informacją: zawsze jest też napis, ikona albo ramka.

## Zdjęcia

- Proporcje 16:10, bez reklam, twarzy i czytelnych tablic. Kolor auta zgodny z ofertą, jeśli się da; prawdziwy kolor jest zawsze napisany na karcie.
- Zdjęcie innego egzemplarza ma napis „zdjęcie poglądowe”.
- Autor, licencja i lista zmian są w [`photos.json`](photos.json), a podpis z linkami na karcie.
- Plik ma najwyżej 1200 px szerokości i 200 KB. Auto bez zdjęcia trafia z powodem do [`photos-missing.json`](photos-missing.json).
- Podgląd wszystkich: `uv run python -m probe.photo_gallery`, potem otwórz `probe-results/photos.html`.

## Testy w S-01

- Stałe testy w przeglądarce, uruchamiane jednym poleceniem: każdy stan, telefon w pionie i w poziomie, długa wypowiedź, klawisz Tab, błędy w konsoli.

## Czego nie robić

- Awatara, postaci 3D, ciemnego tła i kolorowych gradientów.
- Stanu pokazanego samą animacją albo samym kolorem.
- Czarnego paska „Makieta”: służy tylko do oglądania.
