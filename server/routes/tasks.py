"""작업 큐 연결 확인용 임시 주소. 진짜 작업(평가 실행 등)이 생기면 바꾸거나 지운다.

- POST /api/tasks/ping?seconds=3 → 가짜 작업을 Celery에 넘기고 바로 202 {"taskId"}
- GET /api/tasks/{taskId} → {"taskId", "status", "result"}
"""

import logging

from celery.result import AsyncResult
from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from server.tasks import ping
from server.worker import app as celery_app

router = APIRouter(prefix="/tasks", tags=["tasks (연결 확인용 임시)"])
log = logging.getLogger(__name__)


def _queue_down() -> JSONResponse:
    return JSONResponse(status_code=503, content={"error": "queue down"})


@router.post("/ping", status_code=202)
def start_ping(seconds: int = Query(3, ge=0, le=60)):
    try:
        task = ping.delay(seconds)
    except Exception as e:
        # 에러 원문에는 접속 정보가 들어 있을 수 있어서 종류만 남긴다
        log.warning("작업 넘기기 실패: %s", type(e).__name__)
        return _queue_down()
    return {"taskId": task.id}


@router.get("/{task_id}")
def get_task(task_id: str):
    res = AsyncResult(task_id, app=celery_app)
    try:
        status = (
            res.status
        )  # PENDING | STARTED | SUCCESS | FAILURE (모르는 id도 PENDING)
        if status == "SUCCESS":
            result = res.result
        elif status == "FAILURE":
            result = {"error": type(res.result).__name__}  # 원문은 응답에 싣지 않음
        else:
            result = None
    except Exception as e:
        log.warning("작업 상태 읽기 실패: %s", type(e).__name__)
        return _queue_down()
    return {"taskId": task_id, "status": status, "result": result}
