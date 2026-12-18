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
# POST /api/runs에서 markerVersion을 안 보내면 쓰는 버전 (12/17: 사용자는 채점기 버전을 고르지 않고,
# 웹은 최종 버전만 씀). 최종 채점기가 나오면 여기를 m6로 바꾸는 자리
DEFAULT_MARKER_VERSION = "m0"


def _load():
    if str(AGENT_DIR) not in sys.path:
        sys.path.insert(0, str(AGENT_DIR))
    from pipeline.run import run_pipeline

    return run_pipeline


def run_pipeline(bot: dict, questions: list[dict], out_dir: Path, **kw) -> dict:
    """agent/pipeline/run.py의 run_pipeline: 질문 전부 묻기 → m0 채점 → 결과 파일."""
    return _load()(bot, questions, out_dir, **kw)
