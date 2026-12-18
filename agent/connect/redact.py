"""봇 연결 에러 문구에서 비밀값 가리기 (#203, 능한님 12/17).

봇 에러 문구는 답 파일 error 칸 · 멈춤 이유(stopped)를 거쳐 서버 화면과 DB까지 간다. 그래서 문구를 만들 때
아래 값을 MASK로 바꾼다. 무슨 에러인지(HTTP 상태 · 에러 종류 · 우리가 쓴 안내 글)는 남긴다.

- 봇 설정에서 나온 값: 주소 전체 · 호스트 · 주소의 쿼리 값, 헤더 값(.env로 채운 뒤와 채우기 전), ${이름}으로 채운 .env 값
- 키처럼 생긴 글: sk-… · Bearer … · api_key= / token= / key= 뒤의 값 (봇이 401 본문에 키 일부를 돌려주는 경우)
"""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlparse

MASK = "***"
ENV_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
MIN_LEN = 4  # 이보다 짧은 값은 가리지 않음 (흔한 글자까지 지워져서 문구를 못 읽게 됨)

KEY_LIKE = [
    re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}"),  # OpenAI 계열 키 모양
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=\-]+"),
    re.compile(
        r"(?i)\b(api[_-]?key|access[_-]?token|token|secret|key)(\s*[=:]\s*)[\"']?[A-Za-z0-9._~+/=\-]{6,}"
    ),
]


def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def secrets_of(bot: dict, env) -> list[str]:
    """이 봇 설정으로 에러 문구에 나오면 안 되는 값들."""
    out = []
    url = str(bot.get("url") or "")
    if url:
        p = urlparse(url)
        out += [url, p.netloc, p.hostname or ""]
        out += [v for _, v in parse_qsl(p.query)]
    templated = (
        _strings(bot.get("headers") or {})
        + _strings((bot.get("request") or {}).get("body"))
        + [url]
    )
    for text in templated:
        for name in ENV_RE.findall(text):
            if env.get(name):
                out.append(str(env[name]))
    for v in _strings(bot.get("headers") or {}):
        out.append(v)
        out.append(
            ENV_RE.sub(lambda m: str(env.get(m.group(1), "")), v)
        )  # 채운 뒤 전체 (예: "Bearer sk-…")
    return sorted({s for s in out if s and len(s) >= MIN_LEN}, key=len, reverse=True)


def redact(text: str, secrets: list[str]) -> str:
    """알려진 비밀값(긴 것부터)과 키처럼 생긴 글을 MASK로."""
    for s in secrets:
        text = text.replace(s, MASK)
    text = KEY_LIKE[0].sub(MASK, text)
    text = KEY_LIKE[1].sub(lambda m: m.group(0).split()[0] + " " + MASK, text)
    text = KEY_LIKE[2].sub(lambda m: m.group(1) + m.group(2) + MASK, text)
    return text
