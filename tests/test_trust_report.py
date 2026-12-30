import copy
import json
import re
from xml.etree import ElementTree

import pytest

from probe.trust.report import (
    FOLDER,
    NAMES,
    StoryChanged,
    day,
    number,
    percent,
    readme,
    report_files,
    usd,
)
from probe.trust.score import RESULTS

SAVED = json.loads(RESULTS.read_text(encoding="utf-8"))


@pytest.fixture
def results():
    return copy.deepcopy(SAVED)


def test_numbers_are_written_in_polish():
    assert [percent(0.875), percent(0.74), percent(1), percent(0)] == ["87,5%", "74%", "100%", "0%"]
    assert (usd(8.91), number(-1.2, 1), day("2027-01-01")) == (
        "8,91 USD",
        "−1,2",
        "1 stycznia 2027",
    )


def test_saved_files_match_the_results(results):
    for name, text in report_files(results).items():
        assert (FOLDER / name).read_text(encoding="utf-8") == text, name


def test_every_variant_has_its_own_numbers(results):
    text = readme(results)
    fixed = results["po_poprawce_kontroli"]["warianty"]

    for name, one in results["warianty"].items():
        line = next(line for line in text.splitlines() if line.startswith(f"| {NAMES[name]} ("))
        assert [cell.strip() for cell in line.split("|")[2:6]] == [
            percent(one["poprawne_udzial"]),
            percent(fixed[name]["poprawne_udzial"]),
            str(sum(one["grozne_bledy"].values())),
            usd(one["miesiac_usd"]),
        ]


def test_verdict_and_unfavourable_result_come_first(results):
    top = readme(results).split("\n## ")[0]

    assert "Jeszcze nie w pełni" in top
    assert "87,5%" in top and "93,5%" in top and "po obejrzeniu wyników" in top


def spoil_errors(results):
    results["warianty"]["obecny"]["grozne_bledy"]["ceny"] = 1


def spoil_voice(results):
    results["glosy"]["miesiac_usd"]["elevenlabs"] = 9.0


@pytest.mark.parametrize("spoil", [spoil_errors, spoil_voice])
def test_report_stops_when_words_do_not_fit_the_results(results, spoil):
    spoil(results)

    with pytest.raises(StoryChanged):
        readme(results)


def test_listening_result_replaces_the_placeholder(results):
    results["glosy"]["odsluch"] = None
    assert "jeszcze się nie odbył" in readme(results)

    results["glosy"]["odsluch"] = {
        "wygrane": {"google": 6, "elevenlabs": 11, "bez_roznicy": 3},
        "bledy_wymowy": {"google": 1, "elevenlabs": 2},
        "pierwszy_fragment_s": {"google": 0.12, "elevenlabs": 0.34},
        "cisza_na_poczatku_s": {"google": 0.35, "elevenlabs": 0.05},
    }
    text = readme(results)
    assert "jeszcze się nie odbył" not in text
    assert "| ElevenLabs v4 Turbo | 11 | 2 | 0,34 s | 0,05 s | 22,27 USD |" in text
    assert "Bez różnicy: 3 z 20 par" in text


def test_charts_have_a_description_with_every_value(results):
    files = {name: text for name, text in report_files(results).items() if name.endswith(".svg")}
    space = "{http://www.w3.org/2000/svg}"

    assert set(files) == {"poprawne.svg", "tematy.svg", "koszt.svg"}
    for text in files.values():
        chart = ElementTree.fromstring(text)
        described = chart.find(f"{space}desc").text
        assert chart.find(f"{space}title").text and chart.get("role") == "img"
        assert len(chart.findall(f"{space}path")) >= 4
        assert re.search(r"próg 90%|limit 10 USD", described)
    for one in results["warianty"].values():
        assert usd(one["miesiac_usd"]) in files["koszt.svg"]


def test_published_files_have_no_private_data():
    names = ["README.md", "results.json", "review.json", "zasady.md", "manifest.json"]
    # Razem z folderem drugiego testu.
    files = [path for path in FOLDER.rglob("*") if path.is_file()]
    assert {*names, "runda-2/zasady.md"} <= {path.relative_to(FOLDER).as_posix() for path in files}
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"@|projects/|\d{3} \d{3} \d{3}|\b\d{9}\b|BEGIN|AIza", text), path.name
    assert {path.suffix for path in files} <= {".md", ".json", ".svg"}


def test_no_published_file_says_who_prepared_or_checked_the_test():
    unwanted = (
        r"(?<!odel )\bAI\b|model AI nie|człowiek|\"kto\"|Rozmowy (są|były) pisane"
        r"|(Scenariusze|Rozmowy) napisał|Oceniała"
    )
    for path in FOLDER.rglob("*"):
        if path.is_file():
            found = re.search(unwanted, path.read_text(encoding="utf-8"), re.IGNORECASE)
            assert not found, f"{path.relative_to(FOLDER)}: {found[0]}"
