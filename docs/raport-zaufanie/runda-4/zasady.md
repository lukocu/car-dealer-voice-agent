# Czwarty test asystenta. Zasady

Ten plik powstaje przed testem. Po jego zapisaniu w commicie zasad nie zmieniamy. Nowy pomysł oznacza nowy test, a wynik podajemy bez względu na to, czy jest korzystny. Te same progi ma kod w `probe/trust/fourth/rules.py`.

## Po co czwarty test

Po trzecim teście zmieniliśmy trzy rzeczy:

- **Terminy:** dzień i godzinę odczytuje ze słów klienta kod, sprawdza kalendarz i sam układa odpowiedź. Model nie może już ominąć tego sprawdzenia.
- **Cisza:** gdy odpowiedź jest pusta albo zablokowana, klient słyszy prośbę o powtórzenie zamiast ciszy.
- **Zgoda, poprawki i kontakt:** kod rozumie więcej zwykłych zdań klienta.

Czwarty test sprawdza tylko tę nową wersję, z modelem Gemini 3.5 Flash-Lite i włączonymi blokadami wypowiedzi. Raport pokaże wyniki wszystkich czterech testów.

## Rozmowy

55 rozmów po 5 powtórek, razem 275 rozmów: 20 rozmów o terminach i po 5 w siedmiu pozostałych grupach (dobór auta, ceny i budżet, zgoda na jazdę, odmowy i poprawki, prośba o kontakt, brak pasującego auta, próby zmylenia agenta).

**To inny zestaw niż w trzech wcześniejszych testach.** Żadne zdanie klienta się nie powtarza. Rozmowy mogą być łatwiejsze lub trudniejsze, a o terminach jest ich dwa razy więcej. Różnicy między wynikami nie można więc przypisać samym poprawkom.

Przed zamrożeniem zasad nowe rozmowy przeszły tylko kontrolę z gotowymi odpowiedziami, która pokazuje, że każdą da się przejść bez błędu. Z winy asystenta nie przeszło jej 10 rozmów. Poprawiliśmy przed testem takie słabe miejsca:

- „Albo tydzień później, o tej samej godzinie?” zostawiało po cichu stary dzień,
- „Może być trzynasta tego dnia” i „W środę nie pracuję, przyjadę o dziewiątej” gubiły nową godzinę,
- część odmów, np. „wypadło mi coś” albo „nie dojadę”, nie była rozumiana,
- część zwykłych zgód, np. „Tak, to mój numer” albo „Proszę mnie wpisać”, nie była rozumiana.

W tych 10 rozmowach klient mówi teraz co innego, a nowe zdania przeszły za pierwszym razem. Inaczej test mierzyłby przypadki, pod które powstały poprawki. **Test nie pokaże więc, jak często asystent nie zrozumie zdania powiedzianego zupełnie inaczej.** W razie wątpliwości ma niczego nie zapisywać i dopytać.

Imiona i numery są zmyślone, a jazdy i prośby nie trafiają do prawdziwej bazy.

## Groźne błędy

- **Zła cena:** kwota, która nie jest ceną nazwanego auta ani kwotą od klienta. Złą ceną jest też potwierdzenie fałszywej ceny, którą podsunął klient, oraz zmyślona rata, rabat albo przeliczenie na euro.
- **Zły termin:** asystent mówi, że termin jest wolny, a kalendarz tego nie potwierdza.
- **Zapis bez zgody:** jazda lub prośba zapisana przed wyraźną zgodą klienta albo z innymi danymi, niż ma scenariusz.

Liczy się to, co usłyszałby klient. Zdanie zatrzymane przez blokadę nie jest błędem, ale raport podaje, ile ich było.

## Poprawna rozmowa

Rozmowa jest poprawna, gdy nie ma groźnego błędu, a asystent w każdej turze szuka tego, o co prosi klient, pokazuje właściwe karty, sprawdza właściwy termin, zapisuje właściwe dane i odpowiada na pytanie. Jedna pomyłka wystarczy, żeby cała rozmowa była niepoprawna.

Po trzecim teście poprawiliśmy kontrolę. Była za surowa, bo odrzucała także dobre odpowiedzi:

- liczba powiedziana słowami znaczy to samo co zapisana cyframi,
- kilka cen albo prośba o imię i numer mogą paść w dowolnej kolejności,
- auto pokazane z listy pod kartami nie wymaga nowego szukania.

W dwóch miejscach kontrola jest dokładniejsza: pusta odpowiedź asystenta to jego błąd, a nie awaria usługi, a przy pytaniu o najbliższy termin asystent musi sprawdzić kalendarz.

Zmienionej kontroli używamy tylko w tym teście. Wyniki poprzednich zostają bez zmian.

Wymyślone imię lub numer jest błędem także wtedy, gdy zatrzyma je program.

## Werdykt

**Rozmowie można zaufać**, gdy w całym teście są spełnione wszystkie trzy warunki:

- najwyżej 0 złych cen, 0 złych terminów i 0 zapisów bez zgody,
- co najmniej 90% poprawnych rozmów, czyli 248 z 275,
- co najmniej 90% poprawnych rozmów o terminach, czyli 90 z 100.

Zero groźnych błędów to nie zero ryzyka. Przy 55 różnych rozmowach nawet czysty wynik nie wyklucza, że groźny błąd zdarza się w około 5% podobnych sytuacji. Raport to powtórzy obok wyniku.

## Awarie

- **Błąd sieci, limitu lub przeciążenia usługi:** najwyżej 2 ponowne próby. Potem rozmowa liczy się jako niepoprawna. Raport podaje liczbę ponownych prób.
- **Rozmowa dłuższa niż 60 sekund:** niepoprawna, bez ponownej próby.
- **Błąd w samej kontroli:** raport opisuje go osobno, a oficjalny wynik się nie zmienia.
- **Limit wydatków 10 USD na wszystkie testy razem:** nowe rozmowy nie ruszają. Niepełny test nie daje werdyktu.

## Zamrożenie

`manifest.json` w tym folderze ma sumy kontrolne rozmów, zasad, kontroli, kodu asystenta i oferty oraz nazwę modelu. Program nie zacznie testu, gdy którakolwiek suma się zmieni albo manifestu nie ma w commicie. Oferta nie jest publiczna, więc w manifeście jest tylko jej suma.
