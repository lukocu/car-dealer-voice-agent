"""Galeria zdjęć aut do akceptacji. Tworzy lokalną stronę, nie łączy się z siecią."""

import csv
import json
from html import escape
from pathlib import Path

from voice_agent.config import PROJECT_ROOT

DESIGN = PROJECT_ROOT / "design"
CARS_FILE = PROJECT_ROOT / "db" / "local" / "cars_50.csv"
GALLERY_FILE = PROJECT_ROOT / "probe-results" / "photos.html"

PAGE = """<!doctype html>
<html lang="pl">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>Zdjęcia aut</title>
<link rel="stylesheet" href="../design/tokens.css">
<style>
body {{ margin: 32px; background: var(--color-page); color: var(--color-text);
  font-family: Geist, sans-serif; }}
main {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 20px; }}
article {{ background: var(--color-surface); border-radius: 16px; overflow: hidden; }}
img, .missing {{ display: grid; place-items: center; width: 100%; aspect-ratio: 16 / 10; }}
.missing {{ background: var(--color-surface-muted); }}
h2, p {{ margin: 12px 16px; }}
h2 {{ font-size: 18px; }}
small, a {{ color: var(--color-text-muted); }}
</style>
<h1>Zdjęcia aut: {ready} z {total}</h1>
<main>
{cards}
</main>
</html>
"""


def describe(car: dict, photo: dict | None, reason: str) -> str:
    if photo:
        picture = f'<img src="../design/{escape(photo["file"])}" alt="" loading="lazy">'
        credit = (
            f'<a href="{escape(photo["source_url"])}">{escape(photo["author"])}</a>, '
            f'<a href="{escape(photo["license_url"])}">{escape(photo["license"])}</a>. '
            f"{escape(photo['changes'])}"
        )
    else:
        picture = '<div class="missing">Brak zdjęcia</div>'
        credit = escape(reason)
    name = escape(f"{car['id']}. {car['brand']} {car['model']}")
    facts = escape(f"{car['year']}, {car['colour']}, {car['body_type']}, {car['generation']}")
    return (
        f"<article>{picture}<h2>{name}</h2><p>{facts}</p><p><small>{credit}</small></p></article>"
    )


def build_gallery(cars: list[dict], photos: list[dict], missing: list[dict]) -> str:
    by_car = {photo["car_id"]: photo for photo in photos}
    reasons = {item["car_id"]: item["reason"] for item in missing}
    cards = [
        describe(car, by_car.get(int(car["id"])), reasons.get(int(car["id"]), "")) for car in cars
    ]
    ready = sum(int(car["id"]) in by_car for car in cars)
    return PAGE.format(ready=ready, total=len(cars), cards="\n".join(cards))


def read_list(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    with CARS_FILE.open(encoding="utf-8-sig", newline="") as file:
        cars = list(csv.DictReader(file))
    page = build_gallery(
        cars, read_list(DESIGN / "photos.json"), read_list(DESIGN / "photos-missing.json")
    )
    GALLERY_FILE.parent.mkdir(exist_ok=True)
    GALLERY_FILE.write_text(page, encoding="utf-8")
    print(f"Galeria: {GALLERY_FILE}")


if __name__ == "__main__":
    main()
