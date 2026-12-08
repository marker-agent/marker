# API 목록 (api.md)

화면(React)과 MARKER 서버(FastAPI) 사이 약속이에요. 질문 · 답 · 판정 칸은 [data-format.md](data-format.md), 저장은 [db.md](db.md)를 따라요. 화면 A~D는 노션 "화면 설계서" 기준이에요.

## 1. 공통

- 기본 주소 `/api`, JSON으로 주고받아요. 문서 업로드만 파일(`multipart/form-data`)이에요.
- 칸 이름은 **camelCase** (data-format.md와 같게). DB는 snake_case라서 서버가 바꿔 줘요.
- **오래 걸리는 일**(봇에 질문 · 채점 · 질문 만들기 · 문서 자르기)은 작업 큐로 보내요. 서버는 바로 `202`와 id를 돌려주고, 진행은 GET이나 WebSocket으로 봐요.
- 실시간: WebSocket `/ws/runs/{runId}`
- 로그인: W2에 정해요. 정해지면 `Authorization: Bearer <토큰>`.
- 에러 모양

```json
{ "error": { "code": "bot_unreachable", "message": "봇 주소에 연결하지 못했어요" } }
```

| 상태 코드 | 언제 |
| --- | --- |
| 200 / 201 | 조회 성공 / 만들기 성공 |
| 202 | 작업 큐에 넣음 (결과는 나중에) |
| 400 | 보낸 칸이 틀림 |
| 401 / 403 | 로그인 안 함 / 권한 없음 |
| 404 | 없는 id |
| 409 | 이미 있음 (DB UNIQUE, 예: 같은 봇 이름 · 버전) |
| 502 | 평가 대상 봇이 응답 안 함 · 에러 |

- 진행 상태 값 (`run.status`, `judge_run.status`): `queued` · `running` · `done` · `failed`

## 2. 목록

### A. 봇 등록 (프로젝트 · 봇 · 문서 · 시험지)

| Method | URL | DB 표 | 설명 |
| --- | --- | --- | --- |
| POST | `/api/projects` | project | 프로젝트 만들기 |
| GET | `/api/projects` | project | 프로젝트 목록 |
| POST | `/api/projects/{projectId}/bots` | bot | 평가 대상 봇 등록 |
| GET | `/api/projects/{projectId}/bots` | bot | 봇 목록 |
| POST | `/api/bots/{botId}/test` | (저장 안 함) | 연결 시험: 질문 하나 보내 보고 받은 답을 그대로 보여 줌 |
| POST | `/api/projects/{projectId}/documents` | document | 근거 문서 등록 (파일 · URL). 자르기 · 임베딩은 뒤에서 → `202` |
| GET | `/api/documents/{documentId}` | document, chunk | 문서 처리 상태 · 쪽 수 · 조각 개수 |
| POST | `/api/projects/{projectId}/question-sets` | question_set, question | 시험지 올리기 (질문 JSON · JSONL) |
| POST | `/api/projects/{projectId}/question-sets/generate` | question_set, question | MARKER가 문서로 질문 만들기 (개수 · 유형 비율 · 만드는 모델) → `202` |
| GET | `/api/question-sets/{questionSetId}/questions` | question | 시험지 질문 목록 |

### B. 실시간 테스트

| Method | URL | DB 표 | 설명 |
| --- | --- | --- | --- |
| POST | `/api/runs` | run, judge_run | 평가 시작: 봇에 질문 → 답이 오는 대로 채점. `202` + `runId` · `judgeRunId` |
| GET | `/api/runs/{runId}` | run, turn | 진행 상태 (몇 개 중 몇 개) |
| WS | `/ws/runs/{runId}` | | 답 · 꼬리 질문 · 판정이 하나씩 올 때마다 보냄 |
| POST | `/api/judge-runs/{judgeRunId}/turns/{turnId}/rejudge` | verdict | 문항 하나 다시 채점 (같은 채점 안에서 판정을 덮어씀, `UNIQUE(judge_run_id, turn_id)`) |

### C. 채점 리포트 (사용자용)

리포트는 실행(run)이 아니라 **채점(judge_run)** 단위예요. 같은 답을 m0 · m1로 따로 채점하면 리포트도 둘이에요.

| Method | URL | DB 표 | 설명 |
| --- | --- | --- | --- |
| GET | `/api/judge-runs/{judgeRunId}/report` | verdict, turn, question | ① 메인 (틀린 답 비율 · 종합 점수 · 유형별 표 · 틀린 질문 목록) + ② 요약 한 줄 |
| GET | `/api/judge-runs/{judgeRunId}/turns/{turnId}` | turn, turn_source, verdict | 문항 상세: 봇 답 · 봇 근거 · 판정 · 이유 · 형광펜 근거(문서 · 쪽) · 빠진 내용 |
| POST | `/api/judge-runs/{judgeRunId}/retry` | verdict | **채점 못 한 답만** 다시 채점 (연결 실패: 타임아웃 · 429 · 5xx) → `202` |
| POST | `/api/turns/{turnId}/labels` | label | 사람 라벨 (`correct` · `partial` · `wrong`) |

### D. 봇 · 모델 비교 (개발자 화면 포함)

