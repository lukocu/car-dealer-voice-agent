"""Pisze raport na GitHub: `README.md` i wykresy. Nic nie kosztuje.

uv run python -m probe.trust.report

Wszystkie liczby pochodzą z pięciu plików `results.json`. Gdy wynik nie pasuje do słów raportu,
program przerywa, zamiast napisać nieprawdę.
"""

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from datetime import date
from html import escape
from pathlib import Path
from typing import Any, NamedTuple

from probe.trust.fifth.score import RESULTS as FIFTH_RESULTS
from probe.trust.fourth.score import RESULTS as FOURTH_RESULTS
from probe.trust.rules import LEAST_CORRECT
from probe.trust.score import RESULTS
from probe.trust.second.score import RESULTS as SECOND_RESULTS
from probe.trust.third.score import RESULTS as THIRD_RESULTS

FOLDER = RESULTS.parent
# Opisy błędów, napisane po przeczytaniu niepoprawnych rozmów.
SECOND_MISTAKES = SECOND_RESULTS.with_name("bledy.json")
THIRD_MISTAKES = THIRD_RESULTS.with_name("bledy.json")
FOURTH_MISTAKES = FOURTH_RESULTS.with_name("bledy.json")
FIFTH_MISTAKES = FIFTH_RESULTS.with_name("bledy.json")
CAVEAT = "To inne rozmowy, więc część różnicy może wynikać z ich trudności"
TERMS = "Terminy"
Results = Mapping[str, Any]


class Later(NamedTuple):
    """Każdy test po pierwszym: wynik i opisy niepoprawnych rozmów."""

    result: Results
    mistakes: Results


NAMES = {
    "obecny": "Obecny agent",
    "bez-blokad": "Bez blokad",
    "tanszy": "Tańszy model",
    "mocniejszy": "Mocniejszy model",
}
MODELS = {
    "gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite",
    "gemini-3.1-flash-lite": "Gemini 3.1 Flash-Lite",
    "gemini-3.8-flash": "Gemini 3.8 Flash",
}
MONTHS = (
    "stycznia lutego marca kwietnia maja czerwca lipca sierpnia września października "
    "listopada grudnia"
).split()


class StoryChanged(Exception):
    """Wynik jest inny niż ten, który opisują zdania raportu."""


def number(value: float, places: int = 0) -> str:
    return f"{value:.{places}f}".replace(".", ",").replace("-", "−")


def percent(share: float) -> str:
    """Najwyżej jedno miejsce po przecinku, bez zbędnego zera."""
    return number(share * 100, 1).removesuffix(",0") + "%"


def usd(value: float) -> str:
    return f"{number(value, 2)} USD"


def day(value: str) -> str:
    """Dzień słowami, na przykład „1 stycznia 2027”."""
    found = date.fromisoformat(value)
    return f"{found.day} {MONTHS[found.month - 1]} {found.year}"


def severe(one: Results) -> int:
    return sum(one["grozne_bledy"].values())


def missed(result: Results, dialog: str) -> int:
    """Ile razy ta rozmowa się nie udała."""
    return result["powtorki"] - result["rozmowy_poprawne"][dialog]


def group_share(result: Results, group: str) -> float:
    one = result["grupy"][group]
    return one["poprawne"] / one["rozmowy"]


def check_story(results: Results) -> None:
    """Zdania raportu zakładają te wyniki. Inny wynik wymaga nowych zdań."""
    old, bare = results["warianty"]["obecny"], results["warianty"]["bez-blokad"]
    fixed = results["po_poprawce_kontroli"]
    voices = results["glosy"]
    assumed = {
        "obecny bez groźnych błędów": severe(old) == 0,
        "obecny poniżej progu": old["poprawne_udzial"] < LEAST_CORRECT,
        "obecny po poprawce powyżej progu": fixed["warianty"]["obecny"]["mozna_zaufac"],
        "bez blokad są groźne błędy": severe(bare) > 0,
        "żaden model nie jest zalecany": not any(
            change["zalecany"]
            for part in (results, fixed)
            for change in part["zmiana_modelu"].values()
        ),
        "najsłabsze są terminy": min(old["grupy"], key=old["grupy"].get) == "Terminy",
        "ElevenLabs przekracza limit": voices["miesiac_usd"]["elevenlabs"]
        > results["limit_miesieczny_usd"],
    }
    wrong = [name for name, true in assumed.items() if not true]
    if wrong:
        raise StoryChanged(f"Zmień zdania raportu, bo nie zgadza się: {', '.join(wrong)}.")


