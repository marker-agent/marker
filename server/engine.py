"""채점 엔진(agent/)을 부르는 곳. agent/ 코드는 고치지 않고 그대로 불러 쓴다.

agent/는 `agent` 폴더를 기준으로 import하게 짜여 있어서(connect · judge · pipeline),
처음 부를 때 그 폴더를 sys.path에 넣는다.
"""

from __future__ import annotations

import sys
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent.parent / "agent"

# 지금 엔진이 채점할 수 있는 버전. 버전 고르기는 엔진이 지원해야 해서 아직 m0 하나
SUPPORTED_MARKER_VERSIONS = ("m0",)


def _load():
    if str(AGENT_DIR) not in sys.path:
        sys.path.insert(0, str(AGENT_DIR))
    from pipeline.run import run_pipeline

    return run_pipeline


def run_pipeline(bot: dict, questions: list[dict], out_dir: Path, **kw) -> dict:
    """agent/pipeline/run.py의 run_pipeline: 질문 전부 묻기 → m0 채점 → 결과 파일."""
    return _load()(bot, questions, out_dir, **kw)
