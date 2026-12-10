# 부품 사이 약속: 데이터 형식 (초안)

부품끼리 이 형식만 지키면 각자 만들고 바로 끼울 수 있습니다. 바꿀 때는 PR로 팀 합의 후 바꿉니다.

## 질문 (③ 질문·대화가 만든다)

```json
{ "id": "q48", "type": "trap", "text": "해외에서 받은 치료도 청구되나요?", "sourceChunkId": null }
```

- `type`: `short`(단답) · `condition`(조건) · `trap`(문서에 없는 것) · `ambiguous`(애매한 질문)
- `sourceChunkId`: 질문을 만든 문서 조각. 함정 질문은 `null`
- **정답 칸** (질문 파일의 `gold_answer`, 12/10): 기준은 **"문서에 답이 있나?"** 하나예요.

  | 상황 | `type` | 정답 칸 |
  | --- | --- | --- |
  | 문서에 답이 있음 | `short` · `condition` · `ambiguous` | 답을 꼭 적음 |
  | 문서에 답이 있는데 질문이 **틀린 값을 말함** (문서는 100원인데 "200원인가요?") | `short` (`trap`이 아님) | 바로잡은 답을 적음: "아니요, 100원이에요" |
  | 문서에 답이 없음 | `trap` | **비움** |

  - 정답 칸이 비어도 되는 건 `trap`뿐이에요. 다른 종류가 비어 있으면 m1부터는 LLM에 묻지 않고 "채점 못 함"으로 세요.
- `ambiguous`: 조건이 빠져서 문서에 답이 **여러 개**인 질문이에요. 되물어서 조건을 정해야 하나로 답할 수 있어요.
  - 예: 문서에 적금 상품이 두 개 있는데 "중도해지하면 이자가 얼마예요?"라고만 물음
  - `sourceChunkId`에는 답 후보 조각 중 대표 하나를 넣어요
  - 애매한 질문에는 `clarifyWith` 칸을 꼭 넣어요: 봇이 되물으면 MARKER가 **한 번에 다 주는** 조건 (예: `"청년도약적금이요"`). 정답지는 이 조건일 때의 답이에요. 다른 종류의 질문에는 이 칸이 없어요.

```json
{ "id": "q52", "type": "ambiguous", "text": "중도해지하면 이자가 얼마예요?", "sourceChunkId": "doc2-p3-c1", "clarifyWith": "청년도약적금이요" }
```

## 대화 · 되묻기 (③ 질문·대화가 만든다, m4부터, 12/9)

- 질문 하나 = 대화 하나예요. 대화의 **모든 줄**을 저장해요 (DB `turn.seq` = 대화 안에서 몇 번째 말인지). 판정은 대화 하나에 **하나**만 붙어요.
- 봇이 되물으면 MARKER는 처음 한 번에 `clarifyWith`를 다 줘요. 조건을 나눠서 주지 않아요.
- 되묻기는 **최대 3번**까지 받아요. 무한히 도는 걸 막는 안전장치일 뿐 채점 기준이 아니에요. 2번째 · 3번째에 답해도 손해가 없어요.
- 조건이 없는 질문(`clarifyWith` 없음)에 봇이 되물으면 "질문에 조건이 다 있어요"라고만 답해요.
- 되묻기 횟수는 판정의 `clarifyCount`에 적어요 (봇 비교용, 채점에는 안 씀).

## DB 저장: 여러 번 묻기 · 다시 채점 (12/9 합의)

**같은 질문을 여러 번 물을 때** (봇이 매번 같은 답을 하는지 볼 때)
- 시험(run)을 쪼개지 않고, 한 시험 안에서 `turn.attempt`(몇 번째로 물었는지, 1부터)로 나눠요.
- 겹침 방지 키는 `(run_id, question_id, attempt, seq)`예요.
  - `attempt` = 같은 질문을 몇 번째로 물었나 (1, 2, 3)
  - `seq` = 그 대화 안에서 몇 번째 말인가 (질문 → 되묻기 → 최종 답)
  - 두 칸을 섞지 않아요. 섞으면 "두 번째로 물은 질문"과 "되묻기 다음 답"을 구분할 수 없어요.
- 한 번만 묻는 시험은 `attempt = 1`이에요.