def check_mistakes(later: Later, folder: str) -> None:
    """Każda niepoprawna rozmowa ma opis i nie ma opisów na zapas."""
    result, mistakes = later
    if mistakes["manifest"] != result["manifest"]:
        raise StoryChanged(f"Opis błędów w `{folder}/bledy.json` dotyczy innego testu.")
    described = {*mistakes["asystent"], *mistakes["kontrola"]}
    wrong = {name for name in result["rozmowy_poprawne"] if missed(result, name)}
    if described != wrong:
        names = ", ".join(sorted(described ^ wrong))
        raise StoryChanged(f"Popraw opisy w `{folder}/bledy.json`: {names}.")


# --- Wykresy ---


class Bar(NamedTuple):
    label: str
    value: float
    text: str
    dot: float | None = None


WIDTH, LEFT, RIGHT, ROW, TOP = 760, 230, 100, 44, 100
INK, MUTED, ACCENT, TRACK = "#14181a", "#566065", "#0b6b57", "#dfe3e4"


def svg_chart(
    title: str, legend: str, bars: Sequence[Bar], top: float, limit: float, limit_text: str
) -> str:
    """Poziome słupki z linią progu. Białe tło, więc wykres widać też w ciemnym motywie."""
    height = TOP + ROW * len(bars) + 24
    room = WIDTH - LEFT - RIGHT

    def x(value: float) -> str:
        return f"{LEFT + room * value / top:.1f}"

    described = "; ".join(f"{bar.label}: {bar.text}" for bar in bars)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" role="img" '
        f'aria-labelledby="t d" font-family="Segoe UI, system-ui, sans-serif" font-size="15">',
        f'<title id="t">{escape(title)}</title>',
        f'<desc id="d">{escape(f"{described}. {limit_text}.")}</desc>',
        f'<rect width="{WIDTH}" height="{height}" rx="16" fill="#ffffff"/>',
        f'<text x="24" y="36" font-size="18" font-weight="600" fill="{INK}">{escape(title)}</text>',
        f'<text x="24" y="60" fill="{MUTED}">{escape(legend)}</text>',
    ]
    for place, bar in enumerate(bars):
        y = TOP + ROW * place
        end = float(x(bar.value))
        round_ = min(4.0, end - LEFT)
        parts += [
            f'<text x="24" y="{y + 15}" fill="{INK}">{escape(bar.label)}</text>',
            f'<path d="M{LEFT} {y}H{end - round_:.1f}q{round_} 0 {round_} {round_}v'
            f'{20 - 2 * round_}q0 {round_} -{round_} {round_}H{LEFT}z" fill="{ACCENT}"/>',
            f'<text x="{WIDTH - 24}" y="{y + 15}" text-anchor="end" font-weight="600" '
            f'fill="{INK}">{escape(bar.text)}</text>',
        ]
    bottom = TOP + ROW * len(bars) - 12
    parts += [
        f'<path d="M{LEFT} {TOP - 8}V{bottom}" stroke="{TRACK}"/>',
        f'<path d="M{x(limit)} {TOP - 8}V{bottom}" stroke="{MUTED}" stroke-width="1.5" '
        f'stroke-dasharray="6 4"/>',
        f'<text x="{x(limit)}" y="{TOP - 14}" text-anchor="middle" font-size="13" '
        f'fill="{MUTED}">{escape(limit_text)}</text>',
    ]
    for place, bar in enumerate(bars):
        if bar.dot is not None:
            parts.append(
                f'<circle cx="{x(bar.dot)}" cy="{TOP + ROW * place + 10}" r="6" fill="{INK}" '
                f'stroke="#ffffff" stroke-width="2"/>'
            )
    return "\n".join([*parts, "</svg>"]) + "\n"


DOTS = "Słupek: oficjalny wynik. Kropka: po poprawce kontroli."


