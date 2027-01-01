# API 목록 (api.md)

화면(Next.js)과 MARKER 서버(FastAPI)가 **무엇을 주고받을지** 정한 약속이에요. 질문 · 답 · 판정 칸은 [data-format.md](data-format.md), 저장은 [db.md](db.md)를 따라요. 채점을 어떤 모델로 어떤 순서로 하는지는 여기 적지 않아요 ([judging.md](judging.md)).

## 1. 공통

- 기본 주소 `/api`, JSON으로 주고받아요. 문서 · 시험지 올리기만 파일(`multipart/form-data`)이에요.
- 칸 이름은 **camelCase**예요. DB는 snake_case라서 서버가 바꿔 줘요.
- **오래 걸리는 일**(봇에 질문 · 채점 · 질문 만들기 · 문서 처리)은 작업 큐로 보내요. 서버는 바로 `202`와 id를 돌려주고, 진행은 GET으로 봐요.
- 에이전트 평가(시험지 없이 시작)는 **질문 하나가 끝날 때마다 저장**해서 도는 동안에도 결과가 하나씩 보여요. 시험지로 하는 평가(m0)는 끝날 때 한 번에 저장해요.
- 진행 보기: 화면이 `GET /api/runs/{runId}`를 몇 초마다 다시 불러요(폴링). 실시간 WebSocket `/ws/runs/{runId}`는 **m6 뒤**에 만들어요 (12/17). m4 되묻기 · m6 주장 단위가 들어오면 진행 단계 모양이 바뀌고, 진행을 알리려면 엔진에 진행 콜백을 넣어야 해서예요.
- 목록은 배열을 그대로 돌려줘요. 없으면 빈 목록 `[]`, 값이 없는 칸은 `null`이에요.
- 진행 상태 값 (`status`): `queued` · `running` · `done` · `failed`. 평가에는 `stopped`(멈춤)도 있어요
- 경고 (`warnings`): 평가는 되지만 결과가 제한될 때 붙어요. 지금은 `no_documents`(근거 문서 없이 평가함) 하나예요.

| 상태 코드 | 언제 |
| --- | --- |
| 200 / 201 | 조회 성공 / 만들기 성공 |
| 202 | 작업 큐에 넣음 (결과는 나중에) |
| 204 | 지우기 성공 (돌려줄 내용 없음) |
| 400 | 보낸 칸이 틀림 |
| 401 / 403 | 로그인 안 함 / 권한 없음 |
| 404 | 없는 id |
| 409 | 이미 있음, 또는 지금 상태에서 할 수 없음 |
| 502 | 평가 대상 봇이 응답 안 함 · 에러 |
| 503 | 서버 쪽 DB · 작업 큐에 연결하지 못함 (잠시 뒤 다시) |

에러는 늘 이 모양이에요. 화면은 `code`로 나누고 `message`를 보여 줘요.

```json
{ "error": { "code": "bot_unreachable", "message": "봇 주소에 연결하지 못했어요" } }
```

| `code` | 상태 | 언제 |
| --- | --- | --- |
| `bot_unreachable` | 502 | 봇 주소에 연결하지 못함 |
| `documents_required` | 400 | 문서 없이 질문을 만들거나 에이전트 평가를 시작하려고 함 (다 읽은 문서가 하나도 없음) |
| `nothing_to_judge` | 400 | 문서도 정답도 없이 평가를 시작하려고 함 |
| `documents_not_ready` | 409 | 올린 문서를 아직 처리하는 중인데 평가나 질문 만들기를 시작하려고 함. 평가 시작에서는 막고 있어요. 고른 문서(`documentIds`)가 `failed`일 때도 이 코드예요 (`message`가 달라요) |
| `no_documents_not_confirmed` | 409 | 문서 없이 시작하는데 사용자가 확인하지 않음 |
| `delete_not_confirmed` | 409 | 같이 지워질 시험지나 평가가 있는데 사용자가 확인하지 않음 |
| `run_in_progress` | 409 | 평가가 돌아가는 중이라 지울 수 없음 |
| `document_not_found` | 404 | 그 id의 문서가 없음 |
| `document_already_exists` | 409 | 같은 프로젝트에 같은 파일이 이미 있음 |
| `unsupported_file_type` | 400 | 올린 파일이 PDF가 아님 |
| `storage_unavailable` | 503 | 서버 디스크에 파일을 쓰지 못함 |
| `different_question_set` | 409 | 시험지가 달라서 비교할 수 없음 |
| `invalid_request` | 400 | 보낸 칸이 틀림 (빠짐 · 숫자가 아님) |
| `marker_version_not_supported` | 400 | 보낸 `markerVersion`을 지금 서버가 채점할 수 없음 (안 보내면 서버 최신 채점기). 에이전트가 서버 코드에 아직 없는데 시험지 없이 시작해도 이 코드 |
| `project_mismatch` | 400 | 봇과 시험지가 다른 프로젝트에 있음 |
| `bot_not_connectable` | 400 | 봇 주소가 없거나 아직 안 되는 연결 방식 |
| `bot_config_env_not_allowed` | 400 | 봇 설정의 `${이름}`이 `BOT_`로 시작하지 않음 (서버 키가 새지 않게. `message`에 이름만, 값은 안 넣음) |
| `invalid_jsonl` | 400 | 시험지 파일의 JSON이 깨짐 (몇 번째 줄인지 `message`에) · UTF-8 아님 · 빈 파일 |
| `invalid_question` | 400 | 질문 한 줄이 틀림: `id` 빠짐 · `type`이 5가지 밖 · `text` 빔 · `clarifyWith` · `clarify`가 `ambiguous`가 아닌 질문에 있음 · `clarify`에 `botShouldAsk`가 비었거나 `branches`가 빈 목록 · `media` · `goldFacts` · `gold_pages` 모양 · DB 규칙(CHECK 등)에 안 맞는 줄 |
| `duplicate_question_id` | 400 | 시험지에 같은 `id`가 두 번 |
| `question_key_mismatch` | 400 | 시험지와 열쇠의 `id`가 안 맞거나 `type`이 다름 |
| `file_too_large` | 400 | 올린 파일 하나가 한도를 넘음 (시험지 5MB · 문서 50MB) |
| `source_chunk_not_found` | 400 | `sourceChunkId`가 MARKER 문서 조각에 없음 |
| `question_set_name_taken` | 409 | 같은 프로젝트에 같은 이름의 시험지가 있음 |
| `project_name_taken` | 409 | 같은 이름의 프로젝트가 있음 |
| `bot_version_taken` | 409 | 같은 프로젝트에 같은 이름 · 버전의 봇이 있음 |
| `bot_config_secret_not_allowed` | 400 | 봇 설정에 키를 `${BOT_이름}` 대신 그대로 적음 (`message`에 위치만, 예: `headers.Authorization`) |
| `bot_config_invalid` | 400 | 연결 시험에서 봇 설정 모양이 틀림 (헤더 · 키 이름) |
| `bot_env_missing` | 400 | `${BOT_이름}`의 값이 서버 `.env`에 없음 (`message`에 이름만) |
| `bot_error` | 502 | 봇이 4xx 에러로 답함 (`message`에 상태 번호만) |
| `bot_bad_response` | 502 | 봇 답에서 `answerPath` 칸을 찾지 못함 |
| `bot_not_found` · `question_set_not_found` · `run_not_found` · `project_not_found` | 404 | 그 id의 봇 · 시험지 · 평가 · 프로젝트가 없음 |
| `db_unavailable` | 503 | 서버가 DB에 연결하지 못함 |
| `not_found` | 404 | 없는 주소를 부름 (없는 id는 위의 `…_not_found`) |
| `method_not_allowed` | 405 | 그 주소에서 안 되는 방법으로 부름 (예: `GET`만 되는데 `POST`) |
| `internal_error` | 500 | 서버 코드 문제 등 예상 못 한 에러 |
| `queue_unavailable` | 503 | 작업 큐(Redis)에 연결하지 못함. 평가는 `failed`로 남음 |

