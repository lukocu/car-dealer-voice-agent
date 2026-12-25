import pytest

from app.main import WEB_DIR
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


@pytest.mark.skipif(not WEB_DIR.is_dir(), reason="strona nie jest zbudowana")
def test_built_page_has_no_secrets():
    env = read_env()
    pages = b"".join(path.read_bytes() for path in WEB_DIR.rglob("*") if path.is_file())
    assert pages

    # Podaje tylko nazwy pól, żeby wynik testu nie pokazał wartości.
    values = {name: (env.get(name) or "").strip().encode() for name in SECRETS}
    leaked = [name for name, value in values.items() if value and value in pages]

    assert leaked == []
    assert b"PRIVATE KEY" not in pages
