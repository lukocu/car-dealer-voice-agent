"""Sposoby podania terminu. Oczekiwania wynikają z języka polskiego, a nie z działania programu.

Każdy wiersz to wypowiedź i wynik: dzień z godziną albo bez, powód dopytania lub „brak dnia”.
"""

from datetime import date

import pytest

from voice_agent.calendar_text import Unclear, find_client_term, fold, read_client_term

WEDNESDAY = date(2026, 9, 9)
SATURDAY = date(2027, 1, 2)
SUNDAY = date(2026, 9, 13)
MONTH_END = date(2026, 10, 30)
YEAR_END = date(2026, 12, 30)

REASONS = {
    "który dzień": Unclear.DAY,
    "kilka dni": Unclear.SEVERAL_DAYS,
    "która godzina": Unclear.HOUR,
    "minuty": Unclear.MINUTES,
    "brak dnia": None,
}

WEEKDAYS_TEXT = """
w czwartek = 10.09
w piątek = 11.09
w sobotę = 12.09
w niedzielę = 13.09
w poniedziałek = 14.09
we wtorek = 15.09
piątek = 11.09
na poniedziałek = 14.09
w ten czwartek = 10.09
w najbliższy piątek = 11.09
w najbliższą sobotę = 12.09
macie coś wolnego w piątek? = 11.09
jakie są godziny w poniedziałek? = 14.09
kiedy najwcześniej w piątek? = 11.09
w tym tygodniu w piątek = 11.09
w piątek w tym tygodniu = 11.09
przejechałabym się w sobotę = 12.09
wtorek mi pasuje = 15.09
niech będzie czwartek = 10.09
poproszę jazdę na wtorek = 15.09
w środę = który dzień
w środę o 10 = który dzień
w przyszły piątek = który dzień
w przyszły piątek o 11 = który dzień
w następny wtorek = który dzień
w kolejną sobotę = który dzień
w każdy piątek = który dzień
co piątek = który dzień
od poniedziałku = który dzień
po niedzieli = który dzień
przed piątkiem = który dzień
nie w piątek = który dzień
najpóźniej w piątek = który dzień
w tym tygodniu we wtorek = który dzień
w piątek albo w sobotę = kilka dni
w poniedziałek lub wtorek o 10 = kilka dni
czwartek czy piątek? = kilka dni
między poniedziałkiem a środą = kilka dni
"""

DATES_TEXT = """
15 września = 15.09
15 września o 13 = 15.09 13
15 września 2026 o 13 = 15.09 13
piętnastego września = 15.09
piętnasty września = 15.09
piętnasty września, trzynasta = 15.09 13
piętnasty września o trzynastej = 15.09 13
trzynasta, piętnasty września = 15.09 13
szesnasty o czternastej = 16.09 14
dwudziesty drugi o czternastej = 22.09 14
piętnastego o trzynastej = 15.09 13
piętnastego dziewiątego = 15.09
piętnasty dziewiąty o trzynastej = 15.09 13
15.09 = 15.09
15.09 o 13 = 15.09 13
15.09.2026 = 15.09
15.09.2026 o 13:00 = 15.09 13
15.9.2026 o 13 = 15.09 13
15.09.26 = 15.09
15/09 o 13 = 15.09 13
2026-09-15 o 13 = 15.09 13
15-go września = 15.09
15-ego o 13 = 15.09 13
22-go o dziewiątej = 22.09 9
dwudziestego drugiego = 22.09
dwudziestego drugiego o dziewiątej = 22.09 9
dwudziesty drugi września o dziewiątej = 22.09 9
dwudziestego pierwszego września = 21.09
trzydziestego września o dwunastej = 30.09 12
pierwszego października o dziesiątej = 01.10 10
pierwszy października = 01.10
drugi października o jedenastej = 02.10 11
trzeci października = 03.10
01.10 o 10 = 01.10 10
na dziesiątego = 10.09
na dziesiątego na czternastą = 10.09 14
szesnastego = 16.09
w poniedziałek czternastego = 14.09
w poniedziałek czternastego o dziesiątej = 14.09 10
poniedziałek czternasty września, dziesiąta = 14.09 10
w poniedziałek czternastego września na dziesiątą = 14.09 10
czternastego września w poniedziałek o dziesiątej = 14.09 10
w poniedziałek 14 września o 10 = 14.09 10
w poniedziałek 14.09 o 10 = 14.09 10
w czwartek dziesiątego = 10.09
w środę 9 września o 15 = 09.09 15
do obejrzenia piętnastego września = 15.09
9 września = 09.09
30 lutego = który dzień
31.09 = który dzień
8 września = który dzień
1 września o 10 = który dzień
w poniedziałek 15 września = który dzień
we wtorek czternastego = który dzień
w piątek 15.09 = który dzień
szesnasty albo siedemnasty września = kilka dni
15 albo 16 września = kilka dni
15-16 września = kilka dni
15 września albo 16 września = kilka dni
piętnastego lub szesnastego = kilka dni
piętnastego albo w piątek = kilka dni
przed 15 września = który dzień
po piętnastym września = który dzień
po 15.09 = który dzień
do 15.09 = który dzień
na koniec miesiąca = który dzień
w połowie września = który dzień
na początku października = który dzień
w grudniu = który dzień
"""

