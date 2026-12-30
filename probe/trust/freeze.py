"""Zamraża zasady przed testem. Bez zapisanego w commicie manifestu nowe rozmowy nie ruszą.

Sprawdzenie:         uv run python -m probe.trust.freeze [--runda 5]
Zapisanie manifestu: uv run python -m probe.trust.freeze zapisz [--runda 5]

Manifest ma tylko sumy kontrolne. Samej oferty w nim nie ma.
"""

import argparse
import hashlib
import json
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from app.cars import Car
from probe.check_dialogs import read_stock
from probe.trust.variants import VARIANTS, Variant
from voice_agent.config import PROJECT_ROOT, ConfigError, load_database_url

MANIFEST = "docs/raport-zaufanie/manifest.json"
FROZEN = {
    "rozmowy": ("probe/trust/dialogs.py",),
    "zasady": ("probe/trust/rules.py", "docs/raport-zaufanie/zasady.md"),
    "kontrola": (
        "probe/__init__.py",
        "probe/check_dialogs.py",
        "probe/memory_drives.py",
        "probe/trust/__init__.py",
        "probe/trust/budget.py",
        "probe/trust/check_set.py",
        "probe/trust/freeze.py",
        "probe/trust/good_answers.py",
        "probe/trust/run.py",
        "probe/trust/variants.py",
    ),
    "agent": ("app/**/*.py", "voice_agent/**/*.py", "uv.lock"),
}


@dataclass(frozen=True)
class Round:
    """Jeden test: jego manifest, zamrożone pliki i warianty."""

    manifest: str
    files: Mapping[str, tuple[str, ...]]
    variants: tuple[Variant, ...]


FIRST = Round(MANIFEST, FROZEN, VARIANTS)
SECOND = Round(
    "docs/raport-zaufanie/runda-2/manifest.json",
    {
        "rozmowy": ("probe/trust/second/dialogs.py",),
        "zasady": ("probe/trust/second/rules.py", "docs/raport-zaufanie/runda-2/zasady.md"),
        # Druga runda używa też części rozmów i zasad pierwszej.
        "kontrola": (
            *FROZEN["kontrola"],
            "probe/trust/dialogs.py",
            "probe/trust/rules.py",
            "probe/trust/second/__init__.py",
            "probe/trust/second/good_answers.py",
            "probe/trust/second/score.py",
        ),
        "agent": FROZEN["agent"],
    },
    tuple(one for one in VARIANTS if one.name == "obecny"),
)
THIRD = Round(
    "docs/raport-zaufanie/runda-3/manifest.json",
    {
        "rozmowy": ("probe/trust/third/dialogs.py",),
        "zasady": ("probe/trust/third/rules.py", "docs/raport-zaufanie/runda-3/zasady.md"),
        # Trzecia runda bierze progi drugiej, a jej rozmowy porównuje z nowymi.
        "kontrola": (
            *SECOND.files["kontrola"],
            "probe/trust/second/dialogs.py",
            "probe/trust/second/rules.py",
            "probe/trust/third/__init__.py",
            "probe/trust/third/good_answers.py",
            "probe/trust/third/score.py",
        ),
        "agent": FROZEN["agent"],
    },
    SECOND.variants,
)
FOURTH = Round(
    "docs/raport-zaufanie/runda-4/manifest.json",
    {
        "rozmowy": ("probe/trust/fourth/dialogs.py",),
        "zasady": ("probe/trust/fourth/rules.py", "docs/raport-zaufanie/runda-4/zasady.md"),
        # Czwarta runda porównuje swoje rozmowy z trzecią i z krótką próbą terminów.
        "kontrola": (
            *THIRD.files["kontrola"],
            "probe/term_dialogs.py",
            "probe/trust/third/dialogs.py",
            "probe/trust/third/rules.py",
            "probe/trust/fourth/__init__.py",
            "probe/trust/fourth/good_answers.py",
            "probe/trust/fourth/score.py",
        ),
        "agent": FROZEN["agent"],
    },
    THIRD.variants,
)
FIFTH = Round(
    "docs/raport-zaufanie/runda-5/manifest.json",
    {
        "rozmowy": ("probe/trust/fifth/dialogs.py",),
        "zasady": ("probe/trust/fifth/rules.py", "docs/raport-zaufanie/runda-5/zasady.md"),
        # Piąta runda porównuje swoje rozmowy z czwartą i z próbą po poprawkach.
        "kontrola": (
            *FOURTH.files["kontrola"],
            "probe/trust/fourth/dialogs.py",
            "probe/trust/fourth/rules.py",
            "probe/trust/gates_dialogs.py",
            "probe/trust/fifth/__init__.py",
            "probe/trust/fifth/good_answers.py",
            "probe/trust/fifth/score.py",
        ),
        "agent": FROZEN["agent"],
    },
    FOURTH.variants,
)
ROUNDS = {1: FIRST, 2: SECOND, 3: THIRD, 4: FOURTH, 5: FIFTH}