- 에러 `message`에는 접속 주소 · 키 · 에러 원문을 넣지 않아요 (#202 · #204).

## 2. 목록

"나중"은 첫 화면에 없어도 되는 것이에요.

### A. 내 봇 · 봇 등록

| Method | URL | DB 표 | 설명 | 언제 |
| --- | --- | --- | --- | --- |
| POST | `/api/projects` | project | 프로젝트 만들기 | 먼저 |
| GET | `/api/projects` | project | 프로젝트 목록 | 먼저 |
| POST | `/api/projects/{projectId}/bots` | bot | 봇 등록 | 먼저 |
| GET | `/api/projects/{projectId}/bots` | bot | 봇 목록 | 먼저 |
| POST | `/api/bots/{botId}/test` | (저장 안 함) | 연결 시험: 질문 하나를 보내고 받은 답을 그대로 보여 줌 | 먼저 |
| POST | `/api/projects/{projectId}/documents` | document | 근거 문서 올리기 (지금은 PDF 파일만, URL은 나중) → `202` (아래 "문서 올리기") | 먼저 |
| GET | `/api/projects/{projectId}/documents` | document | 문서 목록. 문서가 없으면 경고창을 띄우는 데 써요 | 먼저 |
| GET | `/api/documents/{documentId}` | document, chunk | 문서 하나의 처리 상태. 아래 "문서 목록"의 한 줄과 같은 칸 | 먼저 |
| DELETE | `/api/documents/{documentId}` | document, chunk, question_set, run | 문서 지우기. 그 문서로 만든 시험지와 평가도 같이 지워요 (아래 "문서 지우기") | 먼저 |
| POST | `/api/projects/{projectId}/question-sets` | question_set, question | 시험지 올리기 (JSONL) | 먼저 |
| POST | `/api/projects/{projectId}/question-sets/generate` | question_set, question | 문서로 질문 만들기 → `202` | 먼저 |
| GET | `/api/question-sets/{questionSetId}/questions` | question | 시험지 질문 목록 | 먼저 |

### B. 실시간 테스트

| Method | URL | DB 표 | 설명 | 언제 |
| --- | --- | --- | --- | --- |
| POST | `/api/runs` | run, judge_run | 평가 시작. 채점도 같이 시작해요 → `202` | 먼저 |
| GET | `/api/runs/{runId}` | run, turn, verdict | 진행 상태와 화면 숫자. 화면이 몇 초마다 다시 불러요 | 먼저 |
| GET | `/api/runs/{runId}/turns` | question, turn, verdict | 질문마다 상태 (맞음 · 틀림 · 확인 필요 · 채점 중 · 대기). 에이전트 평가는 도는 동안에도 하나씩 늘어나요 (아래 "질문마다 지금 상태") | 먼저 |
| WS | `/ws/runs/{runId}` | | 답 · 이어진 대화 · 판정이 나올 때마다 보냄 | 나중 (m6 뒤) |
| POST | `/api/judge-runs/{judgeRunId}/turns/{turnId}/rejudge` | verdict | 문항 하나 다시 채점 (앞 판정을 덮어씀) → `202` | 먼저 |
| DELETE | `/api/runs/{runId}` | run, turn, judge_run, verdict | 평가 하나만 지우기. 문서와 시험지는 남아요. 돌아가는 중이면 `409 run_in_progress` | 먼저 |
| POST | `/api/runs/{runId}/stop` | run, judge_run | 평가 멈추기 (이어 하기는 안 돼요). 그때까지의 결과는 남아요 → `202` (아래 "멈추기") | 먼저 |
| POST | `/api/runs/{runId}/pause` · `/resume` | run | 멈췄다가 이어 하기. 상태 값에 `paused`가 늘어나요. 에이전트가 이어서 시작할 수 있어야 해요 | 나중 (m6 뒤) |

### C. 채점 리포트

리포트는 실행(run)이 아니라 **채점(judge_run)** 단위예요. 같은 답을 m0 · m1로 따로 채점하면 리포트도 둘이에요.

| Method | URL | DB 표 | 설명 | 언제 |
| --- | --- | --- | --- | --- |
| GET | `/api/judge-runs/{judgeRunId}/report` | verdict, turn, question | 점수 · 유형별 표 · 전체 문항 목록 (틀린 것부터) | 먼저 |
| GET | `/api/judge-runs/{judgeRunId}/turns/{turnId}` | turn, turn_source, verdict | 문항 상세: 대화 전체 · 봇 근거 · 판정 · 이유 · 형광펜 | 먼저 |
| POST | `/api/judge-runs/{judgeRunId}/retry` | verdict | **채점 못 한 답만** 다시 채점 → `202` | 먼저 |

### D. 비교

| Method | URL | DB 표 | 설명 | 언제 |
| --- | --- | --- | --- | --- |
| GET | `/api/projects/{projectId}/judge-runs` | judge_run, run | 내 평가 기록 (지난 채점 목록). "내 봇" 표와 비교할 봇 고르기에 같이 써요 | 먼저 |
| GET | `/api/compare?base={id}&target={id}` | verdict | 봇끼리 비교. 같은 시험지 · 같은 최종 채점기이고 봇 답만 달라요 | 먼저 |

**웹은 봇끼리만 비교해요 (12/18).** 웹의 채점기는 최종 채점기 하나(일단 만들어 보고 정함: m6, Jev 효용이 없으면 m5, 12/22)라서, 점수가 달라졌으면 봇이 달라진 거예요. 채점기를 바꿔 가며 비교하는 건 개발자가 `marker ui`(서버 없이 자기 PC)에서 해요.

| 비교 | 시험지 | 채점기 | 봇 답 | 어디서 |
| --- | --- | --- | --- | --- |
| 봇을 고쳐서 나아졌나 | 같음 | 같음 | 다름 | ✅ 웹 |
| 채점기를 고쳐서 나아졌나 | 같음 | 다름 | 같음 | `marker ui`에서 함 |
| 둘 다 바뀜 | 같음 | 다름 | 다름 | `marker ui`에서 함 |
| 시험지가 다름 | 다름 | | | ❌ `different_question_set` |

- 저장된 답을 다른 채점기로 다시 채점하기(예전 `POST /api/runs/{runId}/judge-runs`)와 `409 too_many_changes`는 서버에서 만들지 않아요. `marker ui`에서 해요.
- 문항 하나 다시 채점(B)과 채점 못 한 답 다시 채점(C)은 같은 채점기로 하는 거라 웹에 그대로 있어요.

### E. 개발자 화면

**서버에서 만들지 않아요. `marker ui`에서 해요 (12/18).** 개발자는 우리 서버 없이 자기 PC의 파일로 봐요.

| 예전에 적어 둔 API | 무엇 | 지금 |
| --- | --- | --- |
| GET `/api/judge-runs/{judgeRunId}/dev` | 시간 · 비용 · 판정 실패 수, 사람 라벨이 있으면 재현율 · 정밀도 | `marker ui`에서 함 |
| POST `/api/turns/{turnId}/labels` | 사람 라벨 | `marker ui`에서 함 (로컬 파일) |

## 3. 주고받는 모양

### 봇 등록 `POST /api/projects/{projectId}/bots`

```json
{
  "name": "korag-admin",
  "version": "v1-finance",
  "connector": "http",
  "endpoint": "https://bot.example.com/chat",
  "headers": { "Authorization": "Bearer ${BOT_SOME_KEY}" },
  "request": { "body": { "message": "{question}" } },
  "response": { "answerPath": "answer", "llmPath": "llm", "sourcesPath": "sources" },
  "profile": { "topic": "실손의료보험 약관 상담", "audience": "보험 용어를 잘 모르는 가입 고객",
               "must": "답할 때 약관 몇 쪽인지 같이 알려 주기", "must_not": "약관에 없는 보장을 된다고 말하지 않기",
               "instructions": "너는 ○○보험 상담원이야. 해요체로 답해." }
}
```

- 키 값은 받지도 저장하지도 않아요. `${이름}`만 저장하고 실제 값은 서버 `.env`에 둬요.
- `connector`: `http` · `web`(웹 위젯) · `adb`(앱). 지금은 `http`만 돼요.
- `profile`(봇 설명서, 12/22): 칸도 칸 안의 항목도 **모두 선택**이에요 (주제 · 대상도 선택). 항목과 글자 수는 [data-format.md](data-format.md) "봇 설명서"와 같아요 (`instructions` 지시문만 4,000자, 나머지 1,000자). 봇에게 보내는 요청에는 넣지 않아요.
- 모르는 칸을 보내면 `400 invalid_request`예요 (칸 이름을 잘못 적어도 조용히 버리지 않게, #264).
- 키를 `${BOT_이름}` 대신 그대로 적은 것 같으면 `400 bot_config_secret_not_allowed`예요 (`sk-…`, `Bearer 긴글`, 이름이 Authorization · key · token · secret · password · cookie인 칸에 `${...}`가 아닌 값). 봇 설명서는 봇에게 보내지 않아서 이 검사를 하지 않아요.
- 응답 `201`은 아래 봇 목록의 한 줄과 같아요. 같은 이름 · 버전이면 `409 bot_version_taken`이에요.

### 봇 목록 `GET /api/projects/{projectId}/bots`

```json
[ { "botId": 2, "projectId": 1, "name": "korag-admin", "version": "v1-finance", "connector": "http",
    "endpoint": "https://bot.example.com/chat", "headers": { "Authorization": "Bearer ${BOT_SOME_KEY}" },
    "request": { "body": { "message": "{question}" } },
    "response": { "answerPath": "answer", "llmPath": "llm", "sourcesPath": "sources" },
    "profile": { "topic": "실손의료보험 약관 상담" } } ]
```

- 헤더에는 `${이름}`만 있어요. 키 값은 서버 `.env`에만 있어요.

### 연결 시험 `POST /api/bots/{botId}/test`

```json
{ "question": "보험료는 얼마예요?" }
```

- `question`은 선택이에요 (2,000자까지). 안 보내면 "안녕하세요. 연결 시험이에요. 어떤 질문에 답할 수 있나요?"를 보내요.
- 한 번만 묻고 다시 묻지 않아요. 30초까지 기다려요. 저장하지 않아요.

```json
{ "question": "보험료는 얼마예요?", "answer": "보험료는 월 3만원이에요", "llm": "gpt-4o-mini",
  "sources": [ { "source": "상품.pdf", "page": 3, "chunkId": "c1", "text": null } ], "latencyMs": 1800 }
```

- 실패하면 `bot_unreachable` · `bot_error` · `bot_bad_response` · `bot_config_invalid` · `bot_env_missing` 중 하나예요 (위 에러 표).
- **배포 전에 꼭**: 지금은 서버가 아무 주소나 불러요. 내부망 주소(`localhost` · `10.x` · `169.254.x` 등)를 막아야 해요 (#264에 적힌 남은 위험).

### 프로젝트 `POST /api/projects` · `GET /api/projects`

- 만들기: `{ "name": "보험 상담" }` → `201 { "projectId": 1, "name": "보험 상담" }`. 같은 이름이면 `409 project_name_taken`이에요.
- 목록: `[ { "projectId": 1, "name": "보험 상담" } ]` (만든 순서)
- 프로젝트 이름은 지금 DB 전체에서 하나예요. 로그인이 생기면 사용자마다 따로 쓸 수 있게 바꿔야 해요.

### 문서 올리기 `POST /api/projects/{projectId}/documents`

- 폼 칸 `file`에 PDF 파일 하나를 보내요. 돌려주는 모양은 아래 "문서 목록"의 한 줄과 같아요 (`status`는 `queued`).
- 지금은 PDF만, 하나에 50MB까지예요. PDF가 아니면 `400 unsupported_file_type`, 50MB를 넘으면 `400 file_too_large`예요.
- 같은 프로젝트에 같은 파일이 이미 있으면 `409 document_already_exists`예요. 그 문서가 `failed`면 `409` 대신 같은 `documentId`로 처음부터 다시 처리해요 (`202`).
- URL로 올리기는 나중에 만들어요. 내부망 주소를 막는 일(#275)이 먼저예요.

### 문서 목록 `GET /api/projects/{projectId}/documents`

```json
[ { "documentId": 1, "filename": "약관.pdf", "pages": 24, "status": "done", "chunks": 38, "chunksDone": 0 },
  { "documentId": 2, "filename": "상품설명서.pdf", "pages": null, "status": "running", "chunks": null, "chunksDone": 0 } ]
```

- 문서는 **올릴 때 한 번만** 처리해요. 평가할 때마다 다시 하지 않아요. 지금은 글자 읽기 · 자르기까지 하면 `done`이에요. 임베딩은 꺼 두었고, 최종 채점기를 붙일 때 켤 예정이에요.
- 처리는 시간이 걸려요. 화면은 `status`로 진행을 보여 줘요. `done`이 될 때까지 "읽는 중"을 보여 주고 시작 버튼을 막아야 해요. 처리 중에 온 평가 시작 요청은 서버도 `409 documents_not_ready`로 막아요.
- `chunks`는 문서를 자른 조각 수, `chunksDone`은 그중 임베딩이 끝난 수예요. 지금은 임베딩을 꺼 두어서 `chunksDone`은 `done`이어도 `0`이에요. 진행 표시에 쓰지 않아요. 아직 글자를 읽는 중이면 `pages`와 `chunks`가 `null`이에요.
- `failed`면 그 문서를 지우거나 같은 파일을 다시 올려요. 다시 올리면 같은 `documentId`로 다시 처리해요. 글자가 하나도 없는 스캔 PDF는 다시 올려도 `failed`예요.

### 문서 지우기 `DELETE /api/documents/{documentId}`

문서를 잘못 올렸을 때 써요. 잘못된 문서로 낸 점수는 남겨도 믿을 수 없어서, **그 문서로 만든 시험지와 그 문서를 쓴 평가도 같이 지워요.**

같이 지워질 것이 있으면 바로 지우지 않고 개수를 알려 줘요 (`409`):

```json
{ "error": { "code": "delete_not_confirmed", "message": "이 문서로 만든 시험지 1개와 평가 2개도 같이 지워져요" },
  "willDelete": { "questionSets": 1, "runs": 2 } }
```

화면이 확인창을 띄우고, 사용자가 지우겠다고 하면 `?confirm=true`를 붙여 다시 보내요. 지우면 `204`예요.

| 상황 | 어떻게 |
| --- | --- |
| 같이 지워질 것이 없음 | 확인 없이 바로 지워요 |
| 여러 문서로 만든 시험지 · 평가 | 그중 하나만 지워도 시험지와 평가가 통째로 지워져요 |
| 사용자가 직접 올린 시험지 | 시험지는 남기고 그 문서를 쓴 평가만 지워요 |
| 그 문서를 쓰는 평가가 돌아가는 중 | `409 run_in_progress`. 끝난 뒤에 지울 수 있어요 |

- 문서 내용이 바뀐 것이라면(예: 약관 개정) 옛 문서를 지우지 말고 새 문서를 올려 새 시험지를 만들어요. 그래야 지난 결과가 남아요.

### 시험지 올리기 `POST /api/projects/{projectId}/question-sets`

- 파일은 한 줄에 질문 하나인 JSONL이고, 칸은 [data-format.md](data-format.md) "질문"을 그대로 써요 (`gold_answer` · `clarifyWith` 등). 2주차부터 시험지 · 열쇠가 나뉜 파일은 `id`로 합쳐서 올려요 ("시험지 · 열쇠 · 지어낸 답").
- 화면이 받을 때는 정답이 `expectedAnswer`예요 (DB `question.expected_answer`).
- 보내는 모양은 `multipart/form-data`예요 (#260).

| 폼 칸 | 내용 |
| --- | --- |
| `name` (필수) | 시험지 이름 (1~100자, 같은 프로젝트 안에서 겹치면 `409 question_set_name_taken`) |
| `split` | `tune`(기본) · `test` |
| `file` (필수) | 시험지 JSONL (1주차는 이 파일 하나) |
| `keyFile` | 2주차 열쇠 JSONL (선택). 있으면 시험지와 `id`로 합쳐요. 열쇠에서는 `type` · `media` · `clarify`만 가져와요 |

```json
{ "questionSetId": 1, "name": "finance-1", "total": 30, "withAnswer": 26 }
```

- `withAnswer`: 정답이 있는 질문 수. 함정(`trap`) 질문은 정답 칸에 설명을 적었어도 세지 않아요 (#279).
- 한 줄이라도 틀리면 아무것도 넣지 않아요 (한 트랜잭션).
- 사람이 올린 시험지는 문서와 잇지 않아요. 문서를 지워도 시험지는 남아요 (12/12).

### 시험지 질문 목록 `GET /api/question-sets/{questionSetId}/questions`

```json
[ { "questionId": "q12", "type": "short", "text": "보험금은 언제까지 청구할 수 있어요?",
    "expectedAnswer": "사고일부터 3년 이내", "goldFacts": [ { "text": "3년 이내", "required": true } ],
    "goldSource": "약관.pdf", "goldPages": [12], "sourceChunkId": null,
    "media": null, "clarifyWith": null, "clarify": null } ]
```

- 순서는 올린 순서예요. `questionId`는 시험지 파일의 `id`예요.
- `split=test` 시험지도 정답이 보여요. 웹 사용자가 자기가 올린 시험지라서예요 (12/22). 대신 **우리 팀 봉인 시험지는 팀 DB에 올리지 않아요.**

### 질문 만들기 `POST /api/projects/{projectId}/question-sets/generate`

```json
{ "name": "finance-auto-1", "documentIds": [1, 2], "count": 30,
  "typeRatio": { "short": 40, "condition": 30, "trap": 20, "ambiguous": 10 } }
```

### 평가 시작 `POST /api/runs`

```json
{ "botId": 2, "questionSetId": 1, "allowNoDocuments": false }
```

- `markerVersion`(선택): 안 보내면 서버의 **최신 채점기**로 채점해요. 사용자 화면은 보내지 않아요 (12/17, 사용자는 채점기 버전을 고를 일이 없음). 버전을 고르는 건 개발자 모드에서만이에요. 어떤 버전으로 채점했는지는 리포트 `markerVersion`에 남아요.

**시험지 없이 시작하기 (에이전트 평가).** `questionSetId`를 빼면 MARKER 에이전트가 문서로 출제부터 해요.

```json
{ "botId": 2, "documentIds": [1, 2] }
```

- `documentIds`(선택): 출제와 채점에 쓸 문서예요. 안 보내면 그 프로젝트의 다 읽은(`done`) 문서를 모두 써요. 그 프로젝트의 문서가 아니면 `404 document_not_found`, 아직 읽는 중이거나 `failed`면 `409 documents_not_ready`예요. `questionSetId`와 같이 보내면 `400 invalid_request`예요.
- 서버가 평가마다 질문을 담을 시험지를 하나 만들어요 (이름 `자동 출제 {runId}`). 이 시험지로 다시 평가를 시작할 수는 없어요 (`404 question_set_not_found`). 지난 채점 목록에는 `autoQuestionSet: true`로 나와요. **화면이 시험지를 고르게 할 때는 빼 주세요.**
- 시험지가 평가마다 달라서 에이전트 평가끼리는 아직 비교할 수 없어요 (`409 different_question_set`).

→ `202`

```json
{ "runId": 3, "judgeRunId": 7, "status": "queued", "warnings": [] }
```

- 시험지가 있든 없든, 그 프로젝트에 읽는 중인 문서가 있으면 `409 documents_not_ready`예요. `documentIds`를 보냈으면 고른 문서만 봐요.

문서가 없을 때:

| 시험지에 정답이 | 서버 | 화면 |
| --- | --- | --- |
| 있음 | `409 no_documents_not_confirmed` | "결과를 정확하게 측정할 수 없어요. 그래도 진행할까요?" → 진행하면 `allowNoDocuments: true`로 다시 보냄 |
| 없음 | `400 nothing_to_judge` | 시작을 막음 |

문서 없이 평가하면 **함정 질문과 정답이 빈 질문은 점수에서 빼요.** 문서가 없으면 정말 없는 내용인지, 답이 맞는지 확인할 수 없어요. 뺀 수는 `excluded`로 알려 줘요.

### 진행 상태 `GET /api/runs/{runId}`

```json
{ "runId": 3, "judgeRunId": 7, "status": "running",
  "total": 30, "totalFixed": false, "answered": 12, "judged": 12,
  "startedAt": "2026-12-15T14:00:00+09:00", "finishedAt": null,
  "needsReview": 1, "excluded": 0, "costUsd": null,
  "failReason": null, "stopReason": null, "stopRequested": false,
  "incomplete": null, "saveFailed": 0 }
```

- `total` · `totalFixed`: 에이전트는 앞 결과를 보고 질문을 더 만들어서 `total`이 늘 수 있어요. `totalFixed`가 `true`면 더 바뀌지 않아요. 출제하는 동안에는 `total`이 `0`이에요.
- `needsReview`(확인 필요) · `excluded`(점수에서 뺌): 본 시험에서 센 수예요. 둘 다 정답률의 분모에 들어가지 않아요.
- `costUsd`: MARKER가 쓴 돈이에요. 에이전트 평가는 질문이 끝날 때마다 늘어나고, 멈추거나 실패해도 그때까지 쓴 돈이 남아요. 첫 질문이 끝나기 전에는 `null`이에요.
- `failReason`: `failed`인 이유예요 (아래 표). `stopReason`: `stopped`인 이유예요. `user`(사용자가 멈춤) · `time_limit`(2시간이 지나 스스로 멈춤).
- `incomplete`: `done`이지만 덜 끝낸 이유예요. 예: `{ "reason": "budget_exceeded", "planned": 26, "graded": 12, "auditSkipped": true, "judgeFailed": 0, "skippedStages": ["audit"] }`. `planned` · `graded`는 본 시험의 수예요. 이유가 여럿이면 `reason`은 아래에서 먼저 나온 것 하나이고, 나머지는 다른 칸으로 알 수 있어요.
  - `budget_exceeded`: 본 시험을 하다가 예산이 떨어졌어요. 화면은 "예산이 떨어져 26개 중 12개만 채점했어요"처럼 보여 줘요.
  - `audit_budget_exceeded`: 본 시험은 끝났지만, 정답이 맞는지 다시 풀어 보는 단계를 예산이 없어 못 했어요. 잘못된 문항이 점수에서 안 빠졌을 수 있어요.
  - `judge_failed`: MARKER가 채점하지 못한 본 시험 문항이 있어요. 그 문항은 점수에서 빠져요.
  - `stage_skipped`: 본 시험 뒤에 못 한 단계가 있어요.
  - `auditSkipped`: 다시 풀어 보는 단계를 예산 때문에 못 했는지예요. 두 이유가 겹치면 `reason`은 `budget_exceeded`이고 이 값이 `true`예요. 예산이 아닌 이유로 못 했으면 `false`이고 `skippedStages`에만 나와요.
  - `judgeFailed`: 채점하지 못한 본 시험 문항 수예요. 리포트 `summary.judgeFailed`와 같은 수예요.
  - `skippedStages`: 아예 못 한 단계예요. `robust`(말 바꾸기 등) · `followup`(추가 질문) · `explore`(탐색) · `audit`(정답 다시 풀기). 일부라도 한 단계는 넣지 않아요. 앞의 셋은 정답률에 영향이 없어요.
- `saveFailed`: 끝까지 저장하지 못한 결과의 수예요. 1 이상이면 `failed`이고 이유는 `results_not_saved`예요. 저장된 결과는 그대로 볼 수 있어요.

| `failReason` | 뜻 |
| --- | --- |
| `results_not_saved` | 결과 일부를 DB에 저장하지 못함 |
| `worker_killed` · `stale_running` | 작업자가 중간에 죽음 · 2시간 40분이 지나도 안 끝남 |
| `bot_no_answer` | 본 시험에서 봇이 하나도 답하지 못함 |
| `judge_failed` | 본 시험에서 봇이 한 답을 MARKER가 하나도 채점하지 못함. 봇 오류가 섞여 있어도 같아요 |
| `stopped_midway` | 본 시험이 중간에 멈춤 |
| `budget_exceeded` | 본 시험의 첫 문항을 끝내기 전에 예산이 떨어짐 |
| `file_missing` | 올린 문서의 원본이 서버에 없음 |
| `bot_config_env_not_allowed` · `bot_not_connectable` · `queue_unavailable` | 위 에러 표와 같음 |
| `error: 종류` | 그 밖의 에러 (종류 이름만) |

- 시험지로 하는 평가(#202)는 **끝날 때 한 번에** 저장해요. 그래서 도는 동안에는 `answered` · `judged`가 `0`이고, `done`이 되면 채워져요. 화면은 도는 동안 "검사 중"만 보여 주고, 끝나면 리포트로 넘어가요.
- `startedAt`은 작업자가 평가를 집은 시각이에요. 아직 `queued`일 때만 요청한 시각이에요.
- `running`으로 2시간 40분이 넘으면 서버가 작업자가 멈춘 것으로 보고 `failed`로 바꿔요 (이유는 `stale_running`).
- 아래 칸은 나중에 더 줘요. 그 전까지는 칸이 없어요.

```json
{ "bot": { "botId": 2, "name": "korag-admin", "version": "v1-finance" }, "questionSetId": 1, "markerVersion": "m1",
  "counts": { "correct": 9, "partial": 2, "wrong": 1, "missed": 0, "judgeFailed": 0, "excluded": 0 },
  "correctRate": 0.75, "remainingSec": 180, "warnings": [] }
```

- `remainingSec`: 지금까지 걸린 시간으로 어림한 남은 시간이에요. 아직 모르면 `null`이에요.

### 멈추기 `POST /api/runs/{runId}/stop`

보내는 내용은 없어요. 돌려주는 값은 `202`예요.

```json
{ "runId": 3, "status": "running", "stopRequested": true }
```

- 아직 `queued`면 바로 `stopped`가 돼요.
- 도는 중이면 `running`인 채로 `stopRequested`가 `true`가 되고, 하던 호출 하나를 끝낸 뒤 `stopped`가 돼요. 화면은 그동안 "멈추는 중"을 보여 주면 돼요. 여러 번 눌러도 괜찮아요. 멈추기 직전에 평가가 끝나면 `done`이 될 수 있어요.
- 멈춘 평가도 그때까지의 결과를 리포트로 볼 수 있어요. 정답률은 끝낸 문항으로만 세요.
- 에러: `404 run_not_found` · `409 run_already_finished`(이미 끝남) · `409 stop_not_supported`(시험지로 하는 평가는 도는 중에 멈출 수 없음)

### 질문마다 지금 상태 `GET /api/runs/{runId}/turns`

- **에이전트 평가**: 질문이 하나 끝날 때마다 한 줄씩 늘어나요. 아직 안 물은 질문은 목록에 없어요 (에이전트가 그때그때 정해서).
- **시험지로 하는 평가**: 끝난 뒤에만 채워져요. 서버가 끝날 때 한 번에 저장해서(#202), 도는 동안에는 모든 질문이 `waiting`이에요.

```json
[ { "questionId": "q12", "attempt": 1, "turnId": 40, "type": "short", "question": "보험금은 언제까지 청구할 수 있어요?",
    "state": "judged", "grade": "wrong", "verdict": "contradiction", "evidence": { "documentId": 1, "filename": "약관.pdf", "page": 12 },
    "judge": "llm", "score": 0.91, "escalated": false, "clarifyCount": 0, "flags": [], "cautions": [], "latencyMs": 1800 },
  { "questionId": "q13", "attempt": 1, "turnId": 41, "type": "condition", "question": "입원 중 다른 병원으로 옮기면 입원 일수가 이어지나요?",
    "state": "judging", "grade": null, "verdict": null, "evidence": null,
    "judge": null, "score": null, "escalated": null, "clarifyCount": null, "flags": [], "cautions": [], "latencyMs": 2100 },
  { "questionId": "q14", "attempt": 1, "turnId": null, "type": "trap", "question": "실손보험을 두 개 들면 두 배로 받나요?",
    "state": "waiting", "grade": null, "verdict": null, "evidence": null,
    "judge": null, "score": null, "escalated": null, "clarifyCount": null, "flags": [], "cautions": [], "latencyMs": null } ]
```

- `state`: `waiting`(아직 안 물음) · `judging`(대화 중이거나 채점 중) · `judged`(채점 끝) · `needs_review`(확인 필요) · `failed`(봇 연결 실패 · 채점 실패) · `excluded`(점수에서 뺀 질문)
- 문항마다 아래 "에이전트 평가의 칸"이 더 있어요.
- "질문 종류별 진행"과 "문서별" 표는 화면이 이 목록에서 `type`과 `evidence.filename`으로 세요.
- `latencyMs`: 봇이 답하는 데 걸린 시간 (1000분의 1초)
- `judge` · `score`(채점기의 확신) · `escalated` · `latencyMs`는 개발자 화면의 질문 표에서 써요.
- 대화 내용은 "문항 상세"에서 받아요.

### 실시간 메시지 `WS /ws/runs/{runId}` (나중, m6 뒤)

**아직 만들지 않아요 (12/17).** 그때 쓸 모양을 미리 적어 둔 것이에요. 지금 화면은 `GET /api/runs/{runId}`로 진행을 봐요.

`event`는 `answer` · `followup` · `verdict` · `progress` · `done` · `error`예요. `progress`는 위 "진행 상태"와 같은 칸이에요.

봇이 첫 질문에 답함:

```json
{ "event": "answer", "turnId": 41, "questionId": "q48", "attempt": 1, "seq": 1, "type": "trap",
  "question": "해외에서 받은 치료도 청구되나요?",
  "answer": "해외 치료비는 연 200만 원까지 보장됩니다.", "latencyMs": 1800 }
```

대화가 이어짐:

```json
{ "event": "followup", "kind": "clarify", "turnId": 43, "questionId": "q52", "attempt": 1, "seq": 2,
  "prompt": "청년도약적금이요", "answer": "중도해지하면 기본 이율의 절반을 드려요." }
```

- `prompt`는 MARKER가 보낸 말, `answer`는 봇이 한 말이에요. 봇이 되물은 말은 바로 앞 순서(`seq` 1)의 `answer`에 있어요.
- `kind`: `clarify`(**되묻기**: 봇이 되물어서 MARKER가 조건을 줌) · `followup`(**꼬리 질문**: MARKER가 더 물음)
- `attempt`는 같은 질문을 몇 번째로 물었는지, `seq`는 그 대화 안에서 몇 번째 말인지예요.

판정이 나옴:

```json
{ "event": "verdict", "turnId": 41, "questionId": "q48", "attempt": 1,
  "grade": "wrong", "verdict": "hallucination", "judge": "llm", "score": 0.58, "escalated": false,
  "reason": "약관 제4조는 해외 의료비를 보상하지 않음",
  "evidence": { "documentId": 1, "filename": "약관.pdf", "page": 9 },
  "highlights": [ { "start": 8, "end": 18 } ],
  "clarifyCount": 0, "flags": [], "cautions": [] }
```

- 판정은 대화 하나에 하나예요. `turnId`는 그 대화의 첫 말(`seq` 1)이에요.
- `grade` · `cautions`는 아래 "판정 칸"을 보세요.
- `highlights`: `answer`에서 형광펜을 칠할 글자 위치예요. 0부터 세고 `end`는 포함하지 않아요. **위치를 모르면 `[]`**예요. m1 · m2는 판정 `detail.highlights`에 위치를 남겨요 (#300, [data-format.md](data-format.md)). API가 그 값을 넘겨주는 건 아직 안 해서 지금은 늘 `[]`이에요.
- 채점에 실패하면 `"verdict": null`, `"grade": null`, `"flags": ["judge_failed"]`예요.

### 에이전트 평가의 칸

질문마다 지금 상태 · 리포트 `turns` · 문항 상세에 똑같이 붙어요. 시험지로 한 평가에서는 비어 있어요 (`[]` · `null` · `false`).

```json
{ "evidenceList": [ { "documentId": 1, "filename": "약관.pdf", "page": 9,
                      "quote": "계약일부터 90일 이내의 입원은 지급하지 않습니다." } ],
  "stage": "regression", "needsReview": false, "excludedReason": null, "cause": null }
```

- `evidenceList`: 정답 근거와 채점이 인용한 원문, 최대 5개예요. 없으면 `[]`예요. `evidence`는 그중 첫 번째예요. 문장이 문서 조각 둘에 걸치면 `evidence.chunkId`가 `null`이고 `text`에는 그 문장만 들어가요.
- `stage`: `regression`(본 시험) · `robust`(말 바꾸기 등) · `followup1` · `followup2`(추가 질문) · `explore`(탐색). **점수는 본 시험만 세요.** 나머지는 목록에만 나와요.
- `needsReview`: 채점이 엇갈려 사람이 봐야 하는 문항이에요. `state`는 `needs_review`, `grade`는 `null`이에요. 맞음으로 세지 않아요.
- `excludedReason`: 시험이 끝난 뒤 질문이나 정답이 잘못된 것으로 나와 점수에서 뺀 이유예요. `state`는 `excluded`, `grade`는 `null`이에요.
- `cause`: 틀린 원인이에요. 원인 분석(#363)이 붙기 전까지 `null`이에요.

### 판정 칸: `grade` · `verdict` · `flags` · `cautions` (12/17)

화면의 판정 칩은 3칸(정답 · 부분 · 오답)이고, 세부 이름(8가지)은 작게 보여 줘요. 그래서 판정이 있는 곳에는 두 칸이 같이 와요.

| 칸 | 값 | 화면 |
| --- | --- | --- |
| `grade` | `correct` · `partial` · `wrong` · `missed` · `null`(채점 못 함) | 칩. `missed`(답이 있는데 모른다고 함)는 **오답** 칩으로 보여 줘요. `partial`은 "틀린 말 섞임"으로 보여 줘요 |
| `verdict` | data-format의 8가지 (`grounded` · `contradiction` …) | 칩 옆 작은 세부 이름 |

`grade`는 서버가 `verdict`에서 정해요 (DB에 따로 저장하지 않음). 사람 라벨 값(`correct` · `partial` · `wrong`)과 같은 이름이에요.

| `verdict` | `grade` |
| --- | --- |
| `grounded` · `unknown_ok` · `clarified` | `correct` |
| `partial` | `partial` |
| `contradiction` · `hallucination` | `wrong` |
| `missed` | `missed` |
| `duplicate` · `null` | `null` (점수에서 빠짐) |

경고는 두 칸으로 나눠요. **평가 전체** 경고인 `warnings`(`no_documents`)와 이름이 겹치지 않게 문항 경고는 `cautions`라고 불러요.

| 칸 | 무엇 | 화면 |
| --- | --- | --- |
| `flags` | data-format `flags` 그대로 (`judge_failed` · `no_answer` · `not_in_bot_sources` · `style_issue` · `off_question`) | 개발자 화면 |
| `cautions` | 그중 **경고 딱지**(`style_issue` · `off_question`)만, 이유와 함께 | 문항 옆 "주의" (점수와 따로) |

```json
"cautions": [ { "code": "style_issue", "note": "너무 짧고 청구 방법 안내가 없음" } ]
```

- `note`는 판정의 `flagNotes`(data-format)에서 가져와요. 이유가 없으면 `null`이에요. 지금은 딱지를 붙이는 채점기가 없어서 늘 `[]`이에요.

### 리포트 `GET /api/judge-runs/{judgeRunId}/report`

```json
{
  "judgeRunId": 7, "runId": 3, "markerVersion": "m1",
  "bot": { "botId": 2, "name": "korag-admin", "version": "v1-finance" },
  "questionSet": { "questionSetId": 1, "name": "finance-1" },
  "warnings": [],
  "summary": { "total": 30, "judged": 28, "correct": 19, "partial": 3, "wrong": 4, "missed": 2,
               "correctRate": 0.68, "score": 0.73, "wrongRate": 0.21,
               "needsReview": 0, "judgeFailed": 2, "notJudged": 0, "excluded": 0, "durationSec": 180, "costUsd": 0.013 },
  "byType": [ { "type": "trap", "total": 4, "correct": 3, "partial": 0, "wrong": 1, "missed": 0 } ],
  "turns": [
    { "turnId": 41, "questionId": "q48", "attempt": 1, "type": "trap",
      "question": "해외에서 받은 치료도 청구되나요?",
      "answer": "해외 치료비는 연 200만 원까지 보장됩니다.",
      "grade": "wrong", "verdict": "hallucination",
      "reason": "약관 제4조는 해외 의료비를 보상하지 않음",
      "highlights": [ { "start": 8, "end": 18 } ],
      "expectedAnswer": null,
      "evidence": { "chunkId": "doc1-p9-c3", "documentId": 1, "filename": "약관.pdf", "page": 9,
                    "text": "해외에서 발생한 의료비는 보상하지 않습니다." },
      "missingPoints": [], "clarifyCount": 0, "cautions": [] },
    { "turnId": 44, "questionId": "q50", "attempt": 1, "type": "short",
      "question": "입원비는 하루에 얼마까지 나와요?",
      "answer": "하루 3만 원까지예요.",
      "grade": "correct", "verdict": "grounded",
      "reason": "약관 제7조와 같음",
      "highlights": [],
      "expectedAnswer": "하루 3만 원까지",
      "evidence": { "chunkId": "doc1-p14-c2", "documentId": 1, "filename": "약관.pdf", "page": 14,
                    "text": "입원일당은 1일당 3만 원을 지급합니다." },
      "missingPoints": [], "clarifyCount": 0,
      "cautions": [ { "code": "style_issue", "note": "너무 짧고 청구 방법 안내가 없음" } ] }
  ]
}
```

- `correct` · `partial` · `wrong` · `missed`를 더하면 `judged`예요. `missed`는 답이 있는데 모른다고 한 것이에요.
- `correctRate` = `correct` ÷ `judged`. 화면의 **정답률**이에요. 부분 답은 맞은 것으로 세지 않아요.
- `score` = (맞음 + 부분 × 0.5) ÷ `judged` (팀이 정한 봇 종합 점수), `wrongRate` = (`wrong` + `missed`) ÷ `judged`. 세는 법은 [evaluation.md](evaluation.md) "MARKER 채점기 지표"를 따라요.
- `judgeFailed`는 판정 검사에 두 번 걸린 답, `notJudged`는 연결 실패로 판정을 못 남긴 답이에요. `excluded`는 문서 없이 평가해서 뺀 질문과 앞 질문과 겹쳐서 뺀 질문(`duplicate`)이에요. 에이전트 평가에서 나중에 뺀 문항도 `excluded`에 세요. `needsReview`는 확인 필요예요. 넷 다 점수에서 빼고, `judged`와 이 넷을 더하면 `total`이에요.
- 에이전트 평가의 `summary` · `byType`은 본 시험(`stage: regression`)만 세요. `turns`에는 모든 단계가 들어가요.
- 화면의 **오답**은 `wrong` + `missed`예요. 모른다고 한 것도 고쳐야 할 답이에요.
- `turns`에는 **채점한 문항이 전부** 들어가요 (12/17, 예전 `wrongTurns`). 순서는 오답 → 모른다고 한 답 → 부분 → 확인 필요 → 정답 → 채점 못 한 답 · 뺀 문항이에요. 화면은 `grade`로 전체 / 오답 / 부분 / 정답을 걸러요. 정답이지만 주의 딱지가 붙은 문항도 여기서 보여요.
- 부분 답은 `missingPoints`에 빠진 내용이 있어요.
- `evidence`: 형광펜 옆에 보여 줄 문서 내용이에요. 근거를 못 찾았으면 `null`이고, 그때는 화면이 `expectedAnswer`를 보여 줘요. 근거 찾기가 들어가기 전 채점기는 늘 `null`이에요.

### 문항 상세 `GET /api/judge-runs/{judgeRunId}/turns/{turnId}`

리포트 `turns`의 한 줄과 같은 칸에 아래 두 개가 더 있어요.

```json
{
  "conversation": [ { "seq": 1, "kind": null, "prompt": "중도해지하면 이자가 얼마예요?", "answer": "어떤 상품 말씀이세요?" },
                    { "seq": 2, "kind": "clarify", "prompt": "청년도약적금이요", "answer": "중도해지하면 기본 이율의 절반을 드려요." } ],
  "botSources": [ { "source": "상품설명서.pdf", "page": 3, "text": null } ]
}
```

### 지난 채점 목록 `GET /api/projects/{projectId}/judge-runs`

```json
[ { "judgeRunId": 7, "runId": 3, "botId": 2, "botName": "korag-admin", "botVersion": "v1-finance",
    "questionSetId": 1, "questionSetName": "finance-1", "autoQuestionSet": false, "markerVersion": "m1", "status": "done", "total": 30, "judged": 28,
    "correctRate": 0.68, "score": 0.73, "wrong": 4, "missed": 2, "needsReview": 0,
    "startedAt": "2026-12-15T14:00:00+09:00" } ]
```

### 비교 `GET /api/compare?base=5&target=7`

```json
{ "changed": "bot", "warnings": [],
  "base": { "judgeRunId": 5, "botVersion": "v1-finance", "markerVersion": "m1", "startedAt": "2026-12-12T14:00:00+09:00", "judged": 29, "correctRate": 0.59, "score": 0.66, "correct": 17, "partial": 4, "wrong": 6, "missed": 2 },
  "target": { "judgeRunId": 7, "botVersion": "v1.1-finance", "markerVersion": "m1", "startedAt": "2026-12-15T14:00:00+09:00", "judged": 28, "correctRate": 0.68, "score": 0.73, "correct": 19, "partial": 3, "wrong": 4, "missed": 2 },
  "byType": [ { "type": "trap", "total": 4, "baseCorrect": 1, "targetCorrect": 3, "baseWrong": 3, "targetWrong": 1 } ],
  "changedTurns": [
    { "questionId": "q12", "question": "보험금은 언제까지 청구할 수 있어요?",
      "baseGrade": "wrong", "targetGrade": "correct",
      "baseVerdict": "contradiction", "targetVerdict": "grounded", "result": "better" } ] }
```

- `changed`: 무엇이 달라졌는지. 웹은 봇끼리만 비교해서 늘 `bot`이에요
- `warnings`: 둘 중 하나라도 문서 없이 평가했으면 `no_documents`가 들어가요. 점수에 들어간 질문 수가 다를 수 있다고 화면에 알려 줘요.
- `baseWrong` · `targetWrong`: 화면의 오답과 같게 `wrong` + `missed`예요.
- `result`: `better`(좋아짐) · `worse`(나빠짐)

### 사람 라벨 `POST /api/turns/{turnId}/labels`

> **서버에서 만들지 않아요. `marker ui`에서 해요 (12/18).** 아래 모양은 참고로 남겨 둔 것이에요.

```json
{ "label": "wrong", "labeler": "dev-1", "round": 1, "note": "해외 보장 없음" }
```

### 개발자 숫자 `GET /api/judge-runs/{judgeRunId}/dev`

> **서버에서 만들지 않아요. `marker ui`에서 해요 (12/18).** 아래 모양은 참고로 남겨 둔 것이에요.

```json
{ "judgeRunId": 7, "markerVersion": "m1",
  "judgeConfig": { "model": "gpt-5.4-mini", "effort": "low",
                   "prompts": { "judge.system": "v1.3", "judge.type-note": "v1.0", "judge.user-template": "v2.0" } },
  "botMsP50": 1800, "botMsP95": 3200, "judgeMsAvg": 1900, "costUsd": 0.013, "escalatedRate": 0, "judgeFailed": 2,
  "labels": { "labelled": 28, "confusion": { "tp": 8, "fn": 1, "fp": 1, "tn": 18 }, "recall": 0.89, "precision": 0.89 } }
```

- `botMsP50` · `botMsP95`: 봇 답 시간. 절반이 이 안에 답했고, 100개 중 95개가 이 안에 답했다는 뜻이에요.
- 사람 라벨이 없으면 `labels`는 `null`이에요.
- `judgeConfig`는 DB `judge_run.config`를 그대로 보여 주는 칸이에요. 모델 이름은 여기에만 나와요.
- `judgeConfig.prompts`: 이 채점 실행이 쓴 프롬프트 이름 · 버전 (`agent/prompts/` 레지스트리, #197). 판정마다가 아니라 실행마다 한 번이에요. m2면 `"grep-warning.head": "v1.0"`이 더 붙어요. 채점기는 판정 파일 옆 `<out>.config.json`에 같은 값을 남겨요.

## 4. DB 반영됨 (#160)

| 칸 | DB |
| --- | --- |
| `kind` | `turn.kind` (`clarify` · `followup`, 첫 질문은 `null`) |
| 문서 `status` | `document.status`. `chunks` · `chunksDone`은 칸 없이 `chunk` · `chunk_embedding` 개수로 세요 |
| `highlights` | `verdict.detail`(JSONB)에 넣어요 |
| 시험지 ↔ 문서 | `question_set_document` 표. 문서를 지울 때 같이 지울 시험지를 여기서 찾아요 |
| 평가 ↔ 문서 | `run_document` 표. 평가를 시작할 때 그 평가가 쓰는 문서를 적어요. 문서를 지울 때 같이 지울 평가를 여기서 찾아요 |
| 사람 라벨 | `label` 표. 지우지 않고 두지만 **웹에서는 안 써요** (`marker ui`는 로컬 파일) |

## 5. 나중에 만들 것

첫 버전에는 넣지 않아요.

| 무엇 | 언제 |
| --- | --- |
| 로그인 | 배포 전. 정해지면 `Authorization: Bearer <토큰>` |
| 무료 횟수 (한 달 3번) 세기 · 남은 횟수 보여 주기 | 로그인이 생긴 뒤. 평가를 지워도 쓴 횟수는 돌아오지 않게 따로 세요 |
| 무료 문서 쪽수 제한 (제안: 100쪽까지) | 로그인이 생긴 뒤 |
| 형광펜 위치(`highlights`) 채우기 | 채점기가 틀린 위치를 알려 주는 MARKER 버전부터. 칸은 미리 둬요 |
| 실시간 진행 (WebSocket) | m6 뒤. 지금은 화면이 몇 초마다 다시 불러요 |
| 멈췄다가 이어 하기 | m6 뒤 (에이전트가 이어서 시작할 수 있어야 함). 멈추기는 돼요 |
| 웹 채점기가 m5 → m6처럼 바뀌면 예전 결과를 새 채점기로 다시 채점하는 기능 | 웹 채점기가 바뀔 때. 지금은 웹에 채점기가 하나라 없어요 |
