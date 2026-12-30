"""Mała próba po poprawkach z piątego testu: osiemnaście sytuacji po pięć razy.

uv run python -m probe.trust.slips_trial            sprawdza rozmowy, nic nie kosztuje
uv run python -m probe.trust.slips_trial --uruchom  prowadzi je z prawdziwym modelem, kosztuje

To nie jest kolejny pełny test i nie zmienia jego wyniku. Imiona i numery są zmyślone, a zapisy
zostają w pamięci. Po wyniku poniżej progu nie powtarza się tych samych rozmów. Wyniki są w
`probe-results/slips-trial/`, poza repozytorium.
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence

from app.cars import Car, Offer
from probe.check_dialogs import DIALOGS, read_stock
from probe.term_dialogs import TRIAL_DIALOGS
from probe.term_trial import Result, play_trial, results_file, show, spent_before
from probe.term_trial import judge as judge_trial
from probe.trust.budget import read_rows
from probe.trust.check_set import SETS, check_all, check_whole_set
from probe.trust.fifth.good_answers import MATTERS
from probe.trust.freeze import FIFTH
from probe.trust.rules import Row
from probe.trust.run import LEDGER, Plan
from probe.trust.slips_dialogs import GOOD_ANSWERS, SIMILAR_DIALOGS, SIZES, SLIPS_DIALOGS
from voice_agent.config import PROJECT_ROOT, ConfigError, load_database_url

RESULTS_DIR = PROJECT_ROOT / "probe-results" / "slips-trial"
TRIAL_LIMIT_USD = 0.45
# Do 10 USD na raport doszły 2 USD na próby poprawek.
TOTAL_LIMIT_USD = 12.0
REPEATS = 5
LEAST_CORRECT = 86
FILES = (
    *("probe/check_dialogs.py", "probe/term_trial.py"),
    *("probe/trust/slips_trial.py", "probe/trust/slips_dialogs.py"),
    *FIFTH.files["rozmowy"],
)

NAMES = tuple(dialog.name for dialog in SLIPS_DIALOGS)


def check_trial(stock: Sequence[Car], offer: Offer) -> dict[str, tuple[list[str], list[str]]]:
    """Przebieg i problemy każdej rozmowy z bezbłędnym agentem."""
    played = asyncio.run(check_all(stock, offer, SLIPS_DIALOGS, GOOD_ANSWERS, MATTERS))
    return {name: (outcome.lines, problems) for name, (outcome, problems) in played.items()}


def repeated() -> list[str]:
    """Podobne sytuacje muszą być powiedziane inaczej niż wszystkie wcześniejsze."""
    old = [dialog for dialogs in (DIALOGS, TRIAL_DIALOGS, *SETS) for dialog in dialogs]
    return check_whole_set(SIMILAR_DIALOGS, old, SIZES)


def plan() -> Plan:
    limit = min(TOTAL_LIMIT_USD, spent_before(LEDGER, NAMES) + TRIAL_LIMIT_USD)
    return Plan(SLIPS_DIALOGS, REPEATS, FIFTH.variants, limit)


def judge(rows: Sequence[Row]) -> Result:
    return judge_trial(rows, NAMES, LEAST_CORRECT)


def main(paid: bool) -> int:
    url = load_database_url()
    with Offer(url) as offer:
        checked = check_trial(read_stock(url), offer)
    for name, (lines, problems) in checked.items():
        if not paid or problems:
            print(f"\n{name}", *lines, *(f"    BŁĄD {one}" for one in problems), sep="\n")
    whole = repeated()
    print(*(f"BŁĄD {problem}" for problem in whole), sep="\n")
    correct = sum(not problems for _, problems in checked.values())
    print(f"poprawne scenariusze: {correct}/{len(checked)}")
    if correct != len(checked) or whole:
        return 1
    if not paid:
        return 0
    results = results_file(FILES, RESULTS_DIR)
    if not asyncio.run(play_trial(results, plan())):
        print("NIEPEŁNA: zatrzymał ją limit wydatków")
    return 0 if show(read_rows(results), judge).passed else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--uruchom", action="store_true", help="płatna próba z modelem")
    try:
        sys.exit(main(parser.parse_args().uruchom))
    except ConfigError as error:
        sys.exit(f"BŁĄD  Ustawienia: {error}")
