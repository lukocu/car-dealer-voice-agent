import copy
import re
from xml.etree import ElementTree

import pytest

from probe.trust.fifth.score import RESULTS as FIFTH_RESULTS
from probe.trust.fourth.score import RESULTS as FOURTH_RESULTS
from probe.trust.report import (
    CAVEAT,
    FIFTH_MISTAKES,
    FOLDER,
    FOURTH_MISTAKES,
    NAMES,
    SECOND_MISTAKES,
    THIRD_MISTAKES,
    Later,
    StoryChanged,
    day,
    load,
    number,
    percent,
    readme,
    report_files,
    stopped_text,
    usd,
    verdict,
)
from probe.trust.score import RESULTS
from probe.trust.second.score import RESULTS as SECOND_RESULTS
from probe.trust.third.score import RESULTS as THIRD_RESULTS

SAVED = load(RESULTS)
SECOND = Later(load(SECOND_RESULTS), load(SECOND_MISTAKES))
THIRD = Later(load(THIRD_RESULTS), load(THIRD_MISTAKES))
FOURTH = Later(load(FOURTH_RESULTS), load(FOURTH_MISTAKES))
FIFTH = Later(load(FIFTH_RESULTS), load(FIFTH_MISTAKES))


@pytest.fixture
def results():
    return copy.deepcopy(SAVED)


@pytest.fixture
def second():
    return copy.deepcopy(SECOND)


@pytest.fixture
def third():
    return copy.deepcopy(THIRD)


@pytest.fixture
def fourth():
    return copy.deepcopy(FOURTH)


@pytest.fixture
def fifth():
    return copy.deepcopy(FIFTH)


def test_numbers_are_written_in_polish():
    assert [percent(0.875), percent(0.74), percent(1), percent(0)] == ["87,5%", "74%", "100%", "0%"]
    assert (usd(8.91), number(-1.2, 1), day("2027-01-01")) == (
        "8,91 USD",
        "−1,2",
        "1 stycznia 2027",
    )


def test_saved_files_match_the_results(results, second, third, fourth, fifth):
    for name, text in report_files(results, second, third, fourth, fifth).items():
        assert (FOLDER / name).read_text(encoding="utf-8") == text, name


def test_every_variant_has_its_own_numbers(results, second, third, fourth, fifth):
    text = readme(results, second, third, fourth, fifth)
    fixed = results["po_poprawce_kontroli"]["warianty"]

    for name, one in results["warianty"].items():
        line = next(line for line in text.splitlines() if line.startswith(f"| {NAMES[name]} ("))
        assert [cell.strip() for cell in line.split("|")[2:6]] == [
            percent(one["poprawne_udzial"]),
            percent(fixed[name]["poprawne_udzial"]),
            str(sum(one["grozne_bledy"].values())),
            usd(one["miesiac_usd"]),
        ]


def test_newest_verdict_comes_first_and_earlier_tests_stay_below(
    results, second, third, fourth, fifth
):
    text = readme(results, second, third, fourth, fifth)
    new, rest = text.split("\n# Czwarty test\n")
    fourth_part, rest = rest.split("\n# Trzeci test\n")
    third_part, rest = rest.split("\n# Drugi test\n")
    middle, first = rest.split("\n# Pierwszy test\n")
    top = new.split("\n## ")[0]

    assert "**Tak, według zasad tego testu.**" in top and "95,6%" in top and "95%" in top
    fourth_top = fourth_part.split("\n## ")[0]
    assert "**Wynik: jeszcze nie w pełni.**" in fourth_top
    assert "89,8%" in fourth_top and "92%" in fourth_top
    third_top = third_part.split("\n## ")[0]
    assert "**Wynik: jeszcze nie w pełni.**" in third_top
    assert "93,8%" in third_top and "80%" in third_top
    assert f"{CAVEAT}." in new
    middle_top = middle.split("\n## ")[0]
    assert "**Wynik: jeszcze nie w pełni.**" in middle_top
    assert "87,1%" in middle_top and "62%" in middle_top
    first_top = first.split("\n## ")[0]
    assert "87,5%" in first_top and "93,5%" in first_top and "po obejrzeniu wyników" in first_top
    for title in ("Cztery warianty", "Czy zmienić model", "Czy zmienić głos", "Przykłady"):
        assert f"\n## {title}\n" in first


def test_five_tests_stand_side_by_side(results, second, third, fourth, fifth):
    part = (
        readme(results, second, third, fourth, fifth)
        .split("## Pięć testów obok siebie")[1]
        .split("\n## ")[0]
    )

    rows = [line.split(" | ")[1:] for line in part.splitlines() if "rozmów) |" in line]

    assert rows == [
        ["87,5%", "48%", "0 |"],
        ["87,1%", "62%", "0 |"],
        ["93,8%", "80%", "0 |"],
        ["89,8%", "92%", "0 |"],
        ["95,6%", "95%", "0 |"],
    ]


def test_verdict_below_the_threshold(results, second, third, fourth, fifth):
    fifth.result.update(mozna_zaufac=False, poprawne=242, poprawne_udzial=0.88)
    fifth.result["grupy"]["Terminy"]["poprawne"] = 89

    answer, why = verdict(fifth.result)

    assert answer == "Jeszcze nie w pełni."
    assert "88% rozmów" in why and "terminach 89%" in why and "nie podała" in why
    assert (
        f"\n**{answer}** {why}\n" in readme(results, second, third, fourth, fifth).split("\n## ")[0]
    )