RELATIVE_TEXT = """
jutro = 10.09
jutro rano = 10.09
jutro po południu = 10.09
pojutrze = 11.09
na jutro = 10.09
jutro, w czwartek = 10.09
pojutrze w piątek o 11 = 11.09 11
dzisiaj = 09.09
dziś po południu = 09.09
jeszcze dzisiaj = 09.09
dziś o 16 = 09.09 16
dzisiaj szesnasta = 09.09 16
dzisiaj w środę = 09.09
za dwa dni = 11.09
za 2 dni o 11 = 11.09 11
za trzy dni = 12.09
za trzy dni o jedenastej = 12.09 11
za cztery dni = 13.09
za pięć dni o 9 = 14.09 9
za siedem dni = 16.09
za dziesięć dni = 19.09
za czternaście dni = 23.09
za dwa dni, w piątek = 11.09
za tydzień o 10 = 16.09 10
dokładnie od dziś za tydzień = 16.09
za tydzień w środę = 16.09
za tydzień w środę o 10 = 16.09 10
w środę za tydzień o 10 = 16.09 10
za tydzień w piątek o 10 = 18.09 10
w piątek za tydzień o 10 = 18.09 10
za tydzień w sobotę = 19.09
za dwa tygodnie w środę = 23.09
za 2 tygodnie w czwartek = 24.09
za dwa tygodnie o dwunastej = 23.09 12
w przyszłym tygodniu w środę o 11 = 16.09 11
w przyszłym tygodniu we wtorek = 15.09
we wtorek w przyszłym tygodniu = 15.09
w następnym tygodniu w piątek o 10 = 18.09 10
w kolejnym tygodniu w poniedziałek = 14.09
na przyszły tydzień na czwartek = 17.09
w przyszłym tygodniu, 15 września = 15.09
za tydzień = który dzień
za dwa tygodnie = który dzień
w przyszłym tygodniu = który dzień
w przyszłym tygodniu o 10 = który dzień
w tym tygodniu = który dzień
za tydzień we wtorek = który dzień
za tydzień w poniedziałek o 10 = który dzień
w przyszłym tygodniu 25 września = który dzień
za kilka dni = który dzień
za parę dni o 10 = który dzień
za dwa lub trzy dni = który dzień
za trzy dni w piątek = który dzień
za miesiąc = który dzień
w weekend = który dzień
w majówkę = który dzień
w ostatni dzień miesiąca = który dzień
jutro lub kiedy indziej = który dzień
jutro albo w weekend = który dzień
każdy dzień po szesnastej = który dzień
jutro, a najlepiej jeszcze dziś = kilka dni
najlepiej dziś = 09.09
w piątek po świętach = który dzień
w ciągu tygodnia = który dzień
od jutra = który dzień
po jutrze, od pojutrza = który dzień
nie jutro = który dzień
dziś albo jutro = kilka dni
jutro lub pojutrze = kilka dni
jutro czy dzisiaj? = kilka dni
jutro albo w sobotę = kilka dni
"""

