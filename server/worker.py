"""Celery 앱 (작업 큐). broker · backend 모두 Redis (REDIS_URL).

작업자 실행 (레포 맨 위에서, 윈도는 --pool=solo 필요):

    uv run celery -A server.worker worker --pool=solo --loglevel=info
"""

from celery import Celery

from server.config import get_settings

_redis_url = get_settings().redis_url

app = Celery(
    "marker",
    broker=_redis_url,
    backend=_redis_url,
    include=["server.tasks"],
)

app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Seoul",
    enable_utc=True,
    task_track_started=True,  # 작업자가 집으면 STARTED로 보이게
    result_expires=60 * 60 * 24,  # 결과는 하루 뒤 Redis에서 지움
    broker_connection_retry_on_startup=True,
)