def test_verdict_names_severe_errors(third):
    third.result["grozne_bledy"]["terminy"] = 2

    answer, why = verdict(third.result)

    assert answer == "Nie."
    assert "groźne błędy: 2." in why and "nie podała" not in why


def test_checker_mistakes_do_not_change_the_official_result(results, second, third, fourth, fifth):
    text = readme(results, second, third, fourth, fifth)
    assert "Bez nich wynik to 88,4%. Liczy się jednak wynik oficjalny, czyli 87,1%." in text
    assert (
        "Bez nich wynik to 99,1%, a w terminach 100%. "
        "Liczy się jednak wynik oficjalny, czyli 93,8%." in text
    )
    assert (
        "Bez nich wynik to 92,4%, a w terminach 94%. "
        "Liczy się jednak wynik oficjalny, czyli 89,8%." in text
    )

    for one in (second, third, fourth, fifth):
        one.mistakes["asystent"].update(one.mistakes["kontrola"])
        one.mistakes["kontrola"].clear()
    assert "pomyłki kontroli:" not in readme(results, second, third, fourth, fifth)


def test_stopped_sentences_are_counted_only_when_there_were_any(
    results, second, third, fourth, fifth
):
    assert "kod nie musiał zatrzymać" in readme(results, second, third, fourth, fifth)

    third.result["zatrzymane_przez_kod"]["terminy"] = 4
    text = readme(results, second, third, fourth, fifth)
    assert "kod zatrzymał 4 razy" in text and "kod nie musiał" not in text
    assert stopped_text(fifth.result).startswith("kod zatrzymał raz błędną")


def test_broken_counter_of_saves_is_named_instead_of_a_negative_number(fourth):
    assert fourth.result["zatrzymane_przez_kod"]["zapisy"] < 0

    text = stopped_text(fourth.result)

    assert text.startswith("kod zatrzymał raz wypowiedź") and "licznik działał źle" in text
    assert not re.search(r"[-−]\d", text)


def forget_dialog(later):
    later.mistakes["asystent"].popitem()


def describe_good_dialog(later):
    good = next(name for name, count in later.result["rozmowy_poprawne"].items() if count == 5)
    later.mistakes["asystent"][good] = "Opis bez błędu."


def other_test(later):
    later.result["manifest"] = "inny"


@pytest.mark.parametrize("place", [2, 3, 4, 5])
@pytest.mark.parametrize("spoil", [forget_dialog, describe_good_dialog, other_test])
def test_report_stops_when_mistakes_do_not_fit_the_test(
    results, second, third, fourth, fifth, spoil, place
):
    spoil({2: second, 3: third, 4: fourth, 5: fifth}[place])

    with pytest.raises(StoryChanged, match=f"runda-{place}/"):
        readme(results, second, third, fourth, fifth)


def test_report_leaves_out_unwanted_notes(results, second, third, fourth, fifth):
    text = readme(results, second, third, fourth, fifth)

    # Kto przygotował i sprawdził test, nie jest częścią raportu.
    assert not re.search(r"Rozmowy były pisane|Scenariusze napisał|\bAI\b", text)


def spoil_errors(results):
    results["warianty"]["obecny"]["grozne_bledy"]["ceny"] = 1


def spoil_voice(results):
    results["glosy"]["miesiac_usd"]["elevenlabs"] = 9.0


@pytest.mark.parametrize("spoil", [spoil_errors, spoil_voice])
def test_report_stops_when_words_do_not_fit_the_results(
    results, second, third, fourth, fifth, spoil
):
    spoil(results)

    with pytest.raises(StoryChanged):
        readme(results, second, third, fourth, fifth)


def test_listening_result_replaces_the_placeholder(results, second, third, fourth, fifth):
    results["glosy"]["odsluch"] = None
    assert "jeszcze się nie odbył" in readme(results, second, third, fourth, fifth)

    results["glosy"]["odsluch"] = {
        "wygrane": {"google": 6, "elevenlabs": 11, "bez_roznicy": 3},
        "bledy_wymowy": {"google": 1, "elevenlabs": 2},
        "pierwszy_fragment_s": {"google": 0.12, "elevenlabs": 0.34},
        "cisza_na_poczatku_s": {"google": 0.35, "elevenlabs": 0.05},
    }
    text = readme(results, second, third, fourth, fifth)
    assert "jeszcze się nie odbył" not in text
    assert "| ElevenLabs v4 Turbo | 11 | 2 | 0,34 s | 0,05 s | 22,27 USD |" in text
    assert "Bez różnicy: 3 z 20 par" in text


def test_charts_have_a_description_with_every_value(results, second, third, fourth, fifth):
    every = report_files(results, second, third, fourth, fifth)
    files = {name: text for name, text in every.items() if name.endswith(".svg")}
    space = "{http://www.w3.org/2000/svg}"

    assert set(files) == {
        "poprawne.svg",
        "tematy.svg",
        "koszt.svg",
        "runda-2/tematy.svg",
        "runda-3/tematy.svg",
        "runda-4/tematy.svg",
        "runda-5/tematy.svg",
    }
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
    # Razem z folderami późniejszych testów.
    files = [path for path in FOLDER.rglob("*") if path.is_file()]
    assert {*names, "runda-2/zasady.md", "runda-4/bledy.json", "runda-5/bledy.json"} <= {
        path.relative_to(FOLDER).as_posix() for path in files
    }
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