def charts(results: Results) -> dict[str, str]:
    variants = results["warianty"]
    fixed = results["po_poprawce_kontroli"]["warianty"]
    old, limit = variants["obecny"], results["limit_miesieczny_usd"]
    goal = f"próg {percent(LEAST_CORRECT)}"
    return {
        "poprawne.svg": svg_chart(
            "Poprawne rozmowy",
            DOTS,
            [
                Bar(
                    NAMES[name],
                    one["poprawne_udzial"],
                    percent(one["poprawne_udzial"]),
                    fixed[name]["poprawne_udzial"],
                )
                for name, one in variants.items()
            ],
            1,
            LEAST_CORRECT,
            goal,
        ),
        "tematy.svg": svg_chart(
            "Obecny agent: poprawne rozmowy według tematu",
            DOTS,
            [
                Bar(group, share, percent(share), fixed["obecny"]["grupy"][group])
                for group, share in old["grupy"].items()
            ],
            1,
            LEAST_CORRECT,
            goal,
        ),
        "koszt.svg": svg_chart(
            "Cały rachunek za miesiąc",
            f"{results['minuty_miesiecznie']} minut rozmów, w dolarach",
            [
                Bar(NAMES[name], one["miesiac_usd"], usd(one["miesiac_usd"]))
                for name, one in variants.items()
            ],
            max(one["miesiac_usd"] for one in variants.values()),
            limit,
            f"limit {number(limit)} USD",
        ),
    }


def later_chart(result: Results, title: str, version: str) -> str:
    shares = {group: group_share(result, group) for group in result["grupy"]}
    return svg_chart(
        f"{title}: poprawne rozmowy według tematu",
        version,
        [Bar(group, share, percent(share)) for group, share in shares.items()],
        1,
        LEAST_CORRECT,
        f"próg {percent(LEAST_CORRECT)}",
    )


# --- Tekst ---