**채점을 여러 번 할 때** (판정 검사 실패 후 다시 시킴 · m2 "규칙 → LLM" · m5 "Jev → LLM")
- 판정은 **질문 × attempt마다 최종 판정 한 줄**만 저장해요. 되묻기가 있어도 대화 전체에 한 줄이에요.
- 중간 결과(1차 규칙 판정, 다시 시킨 횟수 등)는 판정 줄의 JSONB 칸에 같이 넣어요.
- `judge`(최종 판정을 낸 채점기: `rule` · `llm` · `jev`)와 `escalated`(다음 단계로 넘겼는지)는 JSONB가 아니라 **따로 칸**으로 둬요. m5에서 "Jev가 비용을 줄였나"를 SQL로 바로 비교하려고요.
- 답 하나당 비용 · 시간은 JSONB에 넣어도 돼요.

## 답 (① 봇 연결이 받아 온다)

```json
{
  "questionId": "q48",
  "botName": "alvin777-max",
  "botVersion": "v1-finance",
  "llm": "gemini-3.5-flash-lite",
  "answer": "해외 치료비는 연 200만 원까지 보장됩니다.",
  "sources": [
    { "source": "약관.pdf", "page": 7, "chunk_id": "f07-p7-c1", "text": "조각 내용 (봇이 줄 때만)" }
  ]
}
```

- `botName`: 봇 이름 (MARKER 봇 설정의 `name`). 같은 버전 · 장르의 봇이 여러 개일 때(예: v1 봇 4개가 모두 `v1-finance`) 봇을 나누는 칸이에요. 봇이 보내는 칸이 아니라 MARKER가 봇 설정에서 **항상** 붙여요. 답 · 판정은 `(botName, botVersion)`으로 나눠요. 사람 라벨은 CSV에 `bot` 칸이 있으면 `(botName, botVersion)`으로, 없으면 `botVersion`만으로 짝지어요 (v2부터는 장르마다 봇 하나라 `bot` 칸이 없는 게 기본). `bot` 칸 없이 같은 버전 봇이 여럿이면 에러를 내요.
- `llm`: 봇이 답할 때 쓴 LLM 이름. **선택 칸**이에요. MARKER는 이 값으로 DB의 `run.llm`을 채워요. 외부 봇은 안 줄 수도 있어요.
- `sources`: 봇이 답할 때 본 근거 조각. **선택 칸**이에요. 실제 공개 봇은 안 주는 경우가 많아서, 없으면 빈 목록 `[]`.
  - `chunk_id`는 봇 쪽 조각 번호예요 (예: `f07-p7-c1`). MARKER는 이 값을 그대로 저장해요 (DB `turn_source.bot_chunk_ref`).
  - `text`는 봇이 줄 때만 있어요 (우리 korag 시험용 봇은 줌). MARKER는 `text` 없이도 채점할 수 있어야 해요.

## 판정 (④ 채점이 만든다)

```json
{
  "questionId": "q48",
  "verdict": "hallucination",
  "judge": "jev",
  "score": 0.58,
  "escalated": true,
  "reason": "약관 제4조는 해외 의료비를 보상하지 않음",
  "evidenceChunkId": "doc1-p9-c3",
  "missingPoints": [],
  "flags": [],
  "clarifyCount": 0
}
```

- `verdict`: 아래 표에서 하나
- `judge`: `rule`(코드 규칙) · `jev`(TypeSafe AI의 Jev, [jev.md](jev.md)) · `llm`(LLM 심판)
- `score`: 판정을 얼마나 **확신하는지** (0~1). "답이 얼마나 맞았는지"가 아니에요. Jev의 확률도 이 칸에 들어가요.
- `escalated`: Jev가 애매해서 LLM으로 넘겼는지
- `missingPoints`: **부분 정답(`partial`)일 때** 문서에는 있는데 봇 답에서 빠진 내용 목록 (예: `["납입 면제 조건", "해지 환급금 계산법"]`). 리포트에서 맞은 부분 아래에 따로 보여 줘요. `partial`이 아니면 `[]`. DB에는 `verdict.missing_points`로 저장해요.
- `flags`: 판정과 따로 붙이는 경고 목록. 없으면 `[]`
  - `not_in_bot_sources`: 답은 맞았는데 봇이 본 조각(`sources`)에는 근거가 없음 (찍어서 맞힘). 봇이 `sources`를 줄 때만 붙여요.
  - `judge_failed`: 판정 검사를 두 번 다 통과하지 못함. 이때 `verdict`는 `null`이에요 ([judging.md](judging.md) "판정 검사").
  - `no_answer`: 봇 답이 비었거나 봇 호출이 실패함. 이때 `verdict`는 `missed`예요 (m0 rule.py). 채점기가 실패한 `judge_failed`와는 다른 경우예요.
