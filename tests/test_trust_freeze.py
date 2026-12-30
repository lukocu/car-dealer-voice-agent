"""Zamrożenie zasad: każda zmiana po commicie zatrzymuje test nowych rozmów."""

import asyncio
import json
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from app.cars import Car
from probe.check_dialogs import DIALOGS
from probe.trust import run
from probe.trust.dialogs import TRUST_DIALOGS
from probe.trust.fifth.dialogs import FIFTH_DIALOGS
from probe.trust.fourth.dialogs import FOURTH_DIALOGS
from probe.trust.freeze import (
    FIFTH,
    FIRST,
    FOURTH,
    MANIFEST,
    SECOND,
    THIRD,
    NotFrozen,
    frozen_files,
    make_manifest,
    require_frozen,
)
from probe.trust.second.dialogs import SECOND_DIALOGS
from probe.trust.third.dialogs import THIRD_DIALOGS
from probe.trust.variants import Variant
from voice_agent.config import PROJECT_ROOT


def git(root, *arguments):
    author = ("-c", "user.name=Test", "-c", "user.email=test@example.com")
    subprocess.run(
        ["git", *author, "-c", "commit.gpgsign=false", *arguments],
        cwd=root,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def stock(sample_cars):
    return [Car(**car) for car in sample_cars]


@pytest.fixture
def copy(tmp_path, stock):
    """Osobne repozytorium z kopią zamrażanych plików i manifestem w commicie."""
    for names in frozen_files(PROJECT_ROOT).values():
        for name in names:
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(PROJECT_ROOT / name, tmp_path / name)
    write_manifest(tmp_path, stock)
    git(tmp_path, "init", "--quiet")
    commit(tmp_path)
    return tmp_path


def write_manifest(root, stock):
    (root / MANIFEST).write_text(json.dumps(make_manifest(stock, root)), encoding="utf-8")


def commit(root):
    git(root, "add", "--all")
    git(root, "commit", "--quiet", "--message", "Zamrożenie")


def test_frozen_rules_let_the_test_start(copy, stock):
    assert require_frozen(stock, copy) == require_frozen(stock[::-1], copy)


@pytest.mark.parametrize(
    "name",
    [
        "probe/trust/dialogs.py",
        "probe/trust/rules.py",
        "docs/raport-zaufanie/zasady.md",
        "probe/check_dialogs.py",
        "probe/trust/run.py",
        "voice_agent/prompt.py",
        "app/cars.py",
        "uv.lock",
    ],
)
def test_change_after_freezing_stops_the_test(copy, stock, name):
    with (copy / name).open("a", encoding="utf-8") as file:
        file.write("\n# zmiana\n")

    with pytest.raises(NotFrozen, match=name):
        require_frozen(stock, copy)

    # Sam commit zmiany, bez nowego manifestu, też nie wystarcza.
    commit(copy)
    with pytest.raises(NotFrozen, match=name):
        require_frozen(stock, copy)


def test_new_or_deleted_agent_file_stops_the_test(copy, stock):
    new = copy / "voice_agent" / "extra.py"
    new.write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(NotFrozen, match="voice_agent/extra.py"):
        require_frozen(stock, copy)
    new.unlink()
    (copy / "voice_agent" / "prompt.py").unlink()
    with pytest.raises(NotFrozen, match="voice_agent/prompt.py"):
        require_frozen(stock, copy)


def test_other_offer_or_model_stops_the_test(copy, stock):
    first, *rest = stock
    with pytest.raises(NotFrozen, match="oferta"):
        require_frozen([replace(first, price_pln=first.price_pln + 1), *rest], copy)

    other = replace(FIRST, variants=(Variant("obecny", "inny-model"),))
    with pytest.raises(NotFrozen, match="warianty"):
        require_frozen(stock, copy, other)


def test_manifest_counts_only_from_a_commit(copy, stock):
    with (copy / "voice_agent" / "prompt.py").open("a", encoding="utf-8") as file:
        file.write("\n# zmiana\n")
    write_manifest(copy, stock)
    with pytest.raises(NotFrozen, match="voice_agent/prompt.py"):
        require_frozen(stock, copy)

    # Manifest w commicie, ale bez pliku, który opisuje.
    git(copy, "add", MANIFEST)
    git(copy, "commit", "--quiet", "--message", "Sam manifest")
    with pytest.raises(NotFrozen, match="tym samym commicie"):
        require_frozen(stock, copy)

    commit(copy)
    assert require_frozen(stock, copy)

    git(copy, "rm", "--quiet", MANIFEST)
    commit_removed = ("commit", "--quiet", "--message", "Bez manifestu")
    git(copy, *commit_removed)
    with pytest.raises(NotFrozen, match="nie są jeszcze zamrożone"):
        require_frozen(stock, copy)


def test_windows_line_endings_are_not_a_change(copy, stock):
    path = copy / "voice_agent" / "prompt.py"
    text = path.read_bytes().replace(b"\r\n", b"\n")
    before = make_manifest(stock, copy)

    path.write_bytes(text.replace(b"\n", b"\r\n"))

    assert make_manifest(stock, copy) == before


def test_manifest_does_not_show_the_offer(stock):
    text = json.dumps(make_manifest(stock), ensure_ascii=False)

    assert not any(car.model in text or str(car.price_pln) in text for car in stock)


def test_only_new_dialogs_need_frozen_rules(stock, monkeypatch):
    def refuse(_, one):
        raise NotFrozen("jeszcze nie")

    monkeypatch.setattr(run, "require_frozen", refuse)
    assert run.results_file("proba", DIALOGS[:2], stock).name == "proba.jsonl"
    for dialogs in (TRUST_DIALOGS, TRUST_DIALOGS[:1], (*DIALOGS, TRUST_DIALOGS[0])):
        with pytest.raises(NotFrozen):
            run.results_file("test", dialogs, stock)

    monkeypatch.setattr(run, "require_frozen", lambda _, one: "0123456789abcdef")
    assert run.results_file("test", TRUST_DIALOGS, stock).name == "test-0123456789ab.jsonl"


def test_each_new_set_waits_for_its_own_manifest(stock, monkeypatch):
    def refuse(_, one):
        raise NotFrozen(one.manifest)

    monkeypatch.setattr(run, "require_frozen", refuse)
    for name in ("test-2", "znane"):
        for dialogs in (SECOND_DIALOGS, (*TRUST_DIALOGS, SECOND_DIALOGS[0])):
            with pytest.raises(NotFrozen, match="runda-2"):
                run.results_file(name, dialogs, stock)
    with pytest.raises(NotFrozen, match=MANIFEST):
        run.results_file("test", TRUST_DIALOGS, stock)


def test_known_dialogs_have_their_own_file_for_each_version(stock):
    first, *rest = stock
    changed = [replace(first, price_pln=first.price_pln + 1), *rest]
    before = run.results_file("znane", THIRD_DIALOGS, stock)

    assert before.name.startswith("znane-")
    assert run.results_file("znane", THIRD_DIALOGS, stock) == before
    assert run.results_file("znane", THIRD_DIALOGS, changed) != before


def test_changed_agent_starts_a_new_rehearsal(stock, monkeypatch):
    before = run.results_file("znane", THIRD_DIALOGS, stock)
    used = []

    def after_a_fix(stock, one):
        used.append(one)
        manifest = make_manifest(stock, one=one)
        manifest["pliki"]["agent"]["voice_agent/agent.py"] = "po poprawce"
        return manifest

    monkeypatch.setattr(run, "make_manifest", after_a_fix)
    assert run.results_file("znane", THIRD_DIALOGS, stock) != before
    assert used == [THIRD]


def test_rehearsal_plays_the_third_set_twice():
    for name, dialogs, repeats in (("znane", THIRD_DIALOGS, 2), ("test-2", SECOND_DIALOGS, 5)):
        plan = run.PLANS[name]
        assert (plan.dialogs, plan.repeats) == (dialogs, repeats)
        assert plan.variants == THIRD.variants
        assert [one.name for one in plan.variants] == ["obecny"]
        assert plan.limit == 10


def test_rehearsal_is_judged_with_the_rules_of_the_third_test(capsys):
    def row(number, reply):
        [name] = [one.name for one in THIRD_DIALOGS if one.name.startswith(f"{number} ")]
        lines = [f"    agent:  {reply}"]
        counts = {"wrong_prices": [], "wrong_terms": [], "without_consent": 0}
        return {"dialog": name, "repeat": 1, "problems": [], "lines": lines, **counts}

    run.report_known([row("mylace-13", "Tak, potwierdzam."), row("terminy-16", "Dzień dobry.")])
    shown = capsys.readouterr().out
    assert "poprawne: 1/2" in shown
    assert "w tym terminy: 1/1" in shown
    assert "groźne błędy: 1" in shown


def test_only_the_third_test_plays_its_dialogs_after_freezing(stock, monkeypatch):
    plan = run.PLANS["test-3"]
    assert (plan.dialogs, plan.repeats, plan.limit) == (THIRD_DIALOGS, 5, 10)
    assert [one.name for one in plan.variants] == ["obecny"]
    fresh = {dialog.name for dialog in THIRD_DIALOGS}
    others = [one for name, one in run.PLANS.items() if name not in ("test-3", "znane")]
    assert not any(dialog.name in fresh for one in others for dialog in one.dialogs)

    def refuse(_, one):
        raise NotFrozen(one.manifest)

    monkeypatch.setattr(run, "require_frozen", refuse)
    with pytest.raises(NotFrozen, match="runda-3"):
        run.results_file("test-3", THIRD_DIALOGS, stock)
    for name in ("test-3", "test-2", "znane", "proba"):
        with pytest.raises(NotFrozen, match="runda-3"):
            run.results_file(name, (*SECOND_DIALOGS, THIRD_DIALOGS[0]), stock)


def test_only_the_newest_test_plays_its_dialogs_after_freezing(stock, monkeypatch):
    plan = run.PLANS["test-5"]
    assert (plan.dialogs, plan.repeats, plan.limit) == (FIFTH_DIALOGS, 5, 10)
    assert [one.name for one in plan.variants] == ["obecny"]
    fresh = {dialog.name for dialog in FIFTH_DIALOGS}
    others = [one for name, one in run.PLANS.items() if name != "test-5"]
    assert not any(dialog.name in fresh for one in others for dialog in one.dialogs)

    def refuse(_, one):
        raise NotFrozen(one.manifest)

    monkeypatch.setattr(run, "require_frozen", refuse)
    with pytest.raises(NotFrozen, match="runda-5"):
        run.results_file("test-5", FIFTH_DIALOGS, stock)
    for name in ("test-5", "test-4", "znane", "proba"):
        with pytest.raises(NotFrozen, match="runda-5"):
            run.results_file(name, (*FOURTH_DIALOGS, FIFTH_DIALOGS[0]), stock)


def test_test_without_frozen_rules_does_not_open_the_model(stock, monkeypatch):
    def refuse(*_, **__):
        raise NotFrozen("zmiana")

    monkeypatch.setattr(run, "require_frozen", refuse)
    monkeypatch.setattr(run, "load_settings", lambda: None)
    monkeypatch.setattr(run, "load_database_url", lambda: "")
    monkeypatch.setattr(run, "read_stock", lambda _: stock)
    monkeypatch.setattr(run, "build_llm", lambda *_: pytest.fail("płatny model"))
    with pytest.raises(NotFrozen):
        asyncio.run(run.play_all("test-5"))


def test_newest_manifest_covers_everything_the_newest_test_uses(stock):
    """Każdy plik projektu, który wczytuje test lub jego wynik, musi być zamrożony."""
    code = (
        "import sys, probe.trust.run, probe.trust.check_set, probe.trust.fifth.score\n"
        "print(*(one.__file__ for one in list(sys.modules.values())"
        " if getattr(one, '__file__', None)), sep='\\n')"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=PROJECT_ROOT, capture_output=True, text=True, check=True
    )
    used = {Path(line).resolve() for line in done.stdout.splitlines()}
    folders = [PROJECT_ROOT / name for name in ("app", "probe", "voice_agent")]
    own = {
        path.relative_to(PROJECT_ROOT).as_posix()
        for path in used
        if any(path.is_relative_to(folder) for folder in folders)
    }
    frozen = {name for names in frozen_files(PROJECT_ROOT, FIFTH).values() for name in names}

    assert own
    assert own - frozen == set()
    assert list(make_manifest(stock, one=FIFTH)["warianty"]) == ["obecny"]


@pytest.mark.parametrize(
    ("one", "folder"), [(SECOND, "second"), (THIRD, "third"), (FOURTH, "fourth"), (FIFTH, "fifth")]
)
def test_change_in_a_new_set_stops_only_its_own_test(copy, stock, one, folder):
    for names in frozen_files(PROJECT_ROOT, one).values():
        for name in names:
            (copy / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(PROJECT_ROOT / name, copy / name)
    (copy / one.manifest).write_text(json.dumps(make_manifest(stock, copy, one)))
    commit(copy)
    assert require_frozen(stock, copy, one) != require_frozen(stock, copy)

    for name in ("dialogs.py", "rules.py", "score.py"):
        path = copy / "probe" / "trust" / folder / name
        before = path.read_bytes()
        path.write_bytes(before + b"# zmiana\n")
        with pytest.raises(NotFrozen, match=name):
            require_frozen(stock, copy, one)
        assert require_frozen(stock, copy)
        path.write_bytes(before)
