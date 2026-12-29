"""Strona do porównania dwóch głosów w ciemno, tylko na tym komputerze.

uv run python -m probe.trust.listen          (http://127.0.0.1:8010)
uv run python -m probe.trust.listen --proba  (nagrania z próby)

Strona nie wie, czyj głos gra. Klucz zostaje w `probe-results/trust/glosy/klucz.json`.
"""

import argparse
from pathlib import Path
from typing import Annotated, Literal

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi import Path as InPath
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from probe.trust.budget import append_row
from probe.trust.rules import VOICE_PAIRS
from probe.trust.voices import REHEARSAL_DIR, VOICES_DIR, last_answers, pair_path

PAGE = Path(__file__).with_name("listen.html")
HOST, PORT = "127.0.0.1", 8010

Side = Literal["A", "B"]
Number = Annotated[int, InPath(ge=1, le=VOICE_PAIRS)]


class Answer(BaseModel):
    wybor: Literal["A", "B", "bez_roznicy"]
    zle: list[Side]


def make_app(folder: Path) -> FastAPI:
    app = FastAPI(openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"])

    @app.get("/")
    def page() -> HTMLResponse:
        return HTMLResponse(PAGE.read_text(encoding="utf-8"))

    @app.get("/nagranie/{number}/{side}")
    def recording(number: Number, side: Side) -> FileResponse:
        path = pair_path(folder, number, side)
        if not path.is_file():
            raise HTTPException(404)
        # Bez zapamiętywania, bo próba i test mają te same adresy.
        return FileResponse(path, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @app.get("/oceny")
    def answers() -> dict:
        saved = {
            number: {"wybor": row["wybor"], "zle": row["zle"]}
            for number, row in last_answers(folder).items()
        }
        return {"total": VOICE_PAIRS, "answers": saved}

    @app.put("/ocena/{number}", status_code=204)
    def save(number: Number, answer: Answer) -> None:
        row = {"para": number, "wybor": answer.wybor, "zle": sorted(set(answer.zle))}
        append_row(folder / "odpowiedzi.jsonl", row)

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proba", action="store_true")
    folder = REHEARSAL_DIR if parser.parse_args().proba else VOICES_DIR
    print(f"Otwórz http://{HOST}:{PORT}")
    uvicorn.run(make_app(folder), host=HOST, port=PORT, log_level="warning")