HOURS_TEXT = """
jutro o dziesiątej = 10.09 10
jutro o 10 = 10.09 10
jutro o 10:00 = 10.09 10
jutro o 10.00 = 10.09 10
jutro na dziesiątą = 10.09 10
jutro na 10 = 10.09 10
jutro na 10-tą = 10.09 10
jutro o 10-tej = 10.09 10
jutro o 17tej = 10.09 17
jutro 10 = 10.09 10
jutro dziesiąta = 10.09 10
dziesiąta jutro = 10.09 10
jutro, dziesiąta = 10.09 10
jutro dziesiąta zero zero = 10.09 10
jutro o dziesiątej zero zero = 10.09 10
jutro o 10 00 = 10.09 10
jutro o godzinie dziesiątej = 10.09 10
jutro godzina dziesiąta = 10.09 10
jutro godz. 10 = 10.09 10
jutro o godz. 10 = 10.09 10
jutro tak o dziesiątej = 10.09 10
jutro tak na dziesiątą = 10.09 10
jutro najlepiej o dziesiątej = 10.09 10
jutro o dziesiątej rano = 10.09 10
jutro rano o dziewiątej = 10.09 9
o dziesiątej jutro = 10.09 10
wtorek, szesnasta = 15.09 16
wtorek szesnasta = 15.09 16
wtorek godzina szesnasta = 15.09 16
sobota jedenasta = 12.09 11
na sobotę na jedenastą = 12.09 11
poniedziałek dziesiąta = 14.09 10
trzynasta w piątek = 11.09 13
czy trzynasta w piątek wchodzi w grę? = 11.09 13
a w piątek trzynasta? = 11.09 13
czy dwunasta w piątek jest wolna? = 11.09 12
w piątek dwunasta też pasuje = 11.09 12
w piątek 12 = 11.09 12
w piątek w południe = 11.09 12
w piątek w samo południe = 11.09 12
w piątek w południe o dwunastej = 11.09 12
w piątek do południa = 11.09
w piątek przed południem = 11.09
w piątek przed południem o jedenastej = 11.09 11
w piątek wieczorem = 11.09
w czwartek po pracy = 10.09
w poniedziałek z samego rana = 14.09
w piątek o pierwszej = 11.09 13
w piątek o drugiej po południu = 11.09 14
w piątek druga po południu = 11.09 14
w piątek o trzeciej = 11.09 15
w piątek o trzeciej po południu = 11.09 15
w piątek na trzecią = 11.09 15
w piątek o 3 = 11.09 15
w piątek na 3 = 11.09 15
w piątek o czwartej = 11.09 16
w piątek o piątej = 11.09 17
w piątek o drugiej, czyli o czternastej = 11.09 14
w piątek o szóstej rano = 11.09 6
w piątek o 6 rano = 11.09 6
w piątek rano o szóstej = 11.09 6
w piątek o siódmej = 11.09 7
w piątek o siódmej wieczorem = 11.09 19
w piątek wieczorem o ósmej = 11.09 20
w piątek o osiemnastej = 11.09 18
w piątek o 9 rano = 11.09 9
w piątek o ósmej = 11.09 8
w piątek o 10:30 = minuty
w piątek o 10.30 = minuty
w piątek 10.30 = minuty
w piątek o 10 30 = minuty
w piątek o 9:15 = minuty
w piątek o dziesiątej trzydzieści = minuty
w piątek dziesiąta trzydzieści = minuty
w piątek o dziesiątej piętnaście = minuty
w piątek o jedenastej czterdzieści pięć = minuty
w piątek o trzeciej trzydzieści = minuty
w piątek o dziesiątej zero pięć = minuty
w piątek o wpół do dwunastej = minuty
w piątek wpół do trzeciej = minuty
w piątek pół do dziesiątej = minuty
w piątek kwadrans po dwunastej = minuty
w piątek za kwadrans dziesiąta = minuty
w piątek za pięć minut dziesiąta = minuty
w piątek po 15 = która godzina
w piątek po piętnastej = która godzina
w piątek po trzeciej = która godzina
w piątek przed dwunastą = która godzina
w piątek około jedenastej = która godzina
w piątek koło 11 = która godzina
w piątek koło południa = która godzina
w piątek w okolicach południa = która godzina
w piątek gdzieś o dziesiątej = która godzina
w piątek gdzieś tak na dziesiątą = która godzina
w piątek mniej więcej o dziesiątej = która godzina
w piątek najwcześniej o jedenastej = która godzina
w piątek najpóźniej o 14 = który dzień
w piątek od dziesiątej = która godzina
w piątek do 14 = która godzina
w piątek od 10 do 12 = która godzina
w piątek między dziesiątą a dwunastą = która godzina
w piątek o jedenastej lub później = która godzina
w piątek o 11 albo trochę wcześniej = która godzina
w piątek o 14 z minutami = minuty
w piątek o 10 lub 11 = która godzina
w piątek o dziesiątej albo o jedenastej = która godzina
w piątek dziesiąta czy jedenasta? = która godzina
w piątek o dziesiątej, znaczy o jedenastej = która godzina
dzisiaj za godzinę = która godzina
dziś za dwie godziny = która godzina
"""

