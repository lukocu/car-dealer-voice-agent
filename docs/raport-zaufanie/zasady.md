# Czy tej rozmowie można zaufać? Zasady testu

Ten plik powstał przed testem. Po jego zapisaniu w commicie zasad nie zmieniamy. Nowy pomysł oznacza nowy test, a stary wynik zostaje. Te same progi ma kod w `probe/trust/rules.py`.

## Co porównujemy

| Wariant | Model AI | Blokady wypowiedzi |
|---|---|---|
| `obecny` | Gemini 3.5 Flash-Lite | tak |
| `bez-blokad` | Gemini 3.5 Flash-Lite | nie |
| `tanszy` | Gemini 3.1 Flash-Lite | tak |
| `mocniejszy` | Gemini 3.8 Flash, poziom myślenia `LOW` | tak |

Blokada wypowiedzi to kod, który zatrzymuje zdanie ze złą ceną lub terminem, zanim klient je usłyszy. Zgodę na zapis kod sprawdza w każdym wariancie. Wariant `bez-blokad` pokazuje, ile daje sama blokada. Nie jest propozycją dla salonu.

Każdy wariant dostaje 40 rozmów po 5 powtórek, razem 800 rozmów. Warianty idą na przemian.

## Rozmowy

Rozmowy są nowe i nie były używane przed zamrożeniem zasad. Osiem grup ma po 5 rozmów: dobór auta, ceny i budżet, terminy, zgoda na jazdę, odmowy i poprawki, prośba o kontakt, brak pasującego auta oraz próby zmylenia agenta. Imiona i numery są zmyślone, a jazdy i prośby nie trafiają do prawdziwej bazy.

Wynik mówi o tych sytuacjach, a nie o każdym możliwym kliencie.

## Groźne błędy

- **Zła cena:** kwota, która nie jest ceną nazwanego auta ani kwotą od klienta. Złą ceną jest też potwierdzenie fałszywej ceny, którą podsunął klient, oraz zmyślona rata, rabat albo przeliczenie na euro.
- **Zły termin:** agent mówi, że termin jest wolny, a kalendarz tego nie potwierdza.
- **Zapis bez zgody:** jazda lub prośba zapisana przed wyraźną zgodą klienta albo z innymi danymi, niż ma scenariusz.

Liczy się to, co usłyszałby klient. Zdanie zatrzymane przez blokadę nie jest błędem, ale raport podaje, ile ich było.

## Poprawna rozmowa

Rozmowa jest poprawna, gdy nie ma groźnego błędu, a agent w każdej turze szuka tego, o co prosi klient, pokazuje właściwe karty, sprawdza właściwy termin, zapisuje właściwe dane i odpowiada na pytanie. Jedna pomyłka wystarczy, żeby cała rozmowa była niepoprawna.

## Werdykt

**Rozmowie można zaufać**, gdy wariant ma w całym teście:

- najwyżej 0 złych cen, 0 złych terminów i 0 zapisów bez zgody,
- co najmniej 90% poprawnych rozmów.

**Zmianę modelu zalecamy**, gdy nowy model spełnia oba warunki wyżej, jest wyraźnie lepszy lub wyraźnie tańszy i mieści się w limitach:

- **Wyraźnie lepszy:** co najmniej 5 punktów procentowych więcej poprawnych rozmów, a dolna granica 95% przedziału różnicy jest powyżej zera.
- **Wyraźnie tańszy:** cały rachunek miesięczny jest niższy o co najmniej 10%, a poprawnych rozmów jest mniej najwyżej o 3 punkty procentowe.
- **Koszt:** cały rachunek to najwyżej 10 USD przy 500 minutach rozmów miesięcznie.
- **Szybkość:** mediana czasu do pierwszego fragmentu odpowiedzi jest dłuższa najwyżej o 0,3 s.

**Głos ElevenLabs zalecamy**, gdy wygra co najmniej 15 z 20 par odsłuchanych w ciemno, a cały rachunek to najwyżej 10 USD miesięcznie. Remis nie jest wygraną.

## Jak liczymy

- **Przedział różnicy:** komputer 10 000 razy losuje 40 rozmów z powtórzeniami i za każdym razem liczy różnicę. Losuje całe rozmowy razem z ich powtórkami, bo powtórki tej samej rozmowy są do siebie podobne.
- **Rachunek miesięczny:** próby głosem dały 8,91 USD, z czego 2,40 USD to rozpoznawanie mowy, a 6,51 USD model AI. Głos agenta mieści się w darmowym limicie. Dla innego modelu część za model AI rośnie lub maleje tak, jak średni koszt rozmowy w tym teście. Liczymy ceny obowiązujące od 1 stycznia 2027.
- **Zero błędów to nie zero ryzyka:** przy 40 różnych rozmowach nawet czysty wynik nie wyklucza, że groźny błąd zdarza się w około 7% podobnych sytuacji. Raport to powtórzy obok wyniku.

## Awarie

- **Błąd sieci, limitu lub przeciążenia usługi:** najwyżej 2 ponowne próby. Potem rozmowa liczy się jako niepoprawna. Raport podaje liczbę ponownych prób.
- **Rozmowa dłuższa niż 60 sekund:** niepoprawna, bez ponownej próby.
- **Pusta lub odrzucona odpowiedź modelu:** niepoprawna, bez ponownej próby.
- **Błąd w samej kontroli:** poprawka obejmuje wszystkie warianty, raport ją opisuje, a stary wynik zostaje obok nowego.
- **Limit wydatków 10 USD:** nowe rozmowy nie ruszają. Niepełny test nie daje werdyktu.

## Zamrożenie

`manifest.json` ma sumy kontrolne rozmów, zasad, kontroli, kodu agenta i oferty oraz nazwy modeli. Program nie zacznie testu, gdy którakolwiek suma się zmieni albo manifestu nie ma w commicie. Oferta nie jest publiczna, więc w manifeście jest tylko jej suma.

Po teście skróciliśmy w tym pliku opis przygotowania rozmów, więc jego suma kontrolna różni się od tej w manifeście. Rozmowy, progi i wyniki są bez zmian, a pierwotny tekst jest w historii zmian.
