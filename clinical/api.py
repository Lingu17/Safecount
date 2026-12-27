"""The web API. It returns counts, cleaning totals, names of codes and build progress, never patient rows."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .cohort import explain
from .errors import ClinicalError, DatasetNotFound
from .folder import check_headers
from .question import parse_question
from .workspaces import DEFAULT, Workspaces

MAX_BODY = 1024**2
STATIC = Path(__file__).parent / "static"
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def _refusal(request):
    """Return (status, reason) for a request that is turned away before its body is read, or None."""
    if request.url.path.startswith("/api/") and request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
        return 403, "other websites cannot use this server"
    length = request.headers.get("content-length", "")
    if request.method == "POST" and not (length.isdecimal() and int(length) <= MAX_BODY):
        return 413, "the request is too large, or does not state its size"
    return None


def _protect(app):
    """Local hosts only, strict headers, and one plain sentence for every bad request."""
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def secure_headers(request: Request, call_next):
        refusal = _refusal(request)
        response = JSONResponse({"detail": refusal[1]}, status_code=refusal[0]) if refusal else await call_next(request)
        response.headers.update(HEADERS)
        return response

    @app.exception_handler(ClinicalError)
    async def bad_request(_, err):
        status = 404 if isinstance(err, DatasetNotFound) else 422
        return JSONResponse({"detail": str(err), "problems": getattr(err, "problems", {})}, status_code=status)

    @app.exception_handler(RequestValidationError)
    async def unreadable_body(_, err):
        return JSONResponse({"detail": "the request must be a JSON object"}, status_code=422)


def _question_routes(app, workspaces):
    """Every route names its dataset, so two browser tabs can work on different ones."""

    @app.get("/api/overview")
    def get_overview(dataset: str = DEFAULT):
        return workspaces.get(dataset).overview

    @app.get("/api/concepts")
    def get_concepts(dataset: str = DEFAULT):
        return workspaces.get(dataset).concepts

    @app.post("/api/count")
    def count(question: Any = Body(), dataset: str = DEFAULT):
        return workspaces.get(dataset).ask(parse_question(question))

    @app.post("/api/breakdown")
    def breakdown(question: Any = Body(), by: str = Body(), dataset: str = DEFAULT):
        return workspaces.get(dataset).break_down(parse_question(question), by)

    @app.post("/api/explain")
    def get_sql(question: Any = Body()):
        return explain(parse_question(question))

    @app.get("/api/log")
    def log(dataset: str = DEFAULT):
        return workspaces.get(dataset).recent()


def _dataset_routes(app, workspaces):
    @app.get("/api/datasets")
    def list_datasets():
        return workspaces.list()

    @app.post("/api/datasets/check")
    def check(headers: Any = Body()):
        return {"problems": check_headers(headers)}

    @app.post("/api/datasets", status_code=201)
    def create(name: Any = Body(), headers: Any = Body()):
        return workspaces.create(name, headers)

    @app.put("/api/datasets/{dataset}/files/{filename}")
    async def receive(dataset: str, filename: str, request: Request):
        return await workspaces.receive(dataset, filename, request.stream())

    @app.delete("/api/datasets/{dataset}", status_code=204)
    def delete(dataset: str):
        workspaces.delete(dataset)


def create_app(output, workspace_folder=None):
    workspaces = Workspaces(workspace_folder or Path(output) / "workspaces", output)

    @asynccontextmanager
    async def lifespan(_):
        yield
        workspaces.close()

    # The automatic documentation pages load scripts from another website, so they are switched off.
    app = FastAPI(title="Safecount", version=__version__, lifespan=lifespan, openapi_url=None)
    _protect(app)
    _question_routes(app, workspaces)
    _dataset_routes(app, workspaces)

    @app.get("/")
    def page():
        return FileResponse(STATIC / "index.html")

    @app.get("/home")
    def home():
        return FileResponse(STATIC / "home.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
