"""Zamrożenie zasad: każda zmiana po commicie zatrzymuje test nowych rozmów."""

import json
import shutil
import subprocess
from dataclasses import replace

import pytest

from app.cars import Car
from probe.check_dialogs import DIALOGS
from probe.trust import freeze, run
from probe.trust.dialogs import TRUST_DIALOGS
from probe.trust.freeze import MANIFEST, NotFrozen, frozen_files, make_manifest, require_frozen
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


def test_other_offer_or_model_stops_the_test(copy, stock, monkeypatch):
    first, *rest = stock
    with pytest.raises(NotFrozen, match="oferta"):
        require_frozen([replace(first, price_pln=first.price_pln + 1), *rest], copy)

    monkeypatch.setattr(freeze, "VARIANTS", (Variant("obecny", "inny-model"),))
    with pytest.raises(NotFrozen, match="warianty"):
        require_frozen(stock, copy)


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
    def refuse(_):
        raise NotFrozen("jeszcze nie")

    monkeypatch.setattr(run, "require_frozen", refuse)
    assert run.results_file("proba", DIALOGS[:2], stock).name == "proba.jsonl"
    for dialogs in (TRUST_DIALOGS, TRUST_DIALOGS[:1], (*DIALOGS, TRUST_DIALOGS[0])):
        with pytest.raises(NotFrozen):
            run.results_file("test", dialogs, stock)

    monkeypatch.setattr(run, "require_frozen", lambda _: "0123456789abcdef")
    assert run.results_file("test", TRUST_DIALOGS, stock).name == "test-0123456789ab.jsonl"
