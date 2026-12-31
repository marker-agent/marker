"""바깥에서 온 글(봇 답 · 질문 · 정답 · 문서)을 프롬프트에 넣을 때 치는 울타리 (#317).

프롬프트는 바깥 글을 <bot_answer> 같은 태그로 감싼다. 그 글 안에 닫는 태그가 있으면 뒤의 글이 채점 기준이나
정답처럼 읽힌다. 그래서 넣기 직전에 꺾쇠를 다른 글자(&lt; &gt;)로 바꿔, 태그를 닫거나 새로 열 수 없게 한다.

- fence(): 프롬프트에 넣을 때만 쓴다. 저장하는 답과 원문은 바꾸지 않는다
- fence_lines(): 봇 답에 쓴다. 꺾쇠를 바꾸고 줄마다 앞에 "| "를 붙여, 어디까지가 봇이 쓴 글인지 줄마다 보이게 한다.
  꺾쇠만 바꾸면 봇 답에 덧붙인 가짜 채점 기준에는 여전히 속았다 (#317 실험)
- unfence(): LLM이 바뀐 글자를 그대로 옮겨 적을 수 있어서, 받은 글을 저장하거나 원문에서 찾기 전에 되돌린다
"""

from __future__ import annotations


def fence(text: str | None) -> str:
    return (text or "").replace("<", "&lt;").replace(">", "&gt;")


def fence_lines(text: str) -> str:
    # splitlines는 \n 말고도 \r, 유니코드 줄바꿈까지 나눈다 → 표시 없는 줄을 만들 수 없음
    return "\n".join("| " + line for line in fence(text).splitlines())


def unfence(text: str) -> str:
    return text.replace("&lt;", "<").replace("&gt;", ">")
