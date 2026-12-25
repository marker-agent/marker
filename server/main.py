"""MARKER 서버. 실행: uv run uvicorn server.main:app --reload (레포 맨 위에서)"""

from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from server.config import get_settings
from server.db import close_pool, open_pool
from server.routes import bots, documents, health, question_sets, results, runs


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.pool = open_pool(get_settings().database_url)
    try:
        yield
    finally:
        close_pool(app.state.pool)


app = FastAPI(title="MARKER", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
def bad_request(request: Request, exc: RequestValidationError):
    """보낸 칸이 틀리면 400 + api.md 에러 모양 (FastAPI 기본은 422)."""
    fields = sorted({".".join(str(p) for p in e["loc"][1:]) for e in exc.errors()})
    return JSONResponse(
        status_code=400,
        content={
            "error": {
                "code": "invalid_request",
                "message": f"보낸 칸을 확인해 주세요: {', '.join(fields)}",
            }
        },
    )


# 화면이 부르는 API는 모두 /api 아래에 붙인다 (docs/api.md).
api = APIRouter(prefix="/api")
api.include_router(bots.router)
api.include_router(runs.router)
api.include_router(results.router)
api.include_router(question_sets.router)
api.include_router(documents.router)
app.include_router(api)

app.include_router(health.router)