CORRECTIONS_TEXT = """
nie w piątek, tylko w sobotę o 11 = 12.09 11
w piątek nie dojadę, przyjadę w czwartek o 10 = 10.09 10
w piątek nie zdążę, wolę czwartek = 10.09
o 10 nie dojadę, w piątek o 12 = 11.09 12
nie w piątek tylko w sobotę = 12.09
nie w piątek, ale w sobotę o 11 = 12.09 11
nie na piątek, lecz na poniedziałek = 14.09
nie jutro, tylko pojutrze = 11.09
nie jutro, tylko 15 września = 15.09
w sobotę, a nie w piątek = 12.09
w sobotę o 11, a nie o 10 = 12.09 11
w piątek, ale nie o 10, tylko o 12 = 11.09 12
w piątek nie mogę, może sobota o 11 = 12.09 11
w piątek nie dam rady, wolę poniedziałek = 14.09
zamiast poniedziałku jednak piątek = 11.09
w sobotę zamiast w piątek = 12.09
piątek odpada, może wtorek = 15.09
piątek mi nie pasuje, poproszę sobotę = 12.09
jutro nie mam czasu, pojutrze o 12 = 11.09 12
nie, w piątek = 11.09
nie, jednak w sobotę o jedenastej = 12.09 11
jednak w sobotę o jedenastej = 12.09 11
nie pamiętam, chyba w piątek o 11 = 11.09 11
nie wiem, może w piątek o 12 = 11.09 12
nie mam nic przeciwko, piątek o dziesiątej = 11.09 10
w piątek o dziesiątej nie, o jedenastej tak = który dzień
nie ma problemu, w piątek o 12 = 11.09 12
czemu nie, w piątek o 12 = 11.09 12
nie za drogi, umówmy jazdę w piątek o 10 = 11.09 10
nie Honda, tylko Fiat, w piątek o 10 = 11.09 10
w piątek nie mogę = który dzień
w piątek nie mogę, w sobotę też nie = który dzień
nie w piątek o 10, tylko o 12 = który dzień
w piątek, ale nie o 10 = który dzień
każdy dzień oprócz piątku = który dzień
nie w piątek ani w sobotę = kilka dni
nie tylko w piątek, w sobotę też = kilka dni
"""

OTHER_NUMBERS_TEXT = """
Golf za 60 tysięcy w piątek = 11.09
w piątek, budżet do 60 tysięcy = 11.09
w piątek, do 12 tysięcy = 11.09
we wtorek, rocznik 2019 = 15.09
Golfem z 2019 roku w piątek = 11.09
Golfem z 2019 roku w piątek o 13 = 11.09 13
numer 601 234 567, piątek = 11.09
numer 601 234 567, piątek o 13 = 11.09 13
w piątek, 601 234 567 = 11.09
w piątek 601 234 567 = 11.09
w piątek o 13, 601 234 567 = 11.09 13
jutro, pięćset sto dwieście = 10.09
jutro 500 100 200 = 10.09
w piątek autem za 69 900 zł = 11.09
w piątek auto 150 koni = 11.09
w piątek tym za 99.90 = 11.09
w piątek silnik 2.0 = 11.09
w piątek silnik 1.5 litra = 11.09
w piątek z przebiegiem do 90 tysięcy = 11.09
w piątek dla 5 osób = 11.09
w piątek, ósma generacja Golfa = 11.09
jutro dziesiąta generacja Civica = 10.09
w piątek Mazdą 6 = 11.09
w piątek Mazdą CX-5 = 11.09
w piątek Peugeotem 508 = 11.09
w piątek Audi A4 o 12 = 11.09 12
w piątek tym drugim autem = 11.09
w piątek ten drugi Golf = 11.09
ten trzeci z listy, w piątek o 12 = 11.09 12
w piątek pierwszego Golfa = który dzień
chcę się umówić na jazdę = brak dnia
tego drugiego poproszę = brak dnia
z nawigacją w środku = brak dnia
do 60 tysięcy = brak dnia
rocznik 2019 = brak dnia
z 2019 roku, 150 koni = brak dnia
mój numer to 601 234 567 = brak dnia
601.234.567 = brak dnia
sześćset jeden dwieście trzydzieści cztery = brak dnia
silnik 1.6 = brak dnia
spalanie 6.5 litra = brak dnia
o dziesiątej = brak dnia
gwarancja na 12 miesięcy = brak dnia
nie, dziękuję = brak dnia
"""

HOLIDAYS_TEXT = """
w Święto Niepodległości o 12 = 11.11 12
jedenastego listopada o dwunastej = 11.11 12
w Wigilię o dziesiątej = 24.12 10
w Boże Narodzenie = 25.12
w Nowy Rok = 01.01.2027
we Wszystkich Świętych = 01.11
po Wigilii = który dzień
po świętach = który dzień
przed świętami = który dzień
"""

