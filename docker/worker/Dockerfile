# MARKER 평가 작업자 (RQ). RQ 작업자는 윈도에서 안 돌아서 도커로 띄운다.
# 실행: docker compose up worker   (레포 맨 위에서, docker-compose.yml의 worker 서비스)
# 비밀값(.env)은 이미지에 넣지 않는다. compose가 실행할 때 env_file로 넘긴다.
FROM python:3.11-slim

COPY --from=ghcr.io/astral-sh/uv:0.9.5 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Seoul

WORKDIR /app

# 의존성 먼저 (코드만 바뀌면 이 층은 다시 안 만든다)
COPY pyproject.toml uv.lock ./
# 선택 설치: 문서 작업자만 "--extra pymupdf"를 넘긴다 (DOCUMENT_EMBED를 켜면 "--extra embed"도,
# docker-compose.yml). 평가 작업자는 비움
ARG UV_EXTRAS=""
RUN uv sync --frozen --no-dev --no-install-project $UV_EXTRAS

# 작업자가 쓰는 코드: 서버(저장 · 큐)와 엔진(agent/)
COPY server ./server
COPY agent ./agent

CMD ["python", "-m", "server.worker"]
