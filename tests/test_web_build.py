import re

import pytest
from fastapi.testclient import TestClient

from app.main import WEB_DIR, app
from voice_agent.config import read_env

SECRETS = (
    "LIVEKIT_API_KEY",
    "LIVEKIT_API_SECRET",
    "DEEPGRAM_API_KEY",
    "POSTGRES_PASSWORD",
    "DATABASE_URL",
    "GOOGLE_API_KEY",
    "GOOGLE_CLOUD_PROJECT",
)


needs_build = pytest.mark.skipif(not WEB_DIR.is_dir(), reason="strona nie jest zbudowana")


def scripts_of(page):
    """Treść wszystkich skryptów strony, także tych, które wczytują inne skrypty."""
    found, waiting = {}, [(WEB_DIR / page).read_text(encoding="utf-8")]
    while waiting:
        for name in re.findall(r"[\w-]+\.js\b", waiting.pop()):
            path = WEB_DIR / "assets" / name
            if name not in found and path.is_file():
                found[name] = path.read_text(encoding="utf-8")
                waiting.append(found[name])
    assert found
    return "".join(found.values())


@needs_build
def test_each_page_loads_only_its_own_code():
    client, panel = scripts_of("index.html"), scripts_of("panel/index.html")
    report = scripts_of("raport/index.html")

    assert "livekit" in client.lower()
    assert "livekit" not in panel.lower()
    assert "/api/staff" in panel
    assert "/api/link" in client
    assert "/api/link" not in panel
    assert "livekit" not in report.lower()
    assert "/api/" not in report
    # Strona klienta zna tylko adres rozmowy próbnej.
    assert set(re.findall(r"/api/staff[\w/]*", client)) == {"/api/staff/session"}


@needs_build
def test_server_gives_every_page():
    client = TestClient(app)

    assert "Asystent salonu" in client.get("/").text
    panel = client.get("/panel/")
    assert "Rozmowy z klientami" in panel.text
    report = client.get("/raport/")
    assert "Czy tej rozmowie można zaufać?" in report.text
    for address in re.findall(r"/assets/[\w.-]+", panel.text + report.text):
        assert client.get(address).status_code == 200


@needs_build
def test_built_page_has_no_secrets():
    env = read_env()
    pages = b"".join(path.read_bytes() for path in WEB_DIR.rglob("*") if path.is_file())
    assert pages

    # Podaje tylko nazwy pól, żeby wynik testu nie pokazał wartości.
    values = {name: (env.get(name) or "").strip().encode() for name in SECRETS}
    leaked = [name for name, value in values.items() if value and value in pages]

    assert leaked == []
    assert b"PRIVATE KEY" not in pages