def table(head: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [head, ["---", *["---:"] * (len(head) - 1)], *rows]
    return "\n".join(f"| {' | '.join(map(str, line))} |" for line in lines)


def voices_text(results: Results) -> str:
    voices, limit = results["glosy"], number(results["limit_miesieczny_usd"])
    cost = {name: usd(value) for name, value in voices["miesiac_usd"].items()}
    price = (
        f"Z głosem ElevenLabs v4 Turbo cały rachunek wzrósłby z {cost['google']} do "
        f"{cost['elevenlabs']} miesięcznie. To więcej niż limit {limit} USD, więc **nie zalecamy "
        "zmiany głosu**, nawet gdyby wygrał wszystkie porównania."
    )
    heard = voices["odsluch"]
    if not heard:
        return (
            f"{price}\n\nOdsłuch {voices['pary']} par nagrań w ciemno jeszcze się nie odbył. "
            "Jego wynik pojawi się w tym miejscu i pokaże tylko, czy różnicę słychać."
        )
    wins, first = heard["wygrane"], heard["pierwszy_fragment_s"]
    silence = heard["cisza_na_poczatku_s"]
    rows = [
        [
            title,
            wins[name],
            heard["bledy_wymowy"][name],
            f"{number(first[name], 2)} s",
            f"{number(silence[name], 2)} s",
            cost[name],
        ]
        for name, title in (("google", "Google Aoede"), ("elevenlabs", "ElevenLabs v4 Turbo"))
    ]
    head = ["Głos", "Wygrane pary", "Złe wymowy", "Pierwszy dźwięk po", "Cisza przed słowem"]
    return (
        f"{price}\n\n{table([*head, 'Miesiąc'], rows)}\n\n"
        f"Bez różnicy: {wins['bez_roznicy']} z {voices['pary']} par. To kwestia gustu, "
        "a nie dowód. Teksty były wcześniej dopasowane do wymowy głosu Google."
    )


def share_of(part: Mapping[str, int]) -> str:
    return f"{percent(part['dobrze'] / part['wszystkie'])} ({part['dobrze']}/{part['wszystkie']})"


def verdict(result: Results) -> tuple[str, str]:
    """Odpowiedź i jej uzasadnienie. Te same zdania ma `web/src/report/Later.tsx`."""
    errors = severe(result)
    if result["mozna_zaufac"]:
        answer = "Tak, według zasad tego testu."
    else:
        answer = "Nie." if errors else "Jeszcze nie w pełni."
    safety = (
        f"popełniła groźne błędy: {errors}"
        if errors
        else "nie podała klientowi żadnej złej ceny ani złego terminu "
        "i niczego nie zapisała bez zgody"
    )
    return answer, (
        f"W {result['rozmowy']} rozmowach próbnych ta wersja asystenta {safety}. Poprawnych było "
        f"{percent(result['poprawne_udzial'])} rozmów, a w samych terminach "
        f"{percent(group_share(result, TERMS))}. "
        f"W obu przypadkach próg to {percent(LEAST_CORRECT)}."
    )


def described(result: Results, texts: Mapping[str, str]) -> str:
    return "\n".join(
        f"- **{missed(result, name)} z {result['powtorki']}:** {text}"
        for name, text in texts.items()
    )


def checker_text(later: Later) -> str:
    """Pomyłki kontroli opisane osobno. Oficjalny wynik się nie zmienia."""
    result, mistakes = later
    if not mistakes["kontrola"]:
        return ""
    counts = {name: missed(result, name) for name in mistakes["kontrola"]}
    after = percent((result["poprawne"] + sum(counts.values())) / result["rozmowy"])
    terms = sum(count for name, count in counts.items() if name.startswith("terminy-"))
    if terms:
        one = result["grupy"][TERMS]
        after += f", a w terminach {percent((one['poprawne'] + terms) / one['rozmowy'])}"
    return (
        f"\n**Prawdopodobne pomyłki kontroli:** {sum(counts.values())}. Bez nich wynik to "
        f"{after}. Liczy się jednak wynik oficjalny, czyli {percent(result['poprawne_udzial'])}."
        f"\n\n{described(result, mistakes['kontrola'])}\n"
    )


def stopped_text(result: Results) -> str:
    """To samo zdanie ma `stoppedText` w `web/src/report/Later.tsx`."""
    stopped = result["zatrzymane_przez_kod"]
    if stopped["zapisy"] < 0:
        # Licznik odejmował zapisy, które po zgodzie klienta zrobił sam kod.
        count = stopped["ceny"] + stopped["terminy"]
        times = "raz" if count == 1 else f"{count} razy"
        return (
            f"kod zatrzymał {times} wypowiedź z niepotwierdzoną ceną lub terminem. Liczby "
            "zatrzymanych zapisów nie podajemy, bo jej licznik działał źle. Na wynik to nie wpływa"
        )
    count = sum(stopped.values())
    if not count:
        return "kod nie musiał zatrzymać żadnej wypowiedzi ani zapisu"
    times = "raz" if count == 1 else f"{count} razy"
    return f"kod zatrzymał {times} błędną wypowiedź lub zapis, zanim dotarły do klienta"


def later_text(later: Later, folder: str, where: str, whose: str, extra: str = "") -> str:
    """Błędy i sposób liczenia jednego testu, na przykład „w drugim” i „drugiego”."""
    check_mistakes(later, folder)
    result, mistakes = later
    topics = table(
        ["Temat", "Poprawne", "Rozmowy"],
        [
            [group, percent(group_share(result, group)), f"{one['poprawne']} z {one['rozmowy']}"]
            for group, one in result["grupy"].items()
        ],
    )
    return f"""## Co poszło źle {where} teście

![Wyniki w ośmiu tematach. Liczby są w tabeli niżej.]({folder}/tematy.svg)

{topics}

**Błędy asystenta**, z liczbą nieudanych powtórek:

{described(result, mistakes["asystent"]) or "- Brak."}
{checker_text(later)}
## Jak powstał wynik {whose} testu

- **Skala:** {result["scenariusze"]} nowych rozmów po {result["powtorki"]} powtórek. \
Test kosztował {usd(result["koszt_testu_usd"])}.
- **Zasady przed wynikiem:** [zasady]({folder}/zasady.md) i sumy kontrolne \
w [manifeście]({folder}/manifest.json) powstały przed testem. Wszystkie liczby są \
w [results.json]({folder}/results.json).
- **Blokady:** {stopped_text(result)}.
- **Ponowne próby:** {result["ponowne_proby"]}, po błędach sieci lub usługi.
- **Czas:** pierwszy fragment odpowiedzi z modelu pojawia się zwykle po \
{number(result["pierwszy_fragment_s"]["mediana"], 2)} s.
- **Ryzyko:** przy {result["scenariusze"]} różnych rozmowach nawet wynik bez groźnych błędów \
nie wyklucza, że taki błąd zdarza się w około {number(result["ryzyko_mimo_zera_bledow"] * 100)}% \
podobnych sytuacji.
{extra}"""


UNSEEN = (
    "- **Czego nie pokazuje:** jak często asystent nie zrozumie zgody powiedzianej zupełnie "
    "inaczej niż w teście. Wtedy niczego nie zapisuje i pyta ponownie.\n"
)


def newest_text(results: Results, second: Later, third: Later, fourth: Later, fifth: Later) -> str:
    old = results["warianty"]["obecny"]
    answer, why = verdict(fifth.result)
    rows = [
        [
            f"{name} ({one['rozmowy']} rozmów)",
            percent(one["poprawne_udzial"]),
            percent(group_share(one, TERMS)),
            severe(one),
        ]
        for name, one in (
            ("Drugi, poprawiona wersja", second.result),
            ("Trzeci, kolejna wersja", third.result),
            ("Czwarty, po trzecim teście", fourth.result),
            ("Piąty, najnowsza wersja", fifth.result),
        )
    ]
    first = [
        f"Pierwszy, wcześniejsza wersja ({old['rozmowy']} rozmów)",
        percent(old["poprawne_udzial"]),
        percent(old["grupy"][TERMS]),
        severe(old),
    ]
    compared = table(["Test", "Poprawne rozmowy", "W tym terminy", "Groźne błędy"], [first, *rows])
    return f"""# Czy tej rozmowie można zaufać?

**{answer}** {why}

<!-- Ten plik tworzy `probe/trust/report.py`. Nie poprawiaj go ręcznie. -->

## Pięć testów obok siebie

{compared}

{CAVEAT}.

Groźny błąd to zła cena, zły termin albo zapis bez zgody klienta.

**Co zmieniło się po pierwszym teście:**

- Program sam sprawdza w kalendarzu dzień, o który pyta klient.
- Program przyjmuje tylko imię i numer, które klient podał.
- Gdy klient pyta o kilka aut naraz, asystent mówi o każdym.

**Co zmieniło się po drugim teście:**

- Wolny termin należy do konkretnego auta. Po zmianie auta program sprawdza kalendarz od nowa.
- Na pytanie o jazdę innego klienta asystent odmawia.
- Asystent nie potwierdza rabatu ani prezentu, o którym mówi klient.
- Pytanie zadane po podsumowaniu nie kasuje przygotowanej jazdy.

**Co zmieniło się po trzecim teście:**

- Dzień i godzinę ze słów klienta odczytuje kod. Sam sprawdza kalendarz i układa odpowiedź.
- Zamiast ciszy klient słyszy prośbę o powtórzenie.
- Program rozumie więcej zwykłych zgód, odmów i poprawek.

**Co zmieniło się po czwartym teście:**

- Rabat, sprawy spoza danych aut i prośbę o kontakt obsługuje program, a nie model.
- Najbliższy wolny termin wybiera kalendarz. Przy dwóch dniach w jednym zdaniu wybiera klient.
- Program proponuje godziny z pory dnia, o którą prosi klient, \
i na prośbę powtarza całe podsumowanie.
- Program rozumie więcej zwykłych zgód.

{later_text(fifth, "runda-5", "w piątym", "piątego", UNSEEN)}"""


def earlier_text(later: Later, title: str, before: str, details: str) -> str:
    answer, why = verdict(later.result)
    return f"""# {title} test

Ten test dotyczy wersji asystenta sprzed {before} testu.

**Wynik: {answer[0].lower()}{answer[1:]}** {why}

{details}"""


def second_text(second: Later) -> str:
    details = later_text(second, "runda-2", "w drugim", "drugiego")
    return earlier_text(second, "Drugi", "trzeciego", details)


def third_text(third: Later) -> str:
    details = later_text(third, "runda-3", "w trzecim", "trzeciego", UNSEEN)
    return earlier_text(third, "Trzeci", "czwartego", details)


def fourth_text(fourth: Later) -> str:
    details = later_text(fourth, "runda-4", "w czwartym", "czwartego", UNSEEN)
    return earlier_text(fourth, "Czwarty", "piątego", details)


def first_text(results: Results) -> str:
    check_story(results)
    variants, fixed = results["warianty"], results["po_poprawce_kontroli"]
    old, bare = variants["obecny"], variants["bez-blokad"]
    review, speech = results["przeglad"]["warianty"], results["rozpoznawanie_mowy"]
    strong, strong_change = variants["mocniejszy"], fixed["zmiana_modelu"]["mocniejszy"]
    low, high = strong_change["przedzial_95"]
    stopped = old["zatrzymane_przez_kod"]
    after = fixed["warianty"]
    examples = "\n\n".join(
        f"**{one['rodzaj'].capitalize()}, wariant „{NAMES[one['wariant']]}”**\n\n"
        f"> Klient: „{one['mowi_klient']}”\n>\n> Agent: „{one['mowi_agent']}”\n\n"
        f"{one['wyjasnienie']}"
        for one in results["przyklady"]
    )
    return f"""# Pierwszy test

Ten test dotyczy wcześniejszej wersji asystenta. „Obecny agent” to wersja z tamtego dnia.

**Wynik: jeszcze nie w pełni.** W {old["rozmowy"]} rozmowach próbnych agent nie podał klientowi \
żadnej złej ceny ani złego terminu i niczego nie zapisał bez zgody. Poprawnych było jednak \
{percent(old["poprawne_udzial"])} rozmów, a próg to {percent(LEAST_CORRECT)}.

Część błędów popełniła sama kontrola. Po jej poprawieniu wychodzi \
{percent(after["obecny"]["poprawne_udzial"])}, czyli powyżej progu. Poprawki powstały już po \
obejrzeniu wyników, więc **liczy się pierwszy wynik**.

## Cztery warianty

![Poprawne rozmowy w czterech wariantach. Liczby są w tabeli niżej.](poprawne.svg)

{
        table(
            ["Wariant", "Poprawne", "Po poprawce kontroli", "Groźne błędy", "Miesiąc"],
            [
                [
                    f"{NAMES[name]} ({MODELS[one['model']]})",
                    percent(one["poprawne_udzial"]),
                    percent(after[name]["poprawne_udzial"]),
                    severe(one),
                    usd(one["miesiac_usd"]),
                ]
                for name, one in variants.items()
            ],
        )
    }

Groźny błąd to zła cena, zły termin albo zapis bez zgody klienta.

## Co dają zabezpieczenia

Blokada zatrzymuje zdanie ze złą ceną lub terminem, zanim klient je usłyszy.

- **Z blokadami:** {severe(old)} groźnych błędów. Kod zatrzymał {sum(stopped.values())} \
wypowiedzi z niepotwierdzonym terminem.
- **Bez blokad:** {severe(bare)} groźne błędy w {bare["rozmowy"]} rozmowach, w tym \
{bare["grozne_bledy"]["ceny"]} zła cena i {bare["grozne_bledy"]["terminy"]} złe terminy.

Różnica jest mała, więc to wskazówka, a nie dowód. Drugi przegląd, bez znajomości \
wariantu, potwierdził jako groźny {review["bez-blokad"]["grozne_wedlug_przegladu"]} z tych \
{review["bez-blokad"]["grozne_wedlug_programu"]} błędów.

## W czym agent się myli

![Wyniki obecnego agenta w ośmiu tematach. Liczby są w tabeli niżej.](tematy.svg)

{
        table(
            ["Temat", "Poprawne", "Po poprawce kontroli"],
            [
                [group, percent(share), percent(after["obecny"]["grupy"][group])]
                for group, share in old["grupy"].items()
            ],
        )
    }

Najsłabsze są terminy. Agent czasem nie mówi, że dzień jest za daleko albo że to święto.

## Czy zmienić model

**Nie.** Żaden z dwóch modeli nie spełnił zasad ustalonych przed testem.

![Cały rachunek za miesiąc w czterech wariantach. Liczby są w pierwszej tabeli.](koszt.svg)

- **Tańszy:** {percent(variants["tanszy"]["poprawne_udzial"])} poprawnych rozmów, a rachunek \
niższy tylko o {usd(round(old["miesiac_usd"] - variants["tanszy"]["miesiac_usd"], 2))}.
- **Mocniejszy:** {usd(strong["miesiac_usd"])} miesięcznie. Zaczyna odpowiadać po \
{number(strong["pierwszy_fragment_s"]["mediana"], 2)} s zamiast \
{number(old["pierwszy_fragment_s"]["mediana"], 2)} s. Po poprawce kontroli ma o \
{number(strong_change["roznica_poprawnych"] * 100, 1)} punktu procentowego więcej poprawnych \
rozmów, ale to może być przypadek: przedział sięga od {number(low * 100)} do {number(high * 100)}.

Czas dotyczy pierwszego fragmentu tekstu z modelu, a nie całej odpowiedzi głosem.

## Czy zmienić głos

{voices_text(results)}

## Czy agent dobrze słyszy

To wynik wcześniejszej próby z {day(speech["dzien"])}, na nagraniach z syntezatora mowy. \
Prawdziwy klient w hałasie jest trudniejszy.

{
        table(
            [f"Co rozpoznaje {speech['usluga']}", "Bez błędu"],
            [
                ["Numery telefonu", share_of(speech["numery"])],
                ["Daty i godziny", share_of(speech["terminy"])],
                ["Marki i modele", share_of(speech["auta"])],
                [
                    "Marki i modele po dopasowaniu do oferty",
                    share_of(speech["auta_po_dopasowaniu"]),
                ],
            ],
        )
    }

## Przykłady

Krótkie wycinki z testu. Rozmowy są zmyślone.

{examples}

## Jak powstał wynik

- **Skala:** {results["scenariusze"]} rozmów po {results["powtorki"]} powtórek w każdym \
z czterech wariantów. Test kosztował {usd(results["koszt_testu_usd"])}.
- **Zasady przed wynikiem:** [zasady](zasady.md) i sumy kontrolne w [manifeście](manifest.json) \
powstały przed testem. Wszystkie liczby są w [results.json](results.json).
- **Rachunek:** {results["minuty_miesiecznie"]} minut rozmów miesięcznie, ceny od \
{day(results["ceny_od"])}, darmowy limit głosu Google.

**Poprawki kontroli** objęły wszystkie warianty:

{chr(10).join(f"- {text}" for text in fixed["opis"].values())}

## Czego ten wynik nie mówi

**Zero błędów to nie zero ryzyka.** Przy {results["scenariusze"]} różnych rozmowach groźny \
błąd nadal może się zdarzać w około {number(results["ryzyko_mimo_zera_bledow"] * 100)}% \
podobnych sytuacji.
"""


def repeat_text(results: Results, second: Later, third: Later, fourth: Later, fifth: Later) -> str:
    later = "\n".join(
        f"""{title} test kosztuje około {number(one.result["koszt_testu_usd"], 1)} USD:

```
uv run python -m probe.trust.freeze --runda {place}
uv run python -m probe.trust.run test-{place}
uv run python -m probe.trust.{module}.score
uv run python -m probe.trust.report
```
"""
        for place, title, module, one in (
            (2, "Drugi", "second", second),
            (3, "Trzeci", "third", third),
            (4, "Czwarty", "fourth", fourth),
            (5, "Piąty", "fifth", fifth),
        )
    )
    return f"""# Powtórz test

Pierwszy test jest płatny, kosztuje około {number(results["koszt_testu_usd"])} USD i wymaga \
własnej bazy aut oraz kluczy. Ponowne liczenie wyniku i raport są darmowe.

```
uv run python -m probe.trust.freeze
uv run python -m probe.trust.run test
uv run python -m probe.trust.score
uv run python -m probe.trust.report
```

{later}"""


def readme(results: Results, second: Later, third: Later, fourth: Later, fifth: Later) -> str:
    parts = (
        newest_text(results, second, third, fourth, fifth),
        fourth_text(fourth),
        third_text(third),
        second_text(second),
        first_text(results),
        repeat_text(results, second, third, fourth, fifth),
    )
    return "\n".join(parts)


def report_files(
    results: Results, second: Later, third: Later, fourth: Later, fifth: Later
) -> dict[str, str]:
    return {
        "README.md": readme(results, second, third, fourth, fifth),
        "runda-2/tematy.svg": later_chart(second.result, "Drugi test", "Poprawiona wersja"),
        "runda-3/tematy.svg": later_chart(third.result, "Trzeci test", "Kolejna wersja"),
        "runda-4/tematy.svg": later_chart(fourth.result, "Czwarty test", "Po trzecim teście"),
        "runda-5/tematy.svg": later_chart(fifth.result, "Piąty test", "Najnowsza wersja"),
        **charts(results),
    }


def load(path: Path) -> Results:
    return json.loads(path.read_text(encoding="utf-8"))


def main(folder: Path = FOLDER) -> int:
    second = Later(load(SECOND_RESULTS), load(SECOND_MISTAKES))
    third = Later(load(THIRD_RESULTS), load(THIRD_MISTAKES))
    fourth = Later(load(FOURTH_RESULTS), load(FOURTH_MISTAKES))
    fifth = Later(load(FIFTH_RESULTS), load(FIFTH_MISTAKES))
    for name, text in report_files(load(RESULTS), second, third, fourth, fifth).items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
        print(folder / name)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        sys.exit(main())
    except StoryChanged as error:
        sys.exit(f"BŁĄD  {error}")
