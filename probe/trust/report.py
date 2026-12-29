"""Pisze raport na GitHub: `README.md` i wykresy. Nic nie kosztuje.

uv run python -m probe.trust.report

Wszystkie liczby pochodzą z `results.json`. Gdy wynik nie pasuje do słów raportu, program
przerywa, zamiast napisać nieprawdę.
"""

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from datetime import date
from html import escape
from pathlib import Path
from typing import Any, NamedTuple

from probe.trust.rules import LEAST_CORRECT
from probe.trust.score import RESULTS

FOLDER = RESULTS.parent
Results = Mapping[str, Any]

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
        f"Bez różnicy: {wins['bez_roznicy']} z {voices['pary']} par. Oceniała jedna osoba, "
        "więc to jej gust, a nie dowód. Teksty były wcześniej dopasowane do wymowy głosu Google."
    )


def share_of(part: Mapping[str, int]) -> str:
    return f"{percent(part['dobrze'] / part['wszystkie'])} ({part['dobrze']}/{part['wszystkie']})"


def readme(results: Results) -> str:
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
    return f"""# Czy tej rozmowie można zaufać?

**Jeszcze nie w pełni.** W {old["rozmowy"]} rozmowach próbnych agent nie podał klientowi \
żadnej złej ceny ani złego terminu i niczego nie zapisał bez zgody. Poprawnych było jednak \
{percent(old["poprawne_udzial"])} rozmów, a próg to {percent(LEAST_CORRECT)}.

Część błędów popełniła sama kontrola. Po jej poprawieniu wychodzi \
{percent(after["obecny"]["poprawne_udzial"])}, czyli powyżej progu. Poprawki powstały już po \
obejrzeniu wyników, więc **liczy się pierwszy wynik**, a rozstrzygnie nowy test.

<!-- Ten plik tworzy `probe/trust/report.py`. Nie poprawiaj go ręcznie. -->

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

Różnica jest mała, więc to wskazówka, a nie dowód. W przeglądzie bez znajomości wariantu AI \
uznało za groźny {review["bez-blokad"]["grozne_wedlug_przegladu"]} z tych \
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

- **Zero błędów to nie zero ryzyka.** Przy {results["scenariusze"]} różnych rozmowach groźny \
błąd nadal może się zdarzać w około {number(results["ryzyko_mimo_zera_bledow"] * 100)}% \
podobnych sytuacji.
- **Rozmowy były pisane.** Test nie sprawdza słuchu ani głosu.
- **Sprawdzało AI, a nie człowiek.** Scenariusze napisał agent AI, który pomagał budować \
asystenta. Próbkę rozmów też przejrzało AI.

## Powtórz test

Pełny test jest płatny, kosztuje około {number(results["koszt_testu_usd"])} USD i wymaga \
własnej bazy aut oraz kluczy. Ponowne liczenie wyniku i raport są darmowe.

```
uv run python -m probe.trust.freeze
uv run python -m probe.trust.run test
uv run python -m probe.trust.score
uv run python -m probe.trust.report
```
"""


def report_files(results: Results) -> dict[str, str]:
    return {"README.md": readme(results), **charts(results)}


def main(folder: Path = FOLDER) -> int:
    for name, text in report_files(json.loads(RESULTS.read_text(encoding="utf-8"))).items():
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
