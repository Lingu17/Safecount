"""The web API. It can return counts, cleaning totals and names of codes, and nothing else."""

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .cohort import everyone
from .disclosure import MIN_COUNT
from .errors import QuestionError
from .pipeline import ATTACKS, open_gate, read_report
from .question import RESEARCH_QUESTION, parse_question
from .rules import RULES

STATIC = Path(__file__).parent / "static"
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}

_CONCEPTS = """
SELECT 'drug' AS kind, name AS code, name, NULL AS unit FROM first_event
    WHERE kind = 'drug' GROUP BY name HAVING COUNT(*) >= :least
UNION ALL
SELECT 'diagnosis', code, concept.name, NULL FROM concept
    WHERE kind = 'diagnosis' AND :least <=
        (SELECT COUNT(*) FROM first_event WHERE first_event.kind = 'diagnosis' AND first_event.name = concept.code)
UNION ALL
SELECT 'lab', code, concept.name, concept.unit FROM concept
    WHERE kind = 'lab' AND :least <=
        (SELECT COUNT(DISTINCT pid) FROM lab WHERE lab.code = concept.code AND lab.value IS NOT NULL)
ORDER BY 1, 3
"""


def _overview(output, dataset):
    report = read_report(output)
    rules = [effect | RULES[effect["rule"]]._asdict() for effect in report["rules"]]
    attacks = Path(output) / ATTACKS
    return {
        "patients": len(everyone(dataset)),
        "min_count": MIN_COUNT,
        "version": __version__,
        "files": report["files"],
        "rules": sorted(rules, key=lambda rule: -rule["rows"]),
        "seconds": report["seconds"],
        "leak_scan": report["leak_scan"],
        "dataset": report["dataset"],
        "attacks": json.loads(attacks.read_text(encoding="utf-8")) if attacks.is_file() else [],
        "research_question": RESEARCH_QUESTION,
    }


def _protect(app):
    """Local hosts only, strict headers, and one plain sentence for every bad request."""
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @app.middleware("http")
    async def secure_headers(request: Request, call_next):
        response = await call_next(request)
        if not request.url.path.startswith("/docs"):
            response.headers.update(HEADERS)
        return response

    @app.exception_handler(QuestionError)
    async def bad_question(_, err):
        return JSONResponse({"detail": str(err)}, status_code=422)

    @app.exception_handler(RequestValidationError)
    async def unreadable_body(_, err):
        return JSONResponse({"detail": "the question must be a JSON object"}, status_code=422)


def create_app(output):
    dataset, gate = open_gate(output)
    # Codes held by fewer than 10 patients are left out, because listing one admits it exists.
    concepts = [dict(zip(("kind", "code", "name", "unit"), row)) for row in dataset.execute(_CONCEPTS, {"least": MIN_COUNT})]
    overview = _overview(output, dataset)

    @asynccontextmanager
    async def lifespan(_):
        yield
        gate.close()
        dataset.close()

    app = FastAPI(title="Safecount", version=__version__, lifespan=lifespan)
    _protect(app)

    @app.get("/api/overview")
    def get_overview():
        return overview

    @app.get("/api/concepts")
    def get_concepts():
        return concepts

    @app.post("/api/count")
    def count(question: Any = Body()):
        return gate.ask(parse_question(question))

    @app.get("/api/log")
    def log():
        return gate.recent()

    @app.get("/")
    def page():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
