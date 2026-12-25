import json
from collections import Counter
from pathlib import Path

import pytest

from probe.scoring import score
from voice_agent.services import OFFER_MODELS

SENTENCES = json.loads(
    (Path(__file__).parent.parent / "probe" / "sentences.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("sentence", SENTENCES, ids=lambda sentence: sentence["id"])
def test_spoken_sentence_matches_its_expected_value(sentence):
    assert score(sentence["category"], sentence["spoken"], sentence["expected"])


def test_sentence_set_is_complete():
    assert Counter(s["category"] for s in SENTENCES) == {"phone": 15, "date": 10, "car": 15}
    for sentence in SENTENCES:
        if sentence["category"] == "car":
            brand = sentence["expected"]["brand"].replace("Mercedes", "Mercedes-Benz")
            assert sentence["expected"]["model"] in OFFER_MODELS[brand]


@pytest.mark.parametrize(
    ("transcript", "correct"),
    [
        ("Mój numer to 512 345 678.", True),
        ("Mój numer to 512345678", True),
        ("51 23 45 67 8", True),
        ("pięćset 12 300 45 678", True),
        ("pięć jeden dwa trzy cztery pięć sześć siedem osiem", True),
        ("512 345 679", False),
        ("512 345 67", False),
        ("512 345 678 8", False),
        ("512 354 678", False),
        ("", False),
    ],
)
def test_phone(transcript, correct):
    assert score("phone", transcript, "512345678") is correct


@pytest.mark.parametrize(
    ("transcript", "day", "time", "correct"),
    [
        ("w przyszły wtorek o 14:30", "przyszły wtorek", "14:30", True),
        ("w przyszły wtorek o 14 30", "przyszły wtorek", "14:30", True),
        ("we wtorek o 14:30", "przyszły wtorek", "14:30", False),
        ("w przyszłą środę o 14:30", "przyszły wtorek", "14:30", False),
        ("w przyszły wtorek o 14:13", "przyszły wtorek", "14:30", False),
        ("w przyszły wtorek", "przyszły wtorek", "14:30", False),
        ("czwartek, wpół do 3", "czwartek", "2:30", True),
        ("czwartek w pół do trzeciej", "czwartek", "2:30", True),
        ("czwartek, pół do 3", "czwartek", "2:30", True),
        ("czwartek w pół do czwartej", "czwartek", "2:30", False),
        ("czwartek o 14:30", "czwartek", "2:30", True),
        ("czwartek o 3:30", "czwartek", "2:30", False),
        ("12 maja o 10:00", "12 maja", "10:00", True),
        ("12.05 o 10.00", "12 maja", "10:00", True),
        ("12 marca o 10", "12 maja", "10:00", False),
        ("2 maja o 10", "12 maja", "10:00", False),
        ("w poniedziałek za 15 5", "poniedziałek", "4:45", True),
        ("w poniedziałek o 5:15", "poniedziałek", "4:45", False),
        ("3 października o 17:00", "3 października", "5:00", True),
        ("jutro o 4", "jutro", "16:00", False),
    ],
)
def test_date(transcript, day, time, correct):
    assert score("date", transcript, {"day": day, "time": time}) is correct


@pytest.mark.parametrize(
    ("transcript", "brand", "model", "correct"),
    [
        ("szukam skody superb", "Škoda", "Superb", True),
        ("szukam Superb", "Škoda", "Superb", False),
        ("szukam Škody Fabia", "Škoda", "Superb", False),
        ("Peugeot 3008", "Peugeot", "3008", True),
        ("Peugeot 3 1000 8", "Peugeot", "3008", True),
        ("Peugeot 308", "Peugeot", "3008", False),
        ("Audi A6", "Audi", "A6", True),
        ("Audi A 6", "Audi", "A6", True),
        ("Audi A60", "Audi", "A6", False),
        ("Volvo XC60", "Volvo", "XC 60", True),
        ("BMW serii 5", "BMW", "Seria 5", True),
        ("BMW serii 3", "BMW", "Seria 5", False),
        ("VW Tiguana", "Volkswagen", "Tiguan", True),
        ("Kia Cee'd", "Kia", "Ceed", True),
        ("Nissan kaszkiet", "Nissan", "Qashqai", False),
    ],
)
def test_car(transcript, brand, model, correct):
    assert score("car", transcript, {"brand": brand, "model": model}) is correct


def test_unknown_category_is_rejected():
    with pytest.raises(ValueError, match="kategoria"):
        score("inna", "tekst", "tekst")