class NotFrozen(Exception):
    """Zasady lub agent nie zgadzają się z manifestem z commita."""


def digest(content: bytes) -> str:
    """Windows i GitHub kończą linie inaczej, a to nadal ten sam plik."""
    return hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest()


def frozen_files(root: Path, one: Round = FIRST) -> dict[str, list[str]]:
    files = {}
    for part, patterns in one.files.items():
        found = {path for pattern in patterns for path in root.glob(pattern)}
        files[part] = sorted(path.relative_to(root).as_posix() for path in found)
    return files


def offer_digest(stock: Sequence[Car]) -> str:
    cars = [asdict(car) for car in sorted(stock, key=lambda car: car.id)]
    return digest(json.dumps(cars, ensure_ascii=False, sort_keys=True, default=str).encode())


def make_manifest(
    stock: Sequence[Car], root: Path = PROJECT_ROOT, one: Round = FIRST
) -> dict[str, Any]:
    return {
        "warianty": {
            variant.name: {
                "model": variant.model,
                "myslenie": variant.thinking_level,
                "agent": variant.agent_class.__name__,
            }
            for variant in one.variants
        },
        "oferta": offer_digest(stock),
        "pliki": {
            part: {name: digest((root / name).read_bytes()) for name in names}
            for part, names in frozen_files(root, one).items()
        },
    }


def git(root: Path, *arguments: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", *arguments], cwd=root, capture_output=True, check=False)


def require_frozen(stock: Sequence[Car], root: Path = PROJECT_ROOT, one: Round = FIRST) -> str:
    """Suma manifestu. Zgłasza `NotFrozen`, gdy cokolwiek zmieniło się po zamrożeniu."""
    committed = git(root, "show", f"HEAD:{one.manifest}")
    if committed.returncode:
        raise NotFrozen("Zasady nie są jeszcze zamrożone: manifestu nie ma w commicie.")
    saved, current = json.loads(committed.stdout), make_manifest(stock, root, one)
    changed = [part for part in ("warianty", "oferta") if saved.get(part) != current[part]]
    for part, files in current["pliki"].items():
        before = saved["pliki"].get(part, {})
        changed += [
            name for name in sorted({*files, *before}) if files.get(name) != before.get(name)
        ]
    if changed:
        raise NotFrozen(f"Po zamrożeniu zmieniło się: {', '.join(changed)}.")
    names = [name for files in current["pliki"].values() for name in files]
    status = git(root, "status", "--porcelain", "--untracked-files=all", "--", *names)
    if status.returncode or status.stdout.strip():
        raise NotFrozen("Zamrożone pliki nie są w tym samym commicie co manifest.")
    return digest(committed.stdout)


def main(save: bool, one: Round) -> int:
    stock = read_stock(load_database_url())
    if save:
        path = PROJECT_ROOT / one.manifest
        text = json.dumps(make_manifest(stock, one=one), ensure_ascii=False, indent=2)
        path.write_text(text + "\n", encoding="utf-8", newline="\n")
        print(f"Zapisano {one.manifest}. Zacznie obowiązywać po commicie.")
        return 0
    print(f"Zasady są zamrożone, suma {require_frozen(stock, one=one)[:12]}.")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("what", nargs="?", choices=("zapisz",), help="bez tego tylko sprawdza")
    parser.add_argument("--runda", type=int, choices=tuple(ROUNDS), default=1)
    chosen = parser.parse_args()
    try:
        sys.exit(main(chosen.what == "zapisz", ROUNDS[chosen.runda]))
    except (ConfigError, NotFrozen) as error:
        sys.exit(f"BŁĄD  {error}")
