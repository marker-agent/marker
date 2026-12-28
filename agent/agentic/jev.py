"""Jev (TypeSafe AI) Decision API 연결 — 보기 중에서 확률과 함께 고르기 (docs/jev.md).

TypeSafe API: POST https://api.typesafe.ai/v1/systemone, 모델 jev-1.14.0 (버전 고정. jev-latest는 바뀔 수 있음)
예전 AIML 주소(api.aimlapi.com/v1/decisions, typesafe/jev-1.14)는 12/28부터 안 씀. 주소 · 모델은 JEV_URL · JEV_MODEL로 바꿀 수 있음
  {"model", "state", "questions": {"next": {"type": "choice", "instructions", "criteria": {보기: 설명}}}}
  → answers.next = {choice, confidence, probabilities}
보기는 호출마다 정할 수 있고(1~255개), 글은 쓰지 못한다. 키는 .env의 JEV_API_KEY (값은 커밋 · 로그에 남기지 않음).

쓰는 곳
- planner.Planner(decider=JevDecider(...)): 다음 행동을 빠르게 고르고, 확신이 낮으면 LLM이 다시 판단
- (다음) Harness 거절 · 되묻기 판별, 주장별 뒷받침 판단 — 사람 라벨과 비교한 뒤에 넣음
"""

from __future__ import annotations

import json
import os
import urllib.request

URL = os.environ.get("JEV_URL", "https://api.typesafe.ai/v1/systemone")
MODEL = os.environ.get("JEV_MODEL", "jev-1.14.0")


class JevDecider:
    def __init__(
        self,
        api_key: str | None = None,
        model: str = MODEL,
        url: str = URL,
        timeout: float = 20.0,
        opener=None,
    ):
        self.api_key = api_key or os.environ.get("JEV_API_KEY", "")
        if not self.api_key:
            raise ValueError("JEV_API_KEY가 없어요 (.env)")
        self.model, self.url, self.timeout = model, url, timeout
        self.opener = opener or urllib.request.urlopen
        self.calls = 0

    def request_body(
        self, state: str, options: dict[str, str], instructions: str
    ) -> dict:
        return {
            "model": self.model,
            "state": state,
            "questions": {
                "next": {
                    "type": "choice",
                    "instructions": instructions,
                    "criteria": options,
                }
            },
        }

    def choose(
        self,
        state: str,
        options: dict[str, str],
        instructions: str = "챗봇 검증 에이전트가 다음에 할 행동",
    ) -> tuple[str, float]:
        body = json.dumps(
            self.request_body(state, options, instructions), ensure_ascii=False
        ).encode("utf-8")
        req = urllib.request.Request(
            self.url,
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )
        with self.opener(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        self.calls += 1
        ans = data["answers"]["next"]
        return ans["choice"], float(ans.get("confidence", 0.0))
