from fastapi import FastAPI

app = FastAPI(title="Car Dealer Voice Agent")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
