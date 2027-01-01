"""MARKER 서버. 실행: uv run uvicorn server.main:app --reload (레포 맨 위에서)"""

from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from server.config import get_settings
from server.db import close_pool, open_pool
from server.routes import bots, documents, health, question_sets, results, runs
from server.routes.runs import error, internal_error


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


# 아래 셋도 api.md 에러 모양으로 (FastAPI 기본은 {"detail": …} 또는 글자만)
@app.exception_handler(404)
def not_found(request: Request, exc: HTTPException):
    return error(404, "not_found", "없는 주소예요")


@app.exception_handler(405)
def method_not_allowed(request: Request, exc: HTTPException):
    response = error(405, "method_not_allowed", "이 주소에서는 할 수 없는 요청이에요")
    response.headers.update(exc.headers or {})  # Allow
    return response


@app.exception_handler(Exception)
def unexpected(request: Request, exc: Exception):
    return internal_error(exc)


# 화면이 부르는 API는 모두 /api 아래에 붙인다 (docs/api.md).
api = APIRouter(prefix="/api")
api.include_router(bots.router)
api.include_router(runs.router)
api.include_router(results.router)
api.include_router(question_sets.router)
api.include_router(documents.router)
app.include_router(api)

app.include_router(health.router)
