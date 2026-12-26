import csv
import json
import re
import struct
import unicodedata
from pathlib import Path

import pytest

DESIGN = Path(__file__).parent.parent / "design"
WEB = Path(__file__).parent.parent / "web" / "src"
TOKENS = dict(
    re.findall(
        r"^\s*(--color-[\w-]+):\s*(#[0-9a-f]{6});",
        (DESIGN / "tokens.css").read_text(encoding="utf-8"),
        re.MULTILINE,
    )
)
PHOTOS = json.loads((DESIGN / "photos.json").read_text(encoding="utf-8"))
MISSING = json.loads((DESIGN / "photos-missing.json").read_text(encoding="utf-8"))
CARS_CSV = DESIGN.parent / "db" / "local" / "cars_50.csv"
MAX_PHOTO_WIDTH = 1200
MAX_PHOTO_BYTES = 200_000
PHOTO_FIELDS = {
    "file",
    "car_id",
    "title",
    "author",
    "license",
    "license_url",
    "source_url",
    "changes",
}
# Licencje pozwalające na użycie komercyjne i przeróbki.
LICENSES = {
    "domena publiczna": "https://pl.wikipedia.org/wiki/Domena_publiczna",
    "CC BY 2.0": "https://creativecommons.org/licenses/by/2.0/",
    "CC BY 3.0": "https://creativecommons.org/licenses/by/3.0/",
    "CC BY-SA 3.0": "https://creativecommons.org/licenses/by-sa/3.0/",
    "CC BY-SA 3.0 de": "https://creativecommons.org/licenses/by-sa/3.0/de/deed.en",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
}
# Numery i nazwy aut z cars_50.csv, który leży poza projektem.
OFFER = {
    4: "Audi A3",
    8: "Audi A6",
    13: "Audi Q5",
    15: "Audi S3",
    19: "BMW Seria 3",
    21: "BMW Seria 5",
    24: "BMW Seria 7",
    28: "BMW X5",
    29: "BMW i3",
    38: "Citroën C5",
    43: "Fiat Freemont",
    48: "Ford Fiesta",
    49: "Ford Focus",
    50: "Ford Kuga",
    51: "Ford Mondeo",
    53: "Ford S-Max",
    54: "Honda Accord",
    56: "Honda Civic",
    57: "Hyundai I30",
    58: "Hyundai Tucson",
    66: "Kia Ceed",
    70: "Kia Sportage",
    73: "Mazda 3",
    74: "Mazda 6",
    76: "Mazda CX-5",
    87: "Mercedes-Benz Klasa S",
    90: "Mitsubishi Outlander",
    95: "Nissan Qashqai",
    97: "Opel Astra",
    99: "Opel Corsa",
    100: "Opel Insignia",
    101: "Opel Meriva",
    103: "Opel Zafira",
    104: "Peugeot 2008",
    105: "Peugeot 208",
    106: "Peugeot 3008",
    107: "Peugeot 308",
    110: "Renault Captur",
    116: "Renault Scenic",
    119: "Seat Leon",
    123: "Toyota Auris",
    129: "Toyota Yaris",
    132: "Volkswagen Golf",
    134: "Volkswagen Passat",
    136: "Volkswagen Tiguan",
    137: "Volkswagen Touran",
    143: "Volvo XC 60",
    145: "Škoda Fabia",
    149: "Škoda Scala",
    150: "Škoda Superb",
}
# Trzy auta z makiety, przepisane z tego samego pliku.
CARS = {
    95: ("Nissan", "Qashqai", 2015, 52000, 70403, 115, "benzyna", "manualna", "SUV", "biały"),
    90: (
        "Mitsubishi",
        "Outlander",
        2016,
        74900,
        91765,
        150,
        "benzyna",
        "manualna",
        "SUV",
        "czarny",
    ),
    70: ("Kia", "Sportage", 2014, 62000, 26100, 135, "benzyna", "manualna", "SUV", "czarny"),
}
CAR_FIELDS = (
    "brand",
    "model",
    "year",
    "price_pln",
    "mileage_km",
    "power_hp",
    "fuel",
    "transmission",
    "body_type",
    "colour",
)


