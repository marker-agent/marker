# server

MARKER API 서버예요. FastAPI이고, DB는 psycopg로 SQL을 직접 써요 (ORM 없음).

| 파일 | 하는 일 |
| --- | --- |
| `main.py` | 앱 만들기, `/api` 라우터 붙이기, 시작 · 종료 때 DB 연결 풀 열고 닫기 |
| `config.py` | 레포 맨 위 `.env`에서 설정 읽기 |
| `db.py` | DB 연결 풀 (`get_pool`로 꺼냄) |
| `worker.py` | 작업 큐 (RQ + Redis `REDIS_URL`). 큐 이름 · 시간 제한 상수, `enqueue_evaluation`, 작업자(`MarkerWorker`, `python -m server.worker`) |
| `tasks.py` | 작업자가 부르는 함수. `run_evaluation(run_id)`: 평가 하나를 뒤에서 끝까지 · `fail_stale_on_start()`: 오래된 running 정리 |
| `evaluation.py` | 평가 흐름: DB에서 봇 · 질문 읽기 → 엔진(`agent/`) 실행 → 결과 저장. DB 일과 엔진은 밖에서 넣음 |
| `documents.py` | 문서 처리 흐름: PDF 읽기 → 자르기 → 저장, 임베딩(따로, 기본 꺼짐). 원본을 두는 폴더(`UPLOAD_DIR`) · 조각 번호 |
| `documents_db.py` | document · chunk · chunk_embedding SQL, 문서 지우는 순서 (API와 작업자가 같이 씀) |
| `engine.py` | 엔진(`agent/pipeline/run.py`의 `run_pipeline`)을 고치지 않고 불러 씀. 지원 채점기 버전(`m0`) |
| `convert.py` | DB 줄 ↔ 엔진 모양 바꾸기 (순수 함수) |
| `runs_db.py` | run · judge_run · turn · verdict SQL (API와 작업자가 같이 씀) |
| `routes/health.py` | `GET /health`: DB에 `SELECT 1` |
| `routes/bots.py` | 프로젝트 · 봇 등록 · 봇 목록 · 연결 시험 (아래 "봇 등록") |
| `routes/documents.py` | 문서 올리기 · 목록 · 상태 · 지우기 (아래 "문서") |
| `routes/runs.py` | `POST /api/runs` (평가 시작) · `GET /api/runs/{runId}` (진행 상태) · `POST /api/runs/{runId}/stop` (멈추기) |
| `routes/results.py` | 결과 보기 (읽기만): 리포트 · 문항 상세 · 질문마다 상태 · 지난 채점 · 비교 (아래 "결과 보기") |
| `results_db.py` | 결과 보기 SQL (읽기만) |
| `report.py` | 결과 보기 계산 (순수 함수): `grade` 매핑 · 점수 세기 · 정렬 · 비교 |
| `sql/` | 표를 만들고 바꾸는 SQL (번호 순서대로, 001~). 설명은 [docs/db.md](../docs/db.md) |
| `tests/` | 서버 테스트 (가짜 DB로 돌아요) |

## 서버 실행 (레포 맨 위에서)

1. `uv sync` (처음 한 번)
2. 레포 맨 위 `.env`에 `DATABASE_URL` 넣기 (아래 "준비")
3. `uv run uvicorn server.main:app --reload`
4. 브라우저로 확인
   - http://127.0.0.1:8000/health → `{"status": "ok", "db": "ok"}`. DB에 못 붙으면 `503`과 `{"status": "error", "db": "down"}`
   - http://127.0.0.1:8000/docs → API 목록

테스트: `uv run pytest server/tests -q` (실제 DB · Redis 없이 돌아요)

## 평가 돌리기 (RQ + Redis)

평가(봇에 질문 → 채점 → 저장)는 오래 걸려서 서버가 직접 하지 않고 작업 큐(RQ)에 넘겨요. 작업자(worker)가 Redis 큐 `marker`에서 일을 꺼내 처리해요.
엔진 · DB 연결이 모두 동기 함수라 RQ 작업으로 그대로 넣어요 (12/18 Celery → RQ).

준비: Redis 켜기 (`docker compose up -d`), 레포 맨 위 `.env`에 `DATABASE_URL` · `REDIS_URL` (`REDIS_URL`이 없으면 `redis://localhost:26379/0`을 써요). 봇 설정의 `${이름}`(봇 키)도 같은 `.env`에서 읽어요.

