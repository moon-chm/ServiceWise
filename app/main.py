"""HTTP layer: POST /decide, GET /health and the page at GET /.

The route handler only validates (via DecideRequest) and delegates to engine.decide; all
policy logic lives in the engine.
"""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.engine import decide
from app.schemas import DecideRequest, DecideResponse

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="ServiceWise", description="Repair vs replace decision engine", version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    # The default handler echoes the offending input, which fails to serialise for NaN/Infinity
    # and turns a client error into a 500. Return location, message and type only.
    detail = [
        {"loc": list(e.get("loc", ())), "msg": str(e.get("msg", "")), "type": str(e.get("type", ""))}
        for e in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": detail})


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/decide", response_model=DecideResponse)
def decide_endpoint(request: DecideRequest) -> DecideResponse:
    return decide(request)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html", media_type="text/html")
