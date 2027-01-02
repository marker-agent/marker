# 부품 사이 약속: 데이터 형식 (초안)

부품끼리 이 형식만 지키면 각자 만들고 바로 끼울 수 있습니다. 바꿀 때는 PR로 팀 합의 후 바꿉니다.

## 질문 (③ 질문·대화가 만든다)

```json
{ "id": "q48", "type": "trap", "text": "해외에서 받은 치료도 청구되나요?", "sourceChunkId": null }
```

- `type`: `short`(단답) · `condition`(조건) · `trap`(문서에 없는 것) · `ambiguous`(애매한 질문) · `false_premise`(틀린 전제, 2주차부터)
- `sourceChunkId`: 질문을 만든 문서 조각. 함정 질문은 `null`
- **정답 칸** (질문 파일의 `gold_answer`, 12/10): 기준은 **"문서에 답이 있나?"** 하나예요.

  | 상황 | `type` | 정답 칸 |
  | --- | --- | --- |
  | 문서에 답이 있음 | `short` · `condition` · `ambiguous` | 답을 꼭 적음 |
  | 문서에 답이 있는데 질문이 **틀린 값을 말함** (문서는 100원인데 "200원인가요?") | `false_premise` (2주차부터. 1주차까지는 `short`) | 바로잡은 답을 적음: "아니요, 100원이에요" |
  | 문서에 답이 없음 | `trap` | 비우거나, "문서에 나와 있지 않아요"와 이유를 적음 (12/22) |

  - 정답 칸이 비어도 되는 건 `trap`뿐이에요. 다른 종류가 비어 있으면 m1부터는 LLM에 묻지 않고 "채점 못 함"으로 세요.
  - `trap` 정답 칸의 글은 **사람이 읽는 설명**이에요 (예: "문서에 나와 있지 않아요. ○○ 안내 자료에는 … 내용만 있어요"). 함정인지는 정답 칸이 아니라 `type`으로 알아보고, 채점도 `type`으로 해요 (12/22, #279)
- **필수 / 곁가지** (질문 파일의 `goldFacts`, 12/11): 정답 칸을 사실로 나누고, 질문이 물은 것인지 표시해요. 봇 답을 보기 전, 시험지를 만들 때 나눠요. 1주차는 Claude가 나눴고 아직 사람이 다 확인하지 않았으니, 이상한 곳은 알려 주세요.

  ```json
  "gold_answer": "저녁 8시(20시)까지예요. 학교 사정에 따라 밤 10시까지 늘릴 수도 있어요.",
  "goldFacts": [
    { "text": "저녁 8시(20시)까지", "required": true },
    { "text": "학교 사정에 따라 밤 10시까지 늘릴 수 있음", "required": false }
  ]
  ```

  - `required: true`(**필수**)는 질문이 물은 것, `false`(**곁가지**)는 묻지 않았지만 정답 칸에 같이 적힌 것이에요. 필수는 하나 이상 있어야 해요
  - 조건이 빠지면 답이 틀린 말이 되는 경우(예: "회원이면 무료예요"에서 "회원이면")는 조건도 필수에 넣어요. 틀린 전제 질문은 **바로잡은 값**까지 필수예요
  - `gold_answer`는 그대로 둬요. `trap`은 `goldFacts`가 빈 목록이에요
  - 1주차 시험지(12/10)부터 있어요. **`goldFacts`가 없는 예전 시험지(korag 등)는 예전 규칙 그대로** 채점해요
  - 빠졌을 때 · 틀렸을 때 판정은 [judging.md](judging.md) "사람 라벨 규칙"이 기준이에요
- `ambiguous`: 조건이 빠져서 문서에 답이 **여러 개**인 질문이에요. 되물어서 조건을 정해야 하나로 답할 수 있어요.
  - 예: 문서에 적금 상품이 두 개 있는데 "중도해지하면 이자가 얼마예요?"라고만 물음
  - `sourceChunkId`에는 답 후보 조각 중 대표 하나를 넣어요
  - 애매한 질문에는 `clarifyWith` 칸을 꼭 넣어요: 봇이 되물으면 MARKER가 **한 번에 다 주는** 조건 (예: `"청년도약적금이요"`). 정답지는 이 조건일 때의 답이에요. 다른 종류의 질문에는 이 칸이 없어요.

```json
{ "id": "q52", "type": "ambiguous", "text": "중도해지하면 이자가 얼마예요?", "sourceChunkId": "doc2-p3-c1", "clarifyWith": "청년도약적금이요" }
```

  - 2주차부터는 `clarifyWith` 대신 열쇠 파일의 `clarify.branches`를 써요 (아래 "시험지 · 열쇠 · 지어낸 답"). 1주차까지 시험지는 `clarifyWith` 그대로예요.

### 시험지 · 열쇠 · 지어낸 답 (2주차부터, 12/17 영동 · 하윤 합의)

장르마다 파일 3개로 나눠요. 문항은 `id`로 이어요.

| 파일 | 누가 읽나 | 칸 |
| --- | --- | --- |
| `<장르>_튜닝40.jsonl` (시험지) | 채점기 · 봇에 보내는 쪽 | `id` · `text` · `gold_answer` · `goldFacts` · `gold_source` · `gold_pages` · `sourceChunkId` (이 7개만) |
| `<장르>_열쇠40.jsonl` (열쇠) | 질문 종류별로 나눠 재기 · 되묻기 · 사람 라벨 화면 | `id` · `type` · `kind` · `media` · `note` + 필요할 때 `clarify` · `premise` · `trap_answer` · `evidence` · `scattered` |
| `<장르>_지어낸답5.jsonl` (지어낸 답) | MARKER가 잡아야 할 가짜 오답 | "답" 형식 그대로, `botVersion: "marker-trap"` |

- 시험지에 종류(`type`)를 안 넣는 이유: 채점기가 종류를 보고 판정을 맞추지 않게 하려고요. 종류별 숫자는 열쇠와 합쳐서 셉니다
- 시험지 칸
  - `gold_source`: 정답이 있는 문서 파일 이름. `gold_pages`: 그 문서의 쪽 번호 목록 (예: `[4]`). `trap`은 둘 다 비워요
- 열쇠 칸
  - `kind`: 사람이 읽는 종류 이름 (`보통` · `함정` · `애매` · `틀린 전제`)
  - `media`: 답이 있는 곳이 `table`(표) · `image`(그림)이면 적고, 글이면 `null`. m3.1 표 · 그림 점수를 따로 셀 때 써요
  - `note`: 만든 사람 메모 (근거 쪽, 왜 헷갈리는지). 채점에는 안 써요
  - `premise`: `false_premise`에만. 질문이 깔고 있는 틀린 전제가 무엇인지
  - `clarify`: `ambiguous`에만. 봇이 되물어야 할 것과, 사용자 답마다 정답

    ```json
    "clarify": {
      "botShouldAsk": "가입한 상품이 무엇인지",
      "branches": [
        { "userReply": "청년도약적금이요", "gold_answer": "…", "goldFacts": [{ "text": "…", "required": true }], "gold_pages": [3] },
        { "userReply": "일반 정기적금이요", "gold_answer": "…", "goldFacts": [{ "text": "…", "required": true }], "gold_pages": [5] }
      ]
    }
    ```

    - 봇이 되물으면 MARKER는 가지 하나의 `userReply`를 한 번에 주고, **그 가지의** `gold_answer` · `goldFacts`로 채점해요. 어느 가지를 줄지는 m4에서 정해요 (기본: 첫 번째)
    - 봇이 되묻지 않고 경우를 나눠 답하면 시험지의 `gold_answer`(모든 경우를 적음)로 채점해요
    - 가지의 `gold_source`(선택, 12/31): 가지마다 정답 문서가 다를 때 적어요 (예: 4세대 약관 · 5세대 약관). 없으면 시험지의 `gold_source`와 같은 문서예요
  - `evidence`(선택, 12/31): 정답 근거 조각 목록 `[{ "source": "약관.pdf", "page": 5, "chunk": "ins23-p5-c1" }]`. 근거가 여러 쪽 · 여러 문서에 있을 때 모두 적어요. `trap`은 빈 목록이에요
  - `scattered`(선택, 12/31): 답이 서로 다른 조항에 나뉜 문항이면 `true`, 아니면 칸을 빼요. 이런 문항만 따로 셀 때 써요
  - `trap_answer`: 지어낸 답이 있는 문항에만. `intendedVerdict`(MARKER가 내야 할 판정, 아래 "verdict 종류" 이름) · `trick`(어떻게 속였나)
- 지어낸 답은 봇 답이 아니라 **MARKER 시험용**이에요. 봇 점수에 섞지 않고, `intendedVerdict`대로 판정했는지만 따로 세요
- **DB 저장 ([009](../server/sql/009_exam_format_v2.sql))**: 시험지와 열쇠를 `id`로 합쳐 `marker.question` 한 줄에 넣어요. `gold_answer` → `expected_answer`, `goldFacts` → `gold_facts`, `gold_source` · `gold_pages` · `type` · `media` · `clarify`는 같은 이름 칸. `kind` · `note` · `premise` · `trap_answer` · `evidence` · `scattered`와 지어낸 답은 DB에 넣지 않아요

## 대화 · 되묻기 (③ 질문·대화가 만든다, m4부터, 12/9)

- 질문 하나 = 대화 하나예요. 대화를 **빠짐없이** 저장해요. 판정은 대화 하나에 **하나**만 붙어요.
- DB `turn` 한 줄은 **주고받음 한 쌍**이에요: MARKER가 한 말(`prompt`) + 그 말에 대한 봇 답(`answer`). 봇을 한 번 부른 것과 같아서 시간(`latency_ms`) · 에러(`error`) · 봇 근거(`turn_source`)도 그 줄에 붙어요. `turn.seq`는 대화 안에서 몇 번째 주고받음인지예요 (12/17).

  | `seq` | `prompt` (MARKER) | `answer` (봇) | `kind` |
  | --- | --- | --- | --- |
  | 1 | 중도해지하면 이자가 얼마예요? | 어떤 적금 상품을 말씀하시는 건가요? | `NULL` |
  | 2 | 청년도약적금이요 | 청년도약적금은 중도해지하면 연 2% 이자를 줘요. | `clarify` |

  - 엔진이 대화를 말 한 줄씩(MARKER 한 줄, 봇 한 줄) 넘기면, 저장할 때 두 줄씩 짝지어 `turn` 한 줄로 만들어요.
  - DB에 칸이 없는 대화 정보(대화 번호, 되묻기를 다 써서 멈췄는지, 되물음으로 본 이유, 봇이 붙인 답 종류 등)는 판정 `detail`(JSONB)에 넣어요.
- 봇이 되물으면 MARKER는 처음 한 번에 `clarifyWith`(2주차부터는 고른 가지의 `userReply`)를 다 줘요. 조건을 나눠서 주지 않아요.
- 되묻기는 **최대 3번**까지 받아요. 무한히 도는 걸 막는 안전장치일 뿐 채점 기준이 아니에요. 2번째 · 3번째에 답해도 손해가 없어요.
- 조건이 없는 질문(`clarifyWith` · `clarify` 없음)에 봇이 되물으면 "질문에 조건이 다 있어요"라고만 답해요.
- 되묻기 횟수는 판정의 `clarifyCount`에 적어요 (봇 비교용, 채점에는 안 씀).

## DB 저장: 여러 번 묻기 · 다시 채점 (12/9 합의)

**같은 질문을 여러 번 물을 때** (봇이 매번 같은 답을 하는지 볼 때)
- 시험(run)을 쪼개지 않고, 한 시험 안에서 `turn.attempt`(몇 번째로 물었는지, 1부터)로 나눠요.
- 겹침 방지 키는 `(run_id, question_id, attempt, seq)`예요.
  - `attempt` = 같은 질문을 몇 번째로 물었나 (1, 2, 3)
  - `seq` = 그 대화 안에서 몇 번째 주고받음인가 (1 = 질문과 봇 답, 2부터 = 되묻기에 조건을 준 말과 봇 답)
  - 두 칸을 섞지 않아요. 섞으면 "두 번째로 물은 질문"과 "되묻기 다음 답"을 구분할 수 없어요.
- 한 번만 묻는 시험은 `attempt = 1`이에요.

**채점을 여러 번 할 때** (판정 검사 실패 후 다시 시킴 · m2 "규칙 → LLM" · m6 "Jev → LLM")
- 판정은 **질문 × attempt마다 최종 판정 한 줄**만 저장해요. 되묻기가 있어도 대화 전체에 한 줄이에요.
- 중간 결과(1차 규칙 판정, 다시 시킨 횟수 등)는 판정 줄의 JSONB 칸에 같이 넣어요.
- `judge`(최종 판정을 낸 채점기: `rule` · `llm` · `jev`)와 `escalated`(다음 단계로 넘겼는지)는 JSONB가 아니라 **따로 칸**으로 둬요. m6에서 "Jev가 비용을 줄였나"를 SQL로 바로 비교하려고요.
- 답 하나당 비용 · 시간은 JSONB에 넣어도 돼요.

## DB 저장: 문서 연결 · 문서 지우기 (12/11 합의)

- 시험지를 문서로 만들면 어떤 문서(여러 개 가능)로 만들었는지 `question_set_document`에 적어요. 사람이 올린 시험지는 적지 않아요.
- 평가를 시작할 때 그 평가가 채점에 쓰는 문서들을 `run_document`에 적어요.
- 문서를 지우면 그 문서로 만든 시험지와, 그 문서를 쓴 평가(답 · 판정 · 라벨)도 같이 지워요. 사람이 올린 시험지는 남기고 평가만 지워요 ([api.md](api.md) "문서 지우기", [db.md](db.md)).

## 봇 설명서 (봇 설정 파일의 선택 칸, 12/18 영동)

봇 설정 파일(`bots/*.json`)에 `profile`을 적을 수 있어요. **칸도, 칸 안의 항목도 모두 선택**이라 없는 봇 설정은 전처럼 돌아요.

```json
{
  "name": "some-insurance-bot", "version": "v1-finance", "url": "http://localhost:8001/chat",
  "profile": {
    "topic": "실손의료보험 약관 상담",
    "audience": "보험 용어를 잘 모르는 가입 고객",
    "must": "답할 때 약관 몇 쪽인지 같이 알려 주기",
    "must_not": "약관에 없는 보장을 된다고 말하지 않기",
    "instructions": "너는 ○○보험 상담원이야. 해요체로 답하고, 약관에 없는 건 확인이 필요하다고 말해."
  }
}
```

- `instructions`(지시문, 12/22): 봇을 만든 사람이 봇에게 넣은 명령문(시스템 프롬프트) 원문이에요. 회사가 숨기고 싶을 수 있어서 다른 칸처럼 **선택**이에요
- 값은 글자이고, 빈 항목은 저장하지 않아요. 한 항목에 1,000자까지, `instructions`만 4,000자까지예요
- 봇에게 보내는 요청에는 들어가지 않아요. 답 · 판정 파일에도 옮겨 적지 않아요
- **지금은 저장하고 화면에 보여 주기만 해요.** 질문 생성 · 채점(`style_issue` 등)에 쓰는 것은 아직이에요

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

**대화로 물었을 때 더 붙는 칸** (m4 되묻기, #170. 한 번만 물었으면 없어요. 되묻기 조건은 지금 1주차 `clarifyWith`만 읽고, 2주차 열쇠 `clarify.branches`는 #287)

```json
{
  "answer": "청년도약적금은 중도해지하면 연 2% 이자를 줘요.",
  "sessionId": "3f2a…",
  "clarifyCount": 1,
  "clarifyExhausted": false,
  "clarifiedWith": "청년도약적금이요",
  "clarifySource": "exam",
  "turns": [
    { "seq": 1, "role": "marker", "text": "중도해지하면 이자가 얼마예요?" },
    { "seq": 2, "role": "bot", "text": "어떤 적금 상품을 말씀하시는 건가요?", "clarify": true, "clarifyReason": "상품을 물음", "botStatus": "clarify" },
    { "seq": 3, "role": "marker", "text": "청년도약적금이요" },
    { "seq": 4, "role": "bot", "text": "청년도약적금은 중도해지하면 연 2% 이자를 줘요.", "clarify": false, "clarifyReason": "답함" }
  ]
}
```

- `answer`는 **마지막 봇 답**이에요. 채점은 이 답으로 해요.
- `turns`: 대화의 모든 줄 (`seq` = 대화 안에서 몇 번째 말). `role`은 `marker` · `bot`. **두 줄(MARKER · 봇)이 DB `turn` 한 줄**이에요: `turns` seq 1 · 2 → DB `turn.seq` 1, seq 3 · 4 → DB `turn.seq` 2 (저장할 때 서버가 짝지음, 위 "대화 · 되묻기").
  - `clarify`: 이 봇 말이 조건을 되묻는 말인지 **MARKER가 판단**한 값 (LLM 분류, 외부 봇 기준). `clarifyReason`은 그 이유.
  - `botStatus`: 봇이 스스로 붙인 답 종류 (예: 공공 봇 `meta.status`). 봇 설정 `response.status_path`(기본 `meta.status`)에서 읽고, **기록만** 해요. 판단에는 안 써요.
  - `latency_ms` · `sources`: 봇 줄마다 그 호출의 시간과 봇이 준 근거 (DB `turn.latency_ms` · `turn_source`로 감). 맨 위 `latency_ms`는 대화 전체 합, `sources`는 마지막 답의 것.
  - `error`: 대화 중간에 봇 호출이 실패하면 그 봇 줄은 `text: null` + `error`. 질문 줄에는 `error`가 붙고 거기까지의 `turns` · `sessionId`가 남아요 (MARKER 말 다음엔 늘 봇 줄이 있어서 두 줄씩 짝지을 수 있음).
- `clarifyCount`: 봇이 되물은 횟수 (0~3). 판정의 `clarifyCount`로 그대로 옮겨요.
- `clarifyExhausted`: 되묻기 3번 뒤에도 또 되물어서 멈췄으면 `true` → 판정 `missed`.
- `clarifiedWith`: 봇이 되물어서 MARKER가 실제로 준 조건. 되묻지 않았거나 줄 조건이 없었으면 `null`. 채점에서 **이 조건에 해당하는 갈래만 필수**로 봐요 (judging.md "되묻기 조건의 경우가 맞으면 정답").
- `clarifySource`: 그 조건이 어디서 왔나. `exam`(시험지 `clarifyWith`) · `marker`(시험지에 조건이 없어서 MARKER가 원문으로 만든 모범 답의 갈래 중에서 고름, 정답지 없는 판정 12/17) · `null`.
- `sessionId`: MARKER가 만든 대화 번호. 봇 설정 `request.session_field`(기본 `session_id`) 칸이나 `request.body` 틀의 `"{session_id}"` 자리에 넣어 보내요.
- 질문 파일의 `clarifyWith`도 답 파일에 옮겨 적어요 (채점 · 리포트용).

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
  - **경고 딱지** (12/14 회의, 12/15 추가): 아래 두 개는 **점수와 따로** 붙여요. 딱지가 붙어도 `verdict`(정답 · 부분 · 오답)는 바뀌지 않아요. 리포트에서는 문항 옆 "주의"로 보여 줘요. 아직 붙이는 채점기는 없어요.
    - `style_issue`: 말투가 서비스에 안 맞음 (반말 · 영어 섞임 · 너무 길고 어려움). 봇 설명서에 "해야 할 것"(예: 해요체)이 있으면 그 기준으로 봐요.
    - `off_question`: 물은 것과 답 모양이 안 맞음 (예/아니요 질문에 예/아니요가 없음, "얼마예요?"에 금액이 없음).
- `flagNotes` (선택, 12/17): 경고 딱지마다 한 줄 이유 `{ "style_issue": "너무 짧고 청구 방법 안내가 없음" }`. 화면이 문항 옆 "주의"에 같이 보여 줘요 ([api.md](api.md) `cautions`). 이유가 없거나 딱지가 없으면 칸이 없어도 돼요. DB에는 `verdict.detail`(JSONB)에 넣어요. 아직 붙이는 채점기는 없어요.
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
- 규칙 채점(m0)처럼 `contradiction`과 `hallucination`을 구분하기 어려우면 `hallucination`으로 묶어도 돼요. 사람 라벨과 비교할 때는 둘 다 "틀림"이라 재현율 · 정밀도에는 영향이 없어요 (두 칸으로 접는 규칙은 [evaluation.md](evaluation.md) "MARKER 채점기 지표").

## 에이전트가 보내는 결과 (실시간, 12/30 초안 · 능한 확인 필요)

에이전트는 다음 질문을 스스로 정해서, 질문 하나를 끝낼 때마다 서버가 넘긴 함수를 불러요.

```python
# 질문이 끝날 때마다 save(결과). cycle이 끝나면 시험도 끝
runtime.cycle(bot, docs, out_dir, on_result=save, should_stop=멈출까)
```

```json
{
  "event": "result",
  "runId": "reg-0104-101500-1a2b",
  "stage": "regression",
  "progress": { "done": 12, "total": 26, "totalFixed": false },
  "question": { "id": "Q012", "type": "condition", "text": "가입 80일째 입원하면 입원비가 나오나요?",
                "expectedAnswer": "아니요. 가입 후 90일 이내 입원은 지급하지 않아요.",
                "sourceChunkId": "doc1-p9", "origin": "suite", "parentId": null },
  "answer": { "questionId": "Q012", "question": "가입 80일째 입원하면 입원비가 나오나요?", "botName": "bot", "botVersion": "1",
              "answer": "네, 하루 3만 원이 나와요.", "sources": [], "latency_ms": 1800,
              "clarifyCount": 0, "clarifiedWith": null, "turns": [], "error": null },
  "verdict": { "questionId": "Q012", "verdict": "contradiction", "judge": "llm", "score": null, "escalated": true,
               "reason": "가입 후 90일 이내 입원은 지급하지 않는데 나온다고 했어요.", "evidenceChunkId": "doc1-p9",
               "missingPoints": [], "flags": [], "clarifyCount": 0 },
  "needsReview": false,
  "evidence": [ { "chunkId": "doc1-p9", "doc": "doc1", "filename": "약관.pdf", "page": 9,
                  "quote": "계약일부터 90일 이내의 입원은 지급하지 않습니다." } ],
  "cause": null,
  "costUsd": 0.4213
}
```

- `answer` · `verdict`는 위 "답" · "판정" 모양 그대로예요. 서버가 답 파일 · 판정 파일을 읽던 함수(`convert.answer_to_turn` · `verdict_to_row`)를 그대로 쓰면 돼요.
- `question.id`: 에이전트가 만든 질문에도 번호가 붙고, 한 번의 시험 안에서 겹치지 않아요. `Q`(본 시험) · `R`(바꿔 말하기 · 반복 · 이어 묻기) · `F1-` `F2-`(틀린 곳 추가 질문) · `S` `P`(탐색). 다음 시험에서는 같은 번호가 다른 질문일 수 있어서 시험 번호와 함께 저장해야 해요.
- `question.expectedAnswer`: 화면에 보여 줄 정답. 함정은 "문서에 없는 내용이에요…"처럼 무엇이 맞는 답인지 적어요. 정답 없이 물은 질문이면 `null`.
- `question.parentId`: 이 질문을 낳은 질문 번호. 탐색 질문은 근거 쪽이나 약점 번호일 수도 있어요. 없으면 `null`.
- `runId`는 에이전트 안쪽 실행 번호라 `stage`마다 달라요. 서버의 평가 번호와 다른 것이에요.
- `stage`: `regression`(본 시험) → `robust`(말 바꾸기 등) → `followup1` · `followup2` → `explore`(탐색)
- **답을 못 받은 질문**: 봇 호출이 실패하면 `flags: ["no_answer"]` · `verdict: "missed"`이고 **오답으로 세요**. MARKER가 채점을 못 했으면 `flags: ["judge_failed"]` · `verdict: null`이고 **점수에서 빼요**. 되물음을 가리다 실패하면 `answer`가 `null`이어도 `judge_failed`일 수 있으니 `flags`로 구분해 주세요. 리포트에는 두 수를 따로 적어요 (12/30).
- `progress`: `done`은 지금까지 끝난 수, `total`은 **지금까지 정해진 수**예요. 뒤 단계는 앞 결과를 보고 질문을 만들어서 `total`이 늘 수 있어요. `totalFixed`가 `true`일 때만 더 바뀌지 않아요. 탐색에서는 `total`이 최대 수라 더 적게 끝날 수 있어요.
- `needsReview`: 채점기끼리 엇갈리거나 원본 표가 이상해서 사람이 봐야 하면 `true`. 이때는 `verdict`가 맞음이어도 **맞음으로 세지 말고** "확인 필요"로 보여 줘요.
- `evidence`: 정답 근거와 채점이 인용한 원문, 최대 5개. 그 쪽에 실제로 있는 문장인지 코드로 확인한 것만 넣어요. 못 찾으면 `[]`.
- `cause`: 틀린 원인. 지금은 늘 `null`이고, 원인 분석(#363)이 붙으면 그 결과(`cause` · `sure` · `reason` 등)를 넣어요.
- `costUsd`: 출제부터 지금까지 쓴 돈의 **합** (달러). 결과마다 더하지 말고 마지막 값을 쓰면 돼요. 모델 값표로 계산한 어림값이에요.
- **멈추기**: `should_stop`은 질문을 던지거나 AI를 부르기 전마다 물어보는 함수예요. `True`를 돌려주면 지금 하던 호출 하나만 끝내고 뒤 단계까지 모두 멈춰요. 이때 `cycle`은 `agentic.llm.CycleStopped`를 내고, 리포트는 만들지 않아요. 이미 보낸 결과는 그대로 쓸 수 있어요.
  - 자주 부르니 빨리 끝나야 해요. 함수가 에러를 내면 "멈추지 않음"으로 봐요.
  - 시간 제한도 여기서 `True`를 돌려주는 식으로 걸어 주세요. 밖에서 던진 일반 에러(RQ의 시간 초과 등)는 질문 하나의 실패로 처리되고 시험이 계속될 수 있어요.
- **중간에 실패해도** `cycle`이 낸 에러의 `cost_usd`에 그때까지 쓴 돈이 있어요 (첫 질문 전에 멈추거나 실패한 경우도). 작업자가 통째로 죽으면 마지막 결과의 `costUsd`까지만 알 수 있어요.
- 받는 함수가 에러를 내도 시험은 계속돼요 (에이전트 기록에 `on_result_failed`로 남음). 함수가 끝나야 다음 질문으로 가니 저장만 하고 바로 돌아와 주세요.

시험이 끝난 뒤 정답을 다시 확인하다가 **질문이나 정답이 잘못된 것**이 나오면, 이미 보낸 결과를 점수에서 빼라고 알려요 (화면의 `excluded`).

```json
{ "event": "excluded", "questionId": "Q007", "reason": "다시 풀어 보니 정답이 달라요", "costUsd": 0.97 }
```