터미널 두 개를 열어요 (둘 다 레포 맨 위에서).

| 터미널 | 명령 | 하는 일 |
| --- | --- | --- |
| 1 | `uv run uvicorn server.main:app --reload` | API 서버 |
| 2 | `docker compose up --build worker` | 작업자 (도커, 윈도 · 맥 · 리눅스) |

- **RQ 작업자는 윈도에서 직접 안 돌아요** (fork를 써요). 그래서 `docker-compose.yml`의 `worker` 서비스로 띄워요. `docker compose up -d`로는 안 뜨고(`profiles: worker`) 위처럼 따로 켜요.
- 리눅스 · 맥이면 도커 없이 직접 켜도 돼요: `uv run python -m server.worker` (또는 `uv run rq worker -w server.worker.MarkerWorker --url <REDIS_URL> marker`)
- 도커 작업자는 `.env`에서 `DATABASE_URL` · 봇 키(`BOT_...`)를 읽고, Redis는 compose 안의 `redis`를 써요. 컨테이너 안에서 내 PC는 `localhost`가 아니라 `host.docker.internal`이에요 (로컬 DB나 내 PC에 띄운 봇 주소를 쓸 때).
- 작업 코드(`server/tasks.py` · `evaluation.py` 등)를 고치면 작업자를 다시 만들어 켜야 해요: `docker compose up --build worker` (`--reload`는 API 서버에만 걸려요).
- 에이전트 평가는 2시간(`live.TIME_LIMIT`)이 지나면 스스로 멈춰요 (`stopped`). RQ의 제한 2시간 30분(`worker.EVALUATION_TIMEOUT`)은 마지막 안전장치예요. 시험지로 하는 평가에는 이 RQ 제한만 걸려요. 작업이 에러로 끝나면 RQ 실패 기록(`FailedJobRegistry`)에 30일 남아요 (`rq info --url <REDIS_URL>`로 볼 수 있어요).
- 같은 평가는 두 번 돌지 않아요. 작업자는 `queued`인 평가만 집어요.

확인: http://127.0.0.1:8000/docs 에서

1. `POST /api/runs` `{"botId": 2, "questionSetId": 1}` → `202` `{"runId", "judgeRunId", "status": "queued", "warnings": []}`
   - `markerVersion`은 빼도 돼요 (사용자는 채점기 버전을 고르지 않아요, 12/17). 빼면 서버 기본값 `DEFAULT_MARKER_VERSION`(`server/engine.py`, 지금 `m0`, 최종 채점기가 나오면 `m6`, Jev 효용이 없으면 `m5`)을 써요. 보냈는데 못 하는 버전이면 `400 marker_version_not_supported`
2. `GET /api/runs/{runId}` → `status`가 `queued` → `running` → `done`(또는 `failed`). `total`(질문 수) · `answered`(답 수) · `judged`(판정 수) · `startedAt` · `finishedAt`

평가 흐름 (작업자):

1. run · judge_run → `running`, `started_at`을 지금 시각으로 다시 찍음 (큐에 넣은 시각이 아니라 작업자가 집은 시각)
   - 봇 설정의 `${이름}`이 `BOT_`로 시작하지 않으면 엔진을 부르지 않고 `failed` (아래 "봇 키 이름 규칙")
2. DB 봇 줄(`endpoint` · `config`)로 엔진 봇 설정, 질문 줄로 엔진 질문을 만들어 임시 폴더에서 `run_pipeline` 실행 (질문 전부 묻기 → m0 채점)
3. 결과를 **한 트랜잭션으로** 저장: turn(attempt 1 · seq 1) · turn_source · verdict · run.llm · run_document(시험지를 만든 문서가 있을 때만)
4. 봇이 한 번이라도 답했고 끝까지 돌았으면 `done`. 하나도 못 답했거나 중간에 멈췄으면 받은 답까지 저장하고 `failed`. 그 밖의 에러면 저장 없이 `failed` (에러 원문은 응답에 안 넣고, 로그에는 에러 종류만). 실패 이유는 `judge_run.config`의 `fail_reason`에 짧게 적어요 (`bot_config_env_not_allowed` · `bot_not_connectable` · `queue_unavailable` · `stale_running` · `error: 에러 종류`)
5. `running`인 채로 **2시간 40분**(`runs_db.STALE_RUNNING_AFTER`)이 지나면 작업자가 죽은 것으로 보고 `failed`로 바꿔요. 작업자(`MarkerWorker`)가 켜질 때 한 번, 그리고 `GET /api/runs/{runId}`로 볼 때 그 평가가 오래됐으면 바꿔서 돌려줘요 (`fail_reason: stale_running`)

