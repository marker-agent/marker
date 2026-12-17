"""MARKER 서버. 실행: uv run uvicorn server.main:app --reload (레포 맨 위에서)"""

from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from server.config import get_settings
from server.db import close_pool, open_pool
from server.routes import health, tasks


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.pool = open_pool(get_settings().database_url)
    try:
        yield
    finally:
        close_pool(app.state.pool)


app = FastAPI(title="MARKER", lifespan=lifespan)

# 화면이 부르는 API는 모두 /api 아래에 붙인다 (docs/api.md).
api = APIRouter(prefix="/api")
api.include_router(tasks.router)  # 작업 큐 연결 확인용 임시 주소
app.include_router(api)

app.include_router(health.router)
