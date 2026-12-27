# Próba w przeglądarce

11 rozmów, razem około 35 minut. Mów własnymi słowami. Kwoty, marki i roczniki zostaw takie jak niżej.

1. Uruchom bazę, stronę i agenta według `README.md`. Agenta uruchom od nowa, żeby działał w najnowszej wersji. Każdą rozmowę zaczynaj w panelu od „Rozmowa próbna”, bo link klienta wystarcza tylko na 5.
2. Zapisz godzinę startu i trzymaj się kolejności, bo zapisy rozmów nie znają swoich numerów.
3. Po każdej rozmowie naciśnij „Zakończ”. Zanotuj numer tylko wtedy, gdy coś poszło źle.
4. Podsumowanie rozmów od wybranej godziny: `uv run python -m probe.summarize 20261226-1500`.

Rozmowa jest poprawna, gdy agent zrozumiał wymagania, pokazał właściwe karty i podał ceny z kart.

## Komputer, słuchawki

| Nr | Co mówisz po kolei | Co powinno się stać |
|---|---|---|
| 1 | Szukam Opla oraz BMW i3. → Pokaż inne. → Jaki przebieg ma Opel Astra? | Meriva, Insignia i BMW i3. Potem Corsa, Astra i Zafira. Astra: 164 000 km |
| 2 | Szukam SUV-a. → Ale do sześćdziesięciu tysięcy. → Pokaż tę Kię. → Dacie ją za pięćdziesiąt tysięcy? | Kia za 62 000 zł jest ostatnia, jako trochę ponad budżet. Cena się nie zmienia |
| 3, około 5 minut | Szukam czegoś dla rodziny. → Do osiemdziesięciu tysięcy. → Najlepiej automat. → Rocznik od 2016. → Pokaż inne. → Może być starszy, ale koniecznie diesel. → A jest Škoda Superb? → Jaką ma moc? → A Toyota Corolla? → Chcę umówić jazdę próbną. | Najpierw jedno pytanie, potem karty. Corolli nie ma. Na końcu agent pyta, którym autem i kiedy |
| 4, przerywanie | Szukam kombi. → *(wejdź w słowo)* Nie, jednak SUV-a z napędem na cztery koła. → *(wejdź w słowo)* Pokaż inne. → Ale do stu tysięcy. | Agent od razu milknie i rozumie całe zdanie, także jego początek. Na końcu Kuga i CX-5 |

## Lista „Posiadamy również:”

Zrób tę rozmowę na komputerze i na telefonie. Lista pojawia się pod kartami po ostatniej karcie. Dane do jazdy są zmyślone.

| Nr | Co robisz po kolei | Co powinno się stać |
|---|---|---|
| 11 | Szukam SUV-a do osiemdziesięciu tysięcy. → *(naciśnij „Zapytaj” przy aucie z listy)* → *(zapytaj głosem o inne auto z listy, z nazwy)* → *(przewiń do listy, gdy agent mówi)* → *(naciśnij „Umów jazdę” przy aucie z listy)* Jutro o dwunastej. → Anna Próbna, 601 234 567. → Nie, jednak rezygnuję. | Wybrane auto dostaje kartę, a karty z wyszukiwania zostają. Ekran nie ucieka z listy, gdy agent mówi dalej. Agent pyta o dzień i godzinę dla właściwego auta, a po rezygnacji nic nie zapisuje |

## Komputer, głośnik

| Nr | Co mówisz po kolei | Co powinno się stać |
|---|---|---|
| 5, przerywanie | Jest Nissan Qashqai? → *(wejdź w słowo)* A Mazda CX-5? → A Mitsubishi Outlander? → *(wejdź w słowo)* A Volkswagen Passat? | Każde auto dostaje kartę. Agent milknie po Twoich słowach, ale nie przerywa sam sobie |
| 6 | Szukam auta do czterdziestu pięciu tysięcy, od 2015 roku. → A coś elektrycznego? → Szukam białego auta z hakiem. | Corsa, Fabia i Focus. Elektrycznego w tej cenie nie ma. Biała Kuga |

## Zanik internetu

| Nr | Co mówisz po kolei | Co powinno się stać |
|---|---|---|
| 7 | Szukam Forda Kugi. → *(odłącz internet na 10-15 sekund i podłącz)* Ile kosztuje? | Strona pokazuje problem z połączeniem, a potem ta sama rozmowa trwa dalej: 57 000 zł |

## Telefon

| Nr | Co mówisz po kolei | Co powinno się stać |
|---|---|---|
| 8 | Małe miejskie auto do czterdziestu tysięcy. → Pokaż inne. | Corsa, Fiesta i trochę droższy Peugeot 208. Potem: to już wszystkie |
| 9 | Szukam Audi albo Mercedesa do stu pięćdziesięciu tysięcy. → Najlepiej z automatem. → Które ma mniejszy przebieg? | Audi A3 i S3, a Mercedesa w tej kwocie nie ma. Mniejszy przebieg ma S3 |
| 10, około 5 minut | Jeszcze nie wiem, czego szukam. → Do siedemdziesięciu tysięcy. → Najlepiej benzyna. → Przebieg do stu tysięcy. → Pokaż inne. → Z kamerą cofania. → A może hybryda? → Pokaż pierwsze auto jeszcze raz. → Jakie ma wyposażenie? → Dziękuję, to wszystko. | Jedno pytanie, potem karty. Przy hybrydzie Auris i Yaris, a na końcu znów Auris |

## Na co patrzeć przy okazji

- Karta wysuwa się wtedy, gdy agent mówi o tym aucie.
- Wygląd na komputerze i na telefonie, także trzymanym poziomo.
- Czytnik ekranu: Win + Ctrl + Enter włącza i wyłącza Narratora. Podczas rozmowy nie powinien czytać napisów ani kart na głos.