| 에러 `code` | 상태 | 언제 |
| --- | --- | --- |
| `invalid_request` | 400 | 보낸 칸이 틀림 (빠짐 · 숫자가 아님) |
| `marker_version_not_supported` | 400 | 지금 엔진이 못 하는 채점기 버전 (지금은 `m0`만) |
| `project_mismatch` | 400 | 봇과 시험지가 다른 프로젝트 |
| `bot_not_connectable` | 400 | 봇 주소(`endpoint`)가 없거나 아직 안 되는 연결 방식 (`http`만 돼요) |
| `bot_config_env_not_allowed` | 400 | 봇 설정에 `BOT_`로 시작하지 않는 `${이름}`이 있음. 메시지에는 이름만 (값은 안 넣음) |
| `bot_not_found` · `question_set_not_found` · `run_not_found` | 404 | 없는 id |
| `db_unavailable` · `queue_unavailable` | 503 | DB · Redis에 못 붙음 (작업을 못 넘기면 만든 run은 `failed`) |
| `internal_error` | 500 | 서버 코드 문제 · SQL 에러. 서버 로그의 `서버 에러: 종류 (파일:줄 함수)`에서 위치를 찾아요 |

### 봇 키 이름 규칙

봇 설정(주소 · 헤더 · 보내는 모양 전체)의 `${이름}`은 **`BOT_`로 시작하는 이름만** 써요 (예: `${BOT_KORAG_KEY}`). 규칙은 `server/convert.py`의 `ALLOWED_ENV_PREFIX` 한 곳이에요.
사용자가 헤더에 `${OPENAI_API_KEY}`를 적고 주소를 자기 서버로 하면 서버 `.env`의 키가 새어 나가서 막아요. 평가 시작 때(`400`) 한 번, 작업자가 엔진을 부르기 전에 한 번 더 봐요.

### 에이전트 평가 (시험지 없이 시작)

