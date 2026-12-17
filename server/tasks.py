"""Celery 작업 모음.

지금은 연결 확인용 가짜 작업(ping)만 있다. 평가 실행 · DB 저장 같은 진짜 작업은 다음 단계에서 넣는다.
"""

import time

from server.worker import app


@app.task(name="marker.ping")
def ping(seconds: int = 3) -> dict:
    """연결 확인용 가짜 작업: seconds초 쉬고 끝난다."""
    time.sleep(seconds)
    return {"pong": True, "slept": seconds}