def luminance(color: str) -> float:
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first: str, second: str) -> float:
    dark, light = sorted((luminance(first), luminance(second)))
    return (light + 0.05) / (dark + 0.05)


def demo_data() -> dict:
    script = (DESIGN / "demo-data.js").read_text(encoding="utf-8")
    return json.loads(script.split("window.DEMO_DATA = ", 1)[1].rstrip().removesuffix(";"))


def jpeg_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    position = 2
    while position < len(data):
        marker, length = struct.unpack(">xBH", data[position : position + 4])
        if marker in (0xC0, 0xC1, 0xC2):
            height, width = struct.unpack(">HH", data[position + 5 : position + 9])
            return width, height
        position += 2 + length
    raise ValueError(f"Brak rozmiaru w pliku {path.name}")


def test_contrast_formula_matches_wcag_reference():
    assert contrast("#000000", "#ffffff") == pytest.approx(21)
    assert contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


@pytest.mark.parametrize(
    ("text", "background"),
    [
        ("text", "page"),
        ("text", "surface"),
        ("text", "surface-muted"),
        ("text-muted", "page"),
        ("text-muted", "surface"),
        ("text-muted", "surface-muted"),
        ("accent", "surface"),
        ("accent", "page"),
        ("accent-strong", "accent-soft"),
        ("on-accent", "accent"),
        ("on-accent", "accent-strong"),
        ("error", "surface"),
        ("error", "error-soft"),
        ("on-photo-label", "photo-label"),
    ],
)
def test_text_is_readable(text: str, background: str):
    assert contrast(TOKENS[f"--color-{text}"], TOKENS[f"--color-{background}"]) >= 4.5


@pytest.mark.parametrize("line", ["control-border", "focus"])
@pytest.mark.parametrize("background", ["page", "surface"])
def test_control_borders_are_visible(line: str, background: str):
    assert contrast(TOKENS[f"--color-{line}"], TOKENS[f"--color-{background}"]) >= 3


def test_font_files_and_license_are_local():
    css = (DESIGN / "tokens.css").read_text(encoding="utf-8")
    files = re.findall(r'url\("([^"]+)"\)', css)
    assert files
    for file in files:
        assert (DESIGN / file).read_bytes()[:4] == b"wOF2"
    license_text = (DESIGN / "fonts" / "LICENSE.txt").read_text(encoding="utf-8")
    assert "SIL Open Font License" in license_text


def test_readme_describes_every_state_with_screen_text():
    readme = (DESIGN / "README.md").read_text(encoding="utf-8")
    layout = (DESIGN / "layout-a.html").read_text(encoding="utf-8")
    script = (DESIGN / "demo.js").read_text(encoding="utf-8")
    states = re.findall(r'<option value="([\w-]+)">', layout)
    labels = dict(re.findall(r'(\w+): "([^"]+)"', script.split("LABELS = {")[1].split("}")[0]))
    assert len(states) == 12
    rows = {state: re.search(rf"^\| `{state}` \|.*$", readme, re.MULTILINE) for state in states}
    assert [state for state, row in rows.items() if not row] == []
    assert set(labels) <= set(states)
    # Start ma własny nagłówek zamiast stanu słowami.
    wrong = [s for s, label in labels.items() if s != "start" and label not in rows[s][0]]
    assert wrong == []


def test_start_page_links_every_state():
    layout = (DESIGN / "layout-a.html").read_text(encoding="utf-8")
    index = (DESIGN / "index.html").read_text(encoding="utf-8")
    states = re.findall(r'<option value="([\w-]+)">', layout)
    assert re.findall(r'href="layout-a\.html#([\w-]+)"', index) == states


def test_portrait_phone_condition_is_the_same_everywhere():
    condition = "(max-width: 899px) and (min-height: 501px), (max-width: 599px)"
    for file in ("layout-a.html", "screen.css"):
        assert f"@media {condition} {{" in (DESIGN / file).read_text(encoding="utf-8")
    assert f'matchMedia("{condition}")' in (DESIGN / "demo.js").read_text(encoding="utf-8")
    for file in ("screen.css", "card.css"):
        assert f"@media {condition} {{" in (WEB / "styles" / file).read_text(encoding="utf-8")
    hook = (WEB / "components" / "useMediaQuery.ts").read_text(encoding="utf-8")
    assert f'"{condition}"' in hook