`POST /api/runs` `{"botId": 2}` 또는 `{"botId": 2, "documentIds": [1]}`. MARKER 에이전트(`agent/agentic`)가 문서로 출제부터 하고, **질문 하나가 끝날 때마다 저장**해요. 에이전트가 코드에 합쳐지기 전(#364)에는 `400 marker_version_not_supported`예요.

1. API가 빈 시험지 · run · judge_run을 만들고 문서와 이어요. 읽는 중인 문서가 있으면 `409 documents_not_ready`
2. 작업자가 원본 PDF를 `doc{문서 id} 이름.pdf`로 임시 폴더에 넣고 `runtime.cycle(..., on_result=…, should_stop=…)`을 불러요
3. 결과가 올 때마다 질문 · 답 · 판정 · 근거를 한 트랜잭션으로 저장해요 (`server/live.py`). 같은 결과가 또 와도 한 번만 저장해요
4. 저장에 실패하면 기억해 두었다가 다음 결과가 올 때, 그리고 시험이 끝난 뒤 세 번(1 · 5 · 15초 뒤) 다시 저장해요. 그래도 안 되면 `failed`(`results_not_saved`)예요
5. 작업자가 중간에 죽어도 그때까지 저장한 결과는 남아요. 작업 프로세스만 죽었으면 바로 `failed`(`worker_killed`), 컨테이너가 통째로 꺼졌으면 2시간 40분 뒤 `stale_running`이에요

- 채점기 이름은 `server/engine.py`의 `AGENT_MARKER_VERSION` 한 곳이에요 (지금 `m5`)
- 근거를 찾을 때 임베딩은 기본으로 꺼져 있어요 (BM25만). 켜려면 `.env`에 `AGENT_EMBED=1`을 적고 `docker compose up --build worker`로 다시 만들어요 (torch가 들어가 몇 GB)
- 작업자는 `data/uploads`의 원본을 읽어요 (문서 작업자와 같은 폴더). `.env`에 `OPENAI_API_KEY`가 있어야 해요. 평가 하나의 상한은 에이전트 기본값인 $3이에요
- 멈추기: 에이전트가 질문 · AI를 부르기 전마다 `live.StopCheck`에 물어요. 시간은 그때마다 보고, 사용자가 멈췄는지는 3초에 한 번만 DB를 봐요. DB를 못 보면 계속 돌아요

### 진짜 DB로 보는 테스트

`server/tests/test_live_db.py`는 SQL을 진짜 PostgreSQL로 봐요. 주소를 안 주면 건너뛰어요. **내 PC의 빈 DB에서만** 돌아요 (다른 주소면 멈춰요).

```
docker run --rm -d --name marker-test-db -e POSTGRES_USER=markeradminister -e POSTGRES_PASSWORD=test -e POSTGRES_DB=marker -p 127.0.0.1:25499:5432 pgvector/pgvector:pg16
MARKER_TEST_DATABASE_URL=postgresql://markeradminister:test@127.0.0.1:25499/marker uv run pytest -q server/tests/test_live_db.py
docker stop marker-test-db
```

아직 안 하는 것: WebSocket 실시간 진행, 문서 확인(`no_documents_not_confirmed` 등).

## 봇 등록

모양은 [docs/api.md](../docs/api.md) A · "봇 등록"을 따라요. `connector` · `headers` · `request` · `response`는 `bot.config`(JSONB) 한 칸에, `endpoint`는 따로 저장해요.

| API | 무엇 |
| --- | --- |
| `POST /api/projects` `{name}` | `201 {projectId, name}`. 같은 이름이면 `409 project_name_taken` |
| `GET /api/projects` | `[{projectId, name}]` (만든 순서) |
| `POST /api/projects/{projectId}/bots` | `201 {botId, projectId, name, version, connector, endpoint, headers, request, response}`. 같은 이름 · 버전이면 `409 bot_version_taken`, 없는 프로젝트 `404 project_not_found` |
| `GET /api/projects/{projectId}/bots` | 위 봇 모양의 목록 (만든 순서) |
| `POST /api/bots/{botId}/test` `{question?}` | 질문 하나를 봇에 보내고 `{question, answer, llm, sources, latencyMs}`. DB에 저장 안 해요. 한 번만 묻고 30초(`TEST_TIMEOUT_SEC`)까지 기다려요 |

- 키 값은 받지 않아요. `${이름}`은 `BOT_`로 시작해야 하고(`400 bot_config_env_not_allowed`), 키를 그대로 적은 것 같으면(`sk-…` · `Bearer 긴글` · 영어와 숫자가 섞인 24자 넘는 글 · 이름이 Authorization · key · token · secret · password · cookie인 칸에 `${이름}` 말고 다른 글) `400 bot_config_secret_not_allowed`. 메시지에는 위치(`headers.Authorization`)만 적어요.
- `profile`(봇 설명서, 선택): `topic` · `audience` · `must` · `must_not` · `instructions`, 모두 선택이고 글자예요. `instructions`는 4,000자, 나머지는 1,000자까지 받아요 (넘거나 모르는 칸이면 `400 invalid_request`). `bot.config.profile`에 저장하고, 항목마다 앞뒤 빈칸을 떼고 빈 항목은 빼요. 봇에게 보내는 요청에는 넣지 않아서 키 검사도 하지 않아요.
- 연결 시험 에러: `.env`에 이름이 없음 `400 bot_env_missing`(이름만), 봇이 응답 안 함 · 시간 초과 `502 bot_unreachable`, 봇이 4xx `502 bot_error`(상태 번호만), 답 칸이 없음 `502 bot_bad_response`. 주소 · 헤더 · 키 · 봇 에러 원문은 넣지 않아요.

## 시험지 올리기 · 질문 목록

| API | 무엇 |
| --- | --- |
| `POST /api/projects/{projectId}/question-sets` | `multipart/form-data`: `name`(필수) · `split`(`tune` · `test`, 기본 `tune`) · `file`(시험지 JSONL) · `keyFile`(2주차 열쇠 JSONL, 선택) → `201 {questionSetId, name, total, withAnswer}` |
| `GET /api/question-sets/{questionSetId}/questions` | 질문 목록. 정답은 `expectedAnswer` |

- 1주차 파일은 `file` 하나, 2주차는 시험지 + 열쇠를 `id`로 합쳐 한 줄로 넣어요 (`server/question_file.py`). 칸 매핑은 data-format "DB 저장 (009)"
- 함정(`trap`)의 정답 칸은 비우거나 "문서에 나와 있지 않아요"와 이유를 적어요. 이유는 `expectedAnswer`로 그대로 보여 주지만, `withAnswer`에 세지 않고 채점 엔진에도 넘기지 않아요 (함정인지는 `type`으로)
- 한 트랜잭션이라 하나라도 틀리면 아무것도 안 들어가요. 파일은 하나에 5MB까지 (`MAX_FILE_BYTES`)
- 400 `invalid_jsonl`(몇 번째 줄) · `invalid_question` · `duplicate_question_id` · `question_key_mismatch` · `file_too_large` · `source_chunk_not_found`, 404 `project_not_found`, 409 `question_set_name_taken`
- 사람이 올린 시험지는 문서와 잇지 않아요 (`question_set_document`는 질문 만들기에서만)

## 문서

모양은 [docs/api.md](../docs/api.md) "문서 목록" · "문서 지우기"를 따라요. [010 SQL](sql/010_document_progress.sql)의 칸을 써요 (AWS DB 반영 완료 2026-12-24). 로컬 DB를 따로 쓰면 010까지 돌려야 해요.

| API | 무엇 |
| --- | --- |
| `POST /api/projects/{projectId}/documents` | `multipart/form-data`의 `file` (PDF, 50MB까지) → `202`와 문서 한 줄 |
| `GET /api/projects/{projectId}/documents` | 문서 목록 (올린 순서) |
| `GET /api/documents/{documentId}` | 문서 하나의 처리 상태 |
| `DELETE /api/documents/{documentId}` | 같이 지워질 것이 있으면 `409 delete_not_confirmed` + `willDelete`, `?confirm=true`면 지우고 `204` |

작업자 켜기 (평가 작업자와 따로예요. 큐 이름 `marker-documents`):

- 도커: `docker compose up --build document-worker` (임베딩 부품은 안 들어가요, 약 1.8GB)
- 리눅스 · 맥에서 직접: `uv run --extra pymupdf python -m server.worker documents`
- 원본은 `data/uploads/{documentId}.pdf`에 둬요 (git에 안 올라감). **API 서버와 문서 작업자가 같은 폴더를 봐야 해요.** 리눅스에서는 도커가 이 폴더를 root 것으로 만들지 않게 먼저 `mkdir -p data/uploads`를 해요.

처리 흐름: `queued` → `running` → 쪽마다 읽기 → 자른 조각 저장 → `done`. 임베딩을 안 해서 `chunksDone`은 0이에요.

- 조각은 근거 검색(`agent/evidence/`)이 임베딩하는 조각과 똑같아요 (자르는 크기 · 겹침을 거기서 불러 씀, 테스트로 확인).
- 실패하면 `failed`이고 이유는 `document.fail_reason`에 있어요: `no_text`(스캔한 PDF) · `file_missing` · `queue_unavailable` · `worker_killed`(메모리 부족 등) · `stale_running`(2시간 10분 넘게 `running`) · `read_failed: 에러 종류`처럼 단계와 종류.
- 같은 파일이 이미 있으면 `409 document_already_exists`. 그 문서가 `failed`면 같은 `documentId`로 처음부터 다시 처리해요.
- 일부 쪽만 스캔이면 글자가 있는 쪽만 조각이 되고 `done`이에요 (OCR은 #221).
- 에러: 400 `invalid_request` · `unsupported_file_type` · `file_too_large`, 404 `project_not_found` · `document_not_found`, 409 `run_in_progress`, 503 `db_unavailable` · `queue_unavailable` · `storage_unavailable`(디스크에 못 씀)
- 아직 안 하는 것: URL로 올리기(#275 먼저).

### 문서 임베딩 (기본 꺼짐, 최종 채점기를 붙일 때 켬)

켜는 곳은 `.env`의 `DOCUMENT_EMBED=1` 하나예요. 끄려면 비워요. 적은 뒤 문서 작업자를 다시 만들어 켜요: `docker compose up --build document-worker` (이때만 torch가 이미지에 들어가요. 직접 켜면 `--extra embed`도 붙여요).

- 따로 도는 작업이에요 (큐 `marker-embeddings`). 문서가 `done`이 된 뒤에 들어가고, 같은 작업자가 읽을 문서가 없을 때 해요.
- 작업자가 켜질 때 `done`인 문서 중 벡터가 빈 것을 모두 찾아 채워요. 있는 벡터는 건너뛰어서 여러 번 돌려도 겹치지 않아요.
- 실패하거나 메모리가 모자라 죽어도 문서는 `done`, 조각도 그대로예요. 이유는 RQ 실패 기록에 있고, 작업자를 다시 켜면 남은 것만 이어서 해요.
- 모델은 `agent/evidence/embed.py`의 기본값(`dragonkue/BGE-m3-ko`)이에요. 처음 한 번 약 2.2GB를 받아 `hf-cache`에 둬요.
- 잰 값 (12/24, 유능한 PC의 리눅스 컨테이너, CPU 2개, 16개씩): 500자 글 조각은 최대 2.4GB · 100조각에 약 80초, 기호 · 숫자가 빽빽한 조각은 최대 2.5GB · 약 180초. AWS에서는 아직 안 쟀어요.

## 결과 보기 (읽기만)

모양과 칸 이름은 [docs/api.md](../docs/api.md) C · D · B "질문마다 지금 상태"를 따라요. `grade` · 합계 · 비율은 DB에 저장하지 않고 볼 때 세요 (`server/report.py`).

| API | 무엇 |
| --- | --- |
| `GET /api/judge-runs/{judgeRunId}/report` | 요약 · 종류별 표 · 시험지의 모든 문항 (오답 → 모름 → 부분 → 정답 → 채점 못 함 → 봇 응답 없음). 문항마다 `state`: `judged` · `failed` · `excluded` · `no_response` |
| `GET /api/judge-runs/{judgeRunId}/turns/{turnId}` | 리포트 한 줄 + 대화 전체(`conversation`) · 봇 근거(`botSources`) |
| `GET /api/runs/{runId}/turns` | 질문마다 상태. 에이전트 평가는 질문이 끝날 때마다 한 줄씩 늘어나고, 시험지로 하는 평가는 도는 동안 모두 `waiting` |
| `GET /api/projects/{projectId}/judge-runs` | 지난 채점 목록 (최근 것 먼저) |
| `GET /api/compare?base=&target=` | 두 채점 비교. 시험지가 다르면 `409 different_question_set`. `byType.total`은 시험지의 질문 수, `excludedCount`는 한쪽이라도 채점 못 했거나 답이 없어 비교에서 뺀 문항 수 |

- 문항 = 질문 × `attempt`. 판정 줄이 없으면 `notJudged`, 판정이 NULL이면 `judgeFailed`, `duplicate`이거나 나중에 뺐으면 `excluded`, 확인 필요면 `needsReview`예요. `total` = `judged` + 이 넷. 에이전트 평가는 본 시험만 세요.
- 다른 채점기로 다시 채점 · `too_many_changes` · 채점기 버전 검사는 안 해요 (12/18, 사용자 웹은 채점기 하나). 문서 없이 평가 확인을 아직 안 해서 `warnings`는 늘 `[]`예요.
- 없는 id는 `404` `judge_run_not_found` · `turn_not_found` · `run_not_found` · `project_not_found`.

## DB에 데이터 넣기

### 준비

레포 맨 위 `.env`에 DB 접속 주소를 넣어요. 접속 정보는 DB 담당에게 카카오톡 1:1로 받아요 (Slack은 DM도 안 돼요).

```
DATABASE_URL=postgresql://<계정>:<비밀번호>@<서버 주소>:25432/marker?connect_timeout=10
```

### 실행 순서 (레포 맨 위에서)

| 순서 | 명령                                                                                                                        | 하는 일                                     |
| ---- | --------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------- |
| 1    | `uv run python server/db_check.py`                                                                                          | DB에 붙는지 확인 (접속 계정 · DB 버전 출력) |
| 2    | `uv run python server/load_answers.py data/m0/answers-tune.jsonl`                                                           | 답 파일 → 질문 · 실행 · 답 · 봇 근거        |
| 3    | `cd agent && uv run python -m judge.run_m0 --answers ../data/m0/answers-tune.jsonl --out ../data/m0/m0-tune.jsonl && cd ..` | m0로 채점해서 판정 파일 만들기              |
| 4    | `uv run python server/load_verdicts.py data/m0/m0-tune.jsonl`                                                               | 판정 파일 → 채점실행 · 판정                 |

- 2번은 다시 돌려도 겹쳐 들어가지 않아요.
- 4번은 돌릴 때마다 채점실행(`judge_run`)이 새로 생겨요. 같은 답을 다시 채점한 기록이에요.
- 표 구조는 [docs/db.md](../docs/db.md)를 보세요.
