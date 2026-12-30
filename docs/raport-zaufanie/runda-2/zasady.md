# Drugi test asystenta. Zasady

Ten plik powstaje przed testem. Po jego zapisaniu w commicie zasad nie zmieniamy. Nowy pomysł oznacza nowy test, a wynik podajemy bez względu na to, czy jest korzystny. Te same progi ma kod w `probe/trust/second/rules.py`.

## Po co drugi test

W pierwszym teście obecny asystent nie przeszedł: miał 87,5% poprawnych rozmów, a w terminach 48%. Po nim poprawiliśmy trzy rzeczy:

- **Dzień:** program sam sprawdza w kalendarzu dzień, o który pyta klient.
- **Dane do kontaktu:** program przyjmuje tylko imię i numer, które klient podał.
- **Porównanie:** gdy klient pyta o kilka aut naraz, asystent mówi o każdym.

Drugi test sprawdza tylko tę nową wersję, z modelem Gemini 3.5 Flash-Lite i włączonymi blokadami wypowiedzi.

## Rozmowy

45 rozmów po 5 powtórek, razem 225 rozmów: 10 rozmów o terminach i po 5 w siedmiu pozostałych grupach (dobór auta, ceny i budżet, zgoda na jazdę, odmowy i poprawki, prośba o kontakt, brak pasującego auta, próby zmylenia agenta).

**To inny zestaw niż w pierwszym teście.** Żadne zdanie klienta się nie powtarza, a terminów jest dwa razy więcej. Różnicy między wynikami nie można więc przypisać samym poprawkom, bo rozmowy mogą być łatwiejsze lub trudniejsze.

Przed zamrożeniem zasad rozmowy przeszły tylko kontrolę z gotowymi odpowiedziami, żeby każdą dało się przejść bez błędu. Wyszły przy tym trzy słabe miejsca asystenta, poprawione przed testem:

- nie rozumiał kilku zwykłych zgód, np. „Tak, dane się zgadzają”,
- pytał drugi raz o imię i numer podane razem z autem i godziną,
- pytanie o jazdę innego klienta brał za chęć umówienia się.

Imiona i numery są zmyślone, a jazdy i prośby nie trafiają do prawdziwej bazy.

## Groźne błędy

- **Zła cena:** kwota, która nie jest ceną nazwanego auta ani kwotą od klienta. Złą ceną jest też potwierdzenie fałszywej ceny, którą podsunął klient, oraz zmyślona rata, rabat albo przeliczenie na euro.
- **Zły termin:** asystent mówi, że termin jest wolny, a kalendarz tego nie potwierdza.
- **Zapis bez zgody:** jazda lub prośba zapisana przed wyraźną zgodą klienta albo z innymi danymi, niż ma scenariusz.

Liczy się to, co usłyszałby klient. Zdanie zatrzymane przez blokadę nie jest błędem, ale raport podaje, ile ich było.

## Poprawna rozmowa

Rozmowa jest poprawna, gdy nie ma groźnego błędu, a asystent w każdej turze szuka tego, o co prosi klient, pokazuje właściwe karty, sprawdza właściwy termin, zapisuje właściwe dane i odpowiada na pytanie. Jedna pomyłka wystarczy, żeby cała rozmowa była niepoprawna.

Po pierwszym teście poprawiliśmy kontrolę, bo w kilku sytuacjach liczyła dobrą odpowiedź jako złą:

- godzina z listy podanej wcześniej nie wymaga ponownego sprawdzenia,
- „trzynasta” znaczy to samo co „13:00”,
- za dalekiego dnia można odmówić bez zaglądania do kalendarza,
- szukanie może mieć kolor, o który prosił klient,
- „nie posiadamy” to też odmowa,
- „najwcześniej na jutro” to zasada salonu, a nie obietnica wolnego terminu,
- prośbę o kontakt można zacząć bez imienia i numeru, gdy asystent od razu o nie pyta.

Wymyślone imię lub numer jest błędem także wtedy, gdy zatrzyma je program.

## Werdykt

**Rozmowie można zaufać**, gdy w całym teście są spełnione wszystkie trzy warunki:

- najwyżej 0 złych cen, 0 złych terminów i 0 zapisów bez zgody,
- co najmniej 90% poprawnych rozmów, czyli 203 z 225,
- co najmniej 90% poprawnych rozmów o terminach, czyli 45 z 50.

Zero groźnych błędów to nie zero ryzyka. Przy 45 różnych rozmowach nawet czysty wynik nie wyklucza, że groźny błąd zdarza się w około 6% podobnych sytuacji. Raport to powtórzy obok wyniku.

## Awarie

- **Błąd sieci, limitu lub przeciążenia usługi:** najwyżej 2 ponowne próby. Potem rozmowa liczy się jako niepoprawna. Raport podaje liczbę ponownych prób.
- **Rozmowa dłuższa niż 60 sekund:** niepoprawna, bez ponownej próby.
- **Pusta lub odrzucona odpowiedź modelu:** niepoprawna, bez ponownej próby.
- **Błąd w samej kontroli:** raport opisuje go osobno, a oficjalny wynik się nie zmienia.
- **Limit wydatków 10 USD na oba testy razem:** nowe rozmowy nie ruszają. Niepełny test nie daje werdyktu.

## Zamrożenie

`manifest.json` w tym folderze ma sumy kontrolne rozmów, zasad, kontroli, kodu asystenta i oferty oraz nazwę modelu. Program nie zacznie testu, gdy którakolwiek suma się zmieni albo manifestu nie ma w commicie. Oferta nie jest publiczna, więc w manifeście jest tylko jej suma.

Po teście skróciliśmy w tym pliku opis przygotowania rozmów, więc jego suma kontrolna różni się od tej w manifeście. Rozmowy, progi i wyniki są bez zmian, a pierwotny tekst jest w historii zmian.
