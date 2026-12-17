"""설정 읽기. 레포 맨 위 `.env`에서 읽는다 (값은 코드 · 로그에 쓰지 않는다)."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    database_url: str | None  # 없으면 서버는 뜨지만 /health가 503


def get_settings() -> Settings:
    return Settings(database_url=os.environ.get("DATABASE_URL") or None)
