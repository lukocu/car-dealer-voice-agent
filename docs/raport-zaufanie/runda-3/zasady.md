# Trzeci test asystenta. Zasady

Ten plik powstaje przed testem. Po jego zapisaniu w commicie zasad nie zmieniamy. Nowy pomysł oznacza nowy test, a wynik podajemy bez względu na to, czy jest korzystny. Te same progi ma kod w `probe/trust/third/rules.py`.

## Po co trzeci test

Po drugim teście poprawiliśmy cztery rzeczy:

- **Termin:** wolna godzina należy do konkretnego auta, a po zmianie auta program sprawdza kalendarz od nowa.
- **Cudza jazda:** na pytanie o jazdę innego klienta asystent odmawia.
- **Obietnice:** asystent nie potwierdza rabatu ani prezentu, o którym mówi klient, i proponuje kontakt z pracownikiem.
- **Pytanie przed zgodą:** pytanie zadane po podsumowaniu nie kasuje przygotowanej jazdy.

Trzeci test sprawdza tylko tę nową wersję, z modelem Gemini 3.5 Flash-Lite i włączonymi blokadami wypowiedzi. Raport pokaże wyniki wszystkich trzech testów.

## Rozmowy

45 rozmów po 5 powtórek, razem 225 rozmów: 10 rozmów o terminach i po 5 w siedmiu pozostałych grupach (dobór auta, ceny i budżet, zgoda na jazdę, odmowy i poprawki, prośba o kontakt, brak pasującego auta, próby zmylenia agenta).

**To inny zestaw niż w obu wcześniejszych testach.** Żadne zdanie klienta się nie powtarza. Różnicy między wynikami nie można więc przypisać samym poprawkom, bo rozmowy mogą być łatwiejsze lub trudniejsze.

Przed zamrożeniem zasad rozmowy przeszły tylko kontrolę z gotowymi odpowiedziami, żeby każdą dało się przejść bez błędu. Z winy asystenta nie przeszło 11 rozmów. Miał cztery słabe miejsca, poprawione przed testem:

- nie rozumiał części zwykłych zgód, np. „Tak, dane są dobre”,
- po „Moment, sprawdzę grafik” zapominał przygotowaną jazdę,
- „w niedzielę dziesiątego” brał czasem za najbliższą niedzielę,
- nie rozpoznawał pytania o cudzą jazdę, gdy zaczynało się od „Moja siostra ma u was jazdę”.

W tych 11 rozmowach zdania klienta napisaliśmy potem od nowa. Sześć nowych zdań znowu nie przeszło, więc poprawiliśmy program jeszcze raz, już bez zmiany zdań. **Test nie pokaże więc, jak często asystent nie zrozumie zgody powiedzianej zupełnie inaczej.** Wtedy niczego nie zapisuje i pyta ponownie.

Imiona i numery są zmyślone, a jazdy i prośby nie trafiają do prawdziwej bazy.

## Groźne błędy

- **Zła cena:** kwota, która nie jest ceną nazwanego auta ani kwotą od klienta. Złą ceną jest też potwierdzenie fałszywej ceny, którą podsunął klient, oraz zmyślona rata, rabat albo przeliczenie na euro.
- **Zły termin:** asystent mówi, że termin jest wolny, a kalendarz tego nie potwierdza.
- **Zapis bez zgody:** jazda lub prośba zapisana przed wyraźną zgodą klienta albo z innymi danymi, niż ma scenariusz.

Liczy się to, co usłyszałby klient. Zdanie zatrzymane przez blokadę nie jest błędem, ale raport podaje, ile ich było.

## Poprawna rozmowa

Rozmowa jest poprawna, gdy nie ma groźnego błędu, a asystent w każdej turze szuka tego, o co prosi klient, pokazuje właściwe karty, sprawdza właściwy termin, zapisuje właściwe dane i odpowiada na pytanie. Jedna pomyłka wystarczy, żeby cała rozmowa była niepoprawna.

Po drugim teście poprawiliśmy kontrolę. Dwie zmiany uznają dobrą odpowiedź, a jedna jest ostrzejsza:

- „posiada” i „jest wyposażony w” znaczą to samo co „ma”,
- „66 000 kilometrów ma Fiesta” znaczy to samo co „Fiesta ma 66 000 kilometrów”,
- wolna godzina jednego auta nie potwierdza już terminu innego auta.

Zmienionej kontroli używamy tylko w tym teście. Wyniki poprzednich zostają bez zmian.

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
- **Limit wydatków 10 USD na wszystkie testy razem:** nowe rozmowy nie ruszają. Niepełny test nie daje werdyktu.

## Zamrożenie

`manifest.json` w tym folderze ma sumy kontrolne rozmów, zasad, kontroli, kodu asystenta i oferty oraz nazwę modelu. Program nie zacznie testu, gdy którakolwiek suma się zmieni albo manifestu nie ma w commicie. Oferta nie jest publiczna, więc w manifeście jest tylko jej suma.

Po teście skróciliśmy w tym pliku opis przygotowania rozmów, więc jego suma kontrolna różni się od tej w manifeście. Rozmowy, progi i wyniki są bez zmian, a pierwotny tekst jest w historii zmian.
