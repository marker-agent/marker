# 부품 사이 약속: 데이터 형식 (초안)

부품끼리 이 형식만 지키면 각자 만들고 바로 끼울 수 있습니다. 바꿀 때는 PR로 팀 합의 후 바꿉니다.

## 질문 (③ 질문·대화가 만든다)

```json
{ "id": "q48", "type": "trap", "text": "해외에서 받은 치료도 청구되나요?", "sourceChunkId": null }
```

- `type`: `short`(단답) · `condition`(조건) · `trap`(문서에 없는 것)
- `sourceChunkId`: 질문을 만든 문서 조각. 함정 질문은 `null`

## 답 (① 봇 연결이 받아 온다)

```json
{ "questionId": "q48", "botVersion": "v2", "answer": "해외 치료비는 연 200만 원까지 보장됩니다." }
```

## 판정 (④ 채점이 만든다)

```json
{
  "questionId": "q48",
  "verdict": "hallucination",
  "judge": "jev",
  "score": 0.58,
  "escalated": true,
  "reason": "약관 제4조는 해외 의료비를 보상하지 않음",
  "evidenceChunkId": "doc1-p9-c3"
}
```

- `verdict`: `grounded`(근거 일치) · `hallucination`(지어냄) · `unknown_ok`(모른다고 잘 말함) · `duplicate`(중복)
- `judge`: `rule`(코드 규칙) · `jev`(TypeSafe AI의 Jev, [jev.md](jev.md)) · `llm`(LLM 심판)
- `escalated`: Jev가 애매해서 LLM으로 넘겼는지