def test_website_uses_approved_tokens_and_fonts_unchanged():
    files = [DESIGN / "tokens.css", *(DESIGN / "fonts").iterdir()]
    assert len(files) == 4
    for file in files:
        copy = WEB / "styles" / file.relative_to(DESIGN)
        assert copy.read_bytes() == file.read_bytes(), file.name


def test_website_takes_colours_and_type_sizes_from_tokens():
    for file in ("base.css", "screen.css", "card.css", "panel.css"):
        css = (WEB / "styles" / file).read_text(encoding="utf-8")
        assert re.findall(r"(?:font-size|letter-spacing): *-?[\d.]+\w*", css) == []
        assert re.findall(r"#[0-9a-fA-F]{3,8}\b|\brgb|\bhsl", css) == []


def test_card_shows_real_colour():
    assert "${car.colour}" in (DESIGN / "card.js").read_text(encoding="utf-8")


def test_chosen_screen_takes_type_sizes_from_tokens():
    for file in ("layout-a.html", "screen.css", "card.css"):
        css = (DESIGN / file).read_text(encoding="utf-8")
        assert re.findall(r"(?:font-size|letter-spacing): *-?[\d.]+\w*", css) == []


def file_name(car: str) -> str:
    plain = unicodedata.normalize("NFKD", car).encode("ascii", "ignore").decode().lower()
    return f"photos/{plain.replace(' ', '-')}.jpg"


def test_every_car_has_one_photo_or_reason_why_not():
    numbers = [item["car_id"] for item in PHOTOS + MISSING]
    assert len(OFFER) == 50
    assert sorted(numbers) == sorted(OFFER)
    assert all(set(item) == {"car_id", "reason"} and item["reason"].strip() for item in MISSING)


@pytest.mark.skipif(not CARS_CSV.exists(), reason="Brak db/local/cars_50.csv")
def test_offer_list_matches_source_data():
    with CARS_CSV.open(encoding="utf-8-sig", newline="") as file:
        cars = {int(row["id"]): f"{row['brand']} {row['model']}" for row in csv.DictReader(file)}
    assert cars == OFFER


def test_folder_has_only_listed_photos():
    files = {f"photos/{file.name}" for file in (DESIGN / "photos").iterdir()}
    assert files == {photo["file"] for photo in PHOTOS}


@pytest.mark.parametrize("photo", PHOTOS, ids=lambda photo: photo["file"])
def test_photo_is_signed_and_has_fixed_size(photo: dict):
    assert set(photo) == PHOTO_FIELDS
    assert all(str(value).strip() for value in photo.values())
    assert photo["file"] == file_name(OFFER[photo["car_id"]])
    assert LICENSES[photo["license"]] == photo["license_url"]
    assert photo["source_url"].startswith("https://commons.wikimedia.org/wiki/File:")
    path = DESIGN / photo["file"]
    width, height = jpeg_size(path)
    assert width / height == pytest.approx(16 / 10, abs=0.01)
    assert width <= MAX_PHOTO_WIDTH
    assert path.stat().st_size <= MAX_PHOTO_BYTES


def test_photos_carry_no_exif():
    for photo in PHOTOS:
        assert b"Exif\x00" not in (DESIGN / photo["file"]).read_bytes()


def test_demo_cars_match_source_data():
    cars = {car["id"]: tuple(car[field] for field in CAR_FIELDS) for car in demo_data()["cars"]}
    assert cars == CARS


def test_demo_photo_credits_match_photos_json():
    credits = [{"car_id": car["id"], **car["photo"]} for car in demo_data()["cars"]]
    photos = {photo["car_id"]: photo for photo in PHOTOS}
    assert credits == [photos[number] for number in CARS]


def test_demo_conversation_shows_every_car_within_budget():
    data = demo_data()
    assert [line["car_id"] for line in data["conversation"] if line["car_id"]] == list(CARS)
    assert all(car["price_pln"] <= 80000 and car["fuel"] == "benzyna" for car in data["cars"])