SATURDAY_TEXT = """
w poniedziałek o 9 = 04.01 9
w przyszłym tygodniu w piątek = 08.01
w przyszłym tygodniu w sobotę o 10 = 09.01 10
za tydzień o jedenastej = 09.01 11
za tydzień w sobotę = 09.01
w sobotę za tydzień = 09.01
dzisiaj, w sobotę o 12 = 02.01 12
w Trzech Króli o 10 = 06.01 10
w piątek 8 stycznia = 08.01
w piątek ósmy stycznia, dziewiąta = 08.01 9
08.01 o 9 = 08.01 9
za trzy dni, we wtorek = 05.01
w sobotę o 10 = który dzień
za tydzień w piątek o 9 = który dzień
w piątek 15 = który dzień
w tym tygodniu w piątek o 9 = który dzień
2 grudnia 2026 = który dzień
"""

SUNDAY_TEXT = """
w poniedziałek o 12 = 14.09 12
jutro o 12 = 14.09 12
w przyszłym tygodniu w poniedziałek = 14.09
w przyszłym tygodniu w niedzielę = 20.09
za tydzień w niedzielę = 20.09
za tydzień w poniedziałek = który dzień
"""

MONTH_END_TEXT = """
jutro o 11 = 31.10 11
pojutrze = 01.11
za trzy dni o 9 = 02.11 9
w poniedziałek o 14 = 02.11 14
pierwszego listopada = 01.11
na pierwszego = 01.11
drugiego listopada o 14 = 02.11 14
02.11 o 14 = 02.11 14
dwunastego o 14 = 12.11 14
trzydziestego pierwszego = 31.10
trzydziestego = 30.11
za tydzień w piątek = 06.11
w przyszłym tygodniu we wtorek o 10 = 03.11 10
"""

YEAR_END_TEXT = """
jutro o 10 = 31.12 10
pojutrze o 10 = 01.01.2027 10
w sobotę o 10 = 02.01.2027 10
w poniedziałek czwartego stycznia o 9 = 04.01.2027 9
4 stycznia = 04.01.2027
04.01 o 9 = 04.01.2027 9
04.01.2027 o 9 = 04.01.2027 9
piątego stycznia na 15 = 05.01.2027 15
za tydzień w środę o 13 = 06.01.2027 13
w przyszłym tygodniu w czwartek = 07.01.2027
za dziesięć dni o 10 = 09.01.2027 10
trzynastego = 13.01.2027
w Trzech Króli = 06.01.2027
29 grudnia = który dzień
"""

GROUPS = (
    (WEDNESDAY, WEEKDAYS_TEXT),
    (WEDNESDAY, DATES_TEXT),
    (WEDNESDAY, RELATIVE_TEXT),
    (WEDNESDAY, HOURS_TEXT),
    (WEDNESDAY, CORRECTIONS_TEXT),
    (WEDNESDAY, OTHER_NUMBERS_TEXT),
    (WEDNESDAY, HOLIDAYS_TEXT),
    (SATURDAY, SATURDAY_TEXT),
    (SUNDAY, SUNDAY_TEXT),
    (MONTH_END, MONTH_END_TEXT),
    (YEAR_END, YEAR_END_TEXT),
)


def read_line(today, line):
    says, expected = line.split(" = ")
    if expected in REASONS:
        return today, says, REASONS[expected]
    day, _, hour = expected.partition(" ")
    number, month, *year = map(int, day.split("."))
    made = date(year[0] if year else today.year, month, number)
    return today, says, (made, int(hour) if hour else None)


PHRASES = [read_line(today, line) for today, text in GROUPS for line in text.strip().splitlines()]


@pytest.mark.parametrize(("today", "says", "expected"), PHRASES)
def test_phrase_is_read_as_a_client_means_it(today, says, expected):
    assert read_client_term(says, today) == expected
    # Zdanie bywa częścią dłuższej wypowiedzi.
    assert read_client_term(f"Dzień dobry. {says}, dobrze?", today) == expected


@pytest.mark.parametrize(
    ("today", "says"), [(d, says) for d, says, e in PHRASES if not isinstance(e, tuple)]
)
def test_uncertain_phrase_never_gives_a_term(today, says):
    assert find_client_term(says, today) is None


def test_set_is_large_and_has_no_repeats():
    phrases = [" ".join(fold(says).replace(",", " ").split()) for _, says, _ in PHRASES]

    assert len({(today, says) for today, says, _ in PHRASES}) == len(PHRASES)
    # Sam przecinek nie robi z wypowiedzi nowego przykładu.
    assert len(set(phrases)) >= 300
