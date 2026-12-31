"""설정 읽기. 레포 맨 위 `.env`에서 읽는다 (값은 코드 · 로그에 쓰지 않는다)."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DEFAULT_REDIS_URL = (
    "redis://localhost:26379/0"  # docker-compose redis (내 PC 포트 26379)
)


@dataclass(frozen=True)
class Settings:
    database_url: str | None  # 없으면 서버는 뜨지만 /health가 503
    redis_url: str  # 작업 큐(RQ)가 쓰는 Redis
    document_embed: bool = False  # 문서 임베딩 켜기 (.env DOCUMENT_EMBED). 기본은 꺼짐
    agent_embed: bool = False  # 에이전트 평가의 근거 검색에 임베딩 쓰기 (.env AGENT_EMBED). 꺼지면 BM25만


def _on(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "on")


def get_settings() -> Settings:
    return Settings(
        database_url=os.environ.get("DATABASE_URL") or None,
        redis_url=os.environ.get("REDIS_URL") or DEFAULT_REDIS_URL,
        document_embed=_on("DOCUMENT_EMBED"),
        agent_embed=_on("AGENT_EMBED"),
    )