| Method | URL | DB 표 | 설명 |
| --- | --- | --- | --- |
| POST | `/api/runs/{runId}/judge-runs` | judge_run, verdict | 저장된 답을 **다른 채점기(m 버전)로 다시 채점** (봇에 다시 안 물음) → `202` |
| GET | `/api/compare?judgeRunIds=3,5,8` | verdict | 같은 시험지로 돈 채점끼리 비교 (봇 버전끼리, 채점기끼리) |
| GET | `/api/judge-runs/{judgeRunId}/dev` | verdict, label | ③ 개발자 숫자: 답 하나당 채점 시간 · 비용, LLM으로 넘긴 비율, 판정 실패 개수. 사람 라벨이 있으면 혼동행렬 · 재현율 · 정밀도 |

## 3. 주고받는 모양 (주요한 것)

**봇 등록** `POST /api/projects/{projectId}/bots` (연결 칸은 봇 연결 어댑터 설정과 같아요, marker #102)

```json
{
  "name": "korag-admin",
  "version": "v1-finance",
  "connector": "http",
  "endpoint": "https://bot.example.com/chat",
  "headers": { "Authorization": "Bearer ${SOME_BOT_KEY}" },
  "request": { "body": { "message": "{question}" } },
  "response": { "answerPath": "answer", "llmPath": "llm", "sourcesPath": "sources" }
}
```

- 키 값은 받지도 저장하지도 않아요. `${이름}`만 저장하고 실제 값은 서버 `.env`에 둬요.
- `connector`: `http`(REST API) · `web`(웹 위젯) · `adb`(앱). 지금은 `http`만.

**질문 만들기** `POST /api/projects/{projectId}/question-sets/generate`

```json
{ "name": "finance-auto-1", "documentIds": [1, 2], "count": 120,
  "typeRatio": { "short": 50, "condition": 40, "trap": 30 }, "model": "gpt-4o-mini" }
```

**평가 시작** `POST /api/runs`

```json
{ "botId": 2, "questionSetId": 1, "markerVersion": "m1" }
```

→ `202`

```json
{ "runId": 3, "judgeRunId": 7, "status": "queued" }
```

**진행 상태** `GET /api/runs/{runId}`

```json
{ "runId": 3, "status": "running", "total": 82, "answered": 40, "judged": 35,
  "startedAt": "2026-12-15T14:00:00+09:00" }
```

**WebSocket 메시지** (`event`: `answer` · `followup` · `verdict` · `progress` · `done` · `error`)

```json
{ "event": "verdict", "turnId": 41, "questionId": "q48", "type": "trap",
  "answer": "해외 치료비는 연 200만 원까지 보장됩니다.",
  "verdict": "hallucination", "judge": "jev", "score": 0.58, "escalated": true }
```

```json
{ "event": "followup", "turnId": 42, "questionId": "q51", "seq": 2,
  "prompt": "어떤 적금 상품 말씀이세요?" }
```

- `followup`: 꼬리 질문 · 되묻기 턴 (DB `turn.is_followup = true`, `seq` 2부터)

**리포트** `GET /api/judge-runs/{judgeRunId}/report`

```json
{
  "judgeRunId": 7, "runId": 3, "markerVersion": "m1",
  "bot": { "name": "korag-admin", "version": "v1-finance" },
  "summary": { "total": 82, "wrongRate": 0.21, "score": 0.74,
               "judgeFailed": 2, "notJudged": 1, "durationSec": 180, "costUsd": 0.09 },
  "byType": [ { "type": "trap", "total": 4, "wrong": 1 } ],
  "wrongTurns": [
    { "turnId": 41, "questionId": "q48", "question": "해외에서 받은 치료도 청구되나요?",
      "answer": "해외 치료비는 연 200만 원까지 보장됩니다.", "verdict": "hallucination",
      "reason": "약관 제4조는 해외 의료비를 보상하지 않음",
      "evidenceChunkId": "doc1-p9-c3", "missingPoints": [] }
  ]
}
```

- `wrongRate` · `score` 세는 법은 [team-context.md](team-context.md) "MARKER 채점기 지표" (`duplicate` · 판정 실패는 빼고, 부분 답은 +0.5).
- `judgeFailed`: 판정 검사에 두 번 걸린 답 (`verdict: null` + `judge_failed`). `notJudged`: 연결 실패로 판정을 아예 못 남긴 답. 둘은 따로 세요.
- 비용은 DB와 같이 `costUsd`. 원화는 화면에서 바꿔 보여 줘요.

## 4. 아직 정할 것

1. **봇 연결 설정 저장 위치**: DB `bot` 표에는 `endpoint`뿐이라 `connector` · `headers` · `request` · `response`를 담으려면 `bot.config JSONB` 칸이 필요해요 (넣는다면 003 SQL).
2. **로그인 방식** (W2)
3. **평가 시작 때 채점도 같이 시작할지** (이 초안은 같이 시작)
4. **비교는 같은 시험지끼리만 허용할지**
5. **화면 B "확정" 버튼의 뜻**: 사람 라벨 입력(`/labels`)인지, 따로 저장할 상태인지
6. **형식별(문단 · 표 · 이미지) 지표**: 질문 표에 형식 칸이 아직 없어요. 필요해지는 주에 칸과 리포트 `byFormat`을 같이 추가
7. **질문 만드는 모델 기본값**: MARKER 기본 LLM이 정해진 뒤 (team-context "아직 정할 것")