- `clarifyCount`: 봇이 되물은 횟수 (0~3). 되묻기가 없었으면 `0`. m4 전 채점기는 늘 `0`이에요.
- `evidenceChunkId`: 판정의 근거가 된 **MARKER 문서 조각** id (예: `doc1-p9-c3`). 근거를 못 찾았으면 `null`.
  - 봇 조각 번호(`sources[].chunk_id`)가 아니에요. 같은 문서라도 봇과 MARKER가 각자 잘라서 번호가 다르고, 남의 봇은 번호를 안 주는 경우가 많아서 MARKER 번호로 통일해요. 봇 번호는 따로 DB `turn_source.bot_chunk_ref`에 저장해요.
  - m0(규칙)는 MARKER가 아직 문서를 직접 자르지 않아서 **임시로** 봇이 준 `chunk_id`를 넣어요. m4(근거 찾기)부터 MARKER 번호로 바꿔요. m1 ~ m3(검색 없이 채점)는 근거를 못 찾으면 `null`이에요.
  - LLM이 이 값을 쓰는 채점기(m1부터)는 **저장 전에 MARKER 문서 조각 목록에 실제로 있는 id인지 확인**해요. 없는 id면 지어낸 근거로 보고 판정 검사 실패로 처리해요.

### verdict 종류와 사람 라벨 대응

| verdict | 뜻 | 사람 라벨 |
| --- | --- | --- |
| `grounded` | 문서와 맞음 | 정답 |
| `unknown_ok` | 문서에 답이 없는 질문(함정)에 모른다고 잘 말함 | 정답 |
| `clarified` | 애매한 질문에 조건을 되묻고, 조건을 받은 뒤 맞게 답함 (예: "어떤 상품 말씀이세요?") | 정답 |
| `partial` | 맞았지만 일부가 빠짐 (예: 두 가지 중 하나만) | 부분 |
| `contradiction` | 문서와 **반대**로 말함 (다른 숫자 · 다른 연도를 가져옴) | 오답 |
| `hallucination` | 문서에 **없는** 내용을 지어냄 | 오답 |
| `missed` | 문서에 답이 있는데 모른다고 함 | 오답 |
| `duplicate` | 앞 질문과 같은 질문이라 채점에서 뺌 | (비교 안 함) |

- **사람 라벨은 정답 / 부분 / 오답 3가지예요.** 거절 · 되물음이 맞았는지는 질문 종류(`type`)로 구분돼서 사람 라벨에는 따로 넣지 않아요 (예: 함정 질문에 잘 거절 = 정답, 답이 있는 질문에 거절 = 오답). DB에 저장할 때는 `correct` / `partial` / `wrong`.

- `unknown_ok`는 함정 질문(`type: trap`)에만 써요. 답이 있는 질문에 모른다고 하면 `missed`예요.
- `clarified`는 애매한 질문(`type: ambiguous`)에만 써요. 애매한 질문에 되묻지 않고 답했을 때는 이렇게 봐요.
  - 경우를 **모두** 나눠서 맞게 답함 → `grounded`
  - 하나만 골라서 답함 → `partial`
  - 틀린 값을 말함 → `contradiction` · `hallucination`
- 애매한 질문에 되물은 뒤에는 **조건을 받고 한 마지막 답**을 채점해요.
  - 맞게 답함 → `clarified`
  - 일부만 맞음 · 틀림 → `partial` · `contradiction` · `hallucination` (되물은 것만으로는 맞음이 아니에요)
  - 되묻기 3번이 지나도 답이 없음 → `missed`
- 조건이 다 있는 질문(애매하지 않은 질문)에 되묻기만 하고 답하지 않으면 `missed`예요 (답이 있는데 안 함). 되물은 뒤 결국 답했으면 그 답을 보통처럼 채점해요.
- 규칙 채점(m0)처럼 `contradiction`과 `hallucination`을 구분하기 어려우면 `hallucination`으로 묶어도 돼요. 사람 라벨과 비교할 때는 둘 다 "틀림"이라 재현율 · 정밀도에는 영향이 없어요 (두 칸으로 접는 규칙은 [team-context.md](team-context.md) "MARKER 채점기 지표").
