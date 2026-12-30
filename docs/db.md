# DB 설계 (db.md)

MARKER가 쓰는 DB의 구조와 규칙이에요. 실제 표를 만드는 SQL은 [`server/sql/001_create_tables.sql`](../server/sql/001_create_tables.sql)에 있어요. 칸 하나하나의 설명은 팀 노션 "테이블 정의서", 그림은 ERD 두 장(marker · chatbot)을 보세요.

## 1. 한눈에 보기

| 항목 | 값 |
| --- | --- |
| DB | PostgreSQL 16 + pgvector (도커 이미지 `pgvector/pgvector:pg16`) |
| 위치 | AWS EC2 한 대 (서울), DB 이름 `marker`, 포트 `25432` |
| 스키마 | `chatbot`(챗봇이 답할 때) · `marker`(MARKER가 채점할 때) |
| 담당 | 유능한 (표 구조 · 계정 · 백업) |

## 2. 큰 규칙

- **MARKER는 `chatbot` 스키마를 읽지 않아요.** 두 스키마 사이에는 FK가 없어요. 챗봇 답은 `/chat`으로, 문서는 업로드 · URL · 봇의 `/documents`로만 받아요. 그래야 MARKER가 "아무 챗봇이나 채점하는 도구"로 남아요.
- **답은 한 번 받아 얼리고, 채점은 여러 번 해요.** 그래서 답을 받은 기록(`run`)과 채점한 기록(`judge_run`)을 나눴어요. MARKER 버전(m0, m1 …)을 비교할 때는 같은 답을 다시 채점해요.
- **같은 질문을 여러 번 물을 때(흔들림 보기)는 한 `run` 안에서 `turn.attempt`(1, 2, 3)로 나눠요.** `seq`는 한 대화 안의 몇 번째 주고받음(되묻기용)이라 섞지 않아요 ([004](../server/sql/004_attempt_clarify.sql), 12/9 합의).
- **판정은 최종 하나만 저장해요.** 판정 검사에 걸려 다시 시킨 판정, Jev → LLM 2단의 중간 값은 같은 줄의 `detail`(JSONB)에 남겨요.
- **문서를 지우면 그 문서로 만든 시험지와, 그 문서를 쓴 평가(답 · 판정 · 라벨)도 같이 지워요.** 잘못된 문서로 낸 점수는 믿을 수 없어서요. 사람이 올린 시험지는 남기고 그 문서를 쓴 평가만 지워요. DB가 줄줄이 지우지 않고 서버가 순서대로 지워요 (순서는 [006](../server/sql/006_run_document.sql) 끝). 다른 시험지의 질문 · 판정이 그 문서 조각을 가리키면 질문 · 판정은 남기고 가리키는 칸만 비워요.
- **재료만 저장하고, 합계 · 비율은 리포트를 띄울 때 SQL로 계산해요.** 합계를 따로 저장하면 다시 채점할 때 숫자가 서로 안 맞게 돼요.

## 3. 표 한 줄 설명

### marker 스키마

| 표 | 뜻 |
| --- | --- |
| `project` | 평가 한 건을 담는 묶음 (봇 · 문서 · 시험지). 사람마다, 평가 건마다 다름 |
| `bot` | 평가할 봇의 한 버전. 이름(`name`) + 버전(`version`)으로 구분. 연결 설정(연결 방식 · 헤더 · 보내는 모양 · 받는 모양)은 `config` JSONB 한 칸에, 키 값은 `${이름}`만 ([003](../server/sql/003_bot_config.sql)) |
| `document` | 근거 원본 문서. 받은 방법(`source_type`)과 내용 해시로 중복을 막음. 처리 상태(`status`)가 `done`이어야 평가에 씀. 실패 이유는 `fail_reason`(짧게, 에러 원문 없음), 작업자가 집은 시각은 `started_at` ([010](../server/sql/010_document_progress.sql)) |
| `chunk` | MARKER가 직접 자른 문서 조각 (본문만). 자르는 방법이 바뀌면 `chunk_version`을 올림. `paragraph`에는 그 쪽 안에서 몇 번째 조각인지(1부터)를 적음 |
| `chunk_embedding` | 조각의 임베딩. 모델마다 한 줄 (BM25만 쓰는 조각은 줄 없음) |
| `question_set` | 시험지. 용도(`split`)는 `tune`(개발용) · `test`(봉인 시험용) |
| `question_set_document` | 시험지를 어느 문서(여러 개 가능)로 만들었나. 문서를 지울 때 같이 지울 시험지를 찾는 데 씀 ([005](../server/sql/005_kind_status_set_document.sql)) |
| `question` | 시험지의 질문 하나. 질문 종류(`type`)에 따라 채점이 갈림. 2주차부터는 시험지와 열쇠 파일을 `id`로 합쳐 한 줄에 넣음: 정답 핵심 · 곁가지(`gold_facts`), 정답이 표 · 그림에 있나(`media`), 애매한 질문의 되묻기 가지(`clarify`). 1주차 시험지의 되물으면 줄 조건(`clarify_with`)도 그대로 둠 ([009](../server/sql/009_exam_format_v2.sql)) |
| `run` | 봇 하나가 시험지 하나를 푼 1회 (답안지) |
| `run_document` | 평가가 채점할 때 쓴 문서(여러 개 가능). 평가를 시작할 때 적음. 문서를 지울 때 같이 지울 평가를 찾는 데 씀 ([006](../server/sql/006_run_document.sql)) |
| `turn` | 봇과 주고받은 한 번 = MARKER가 한 말(`prompt`) + 봇 답(`answer`) 한 쌍 (봇을 한 번 부른 것). `attempt` = 같은 질문을 몇 번째로 물었나, `seq` = 그 대화 안 몇 번째 주고받음 (1이 첫 질문과 그 답, 2부터 되묻기에 조건을 준 말과 그 답. 예시는 [data-format.md](data-format.md) "대화 · 되묻기"), `kind` = 첫 질문이 아닌 턴의 종류 (`clarify` 되묻기에 조건을 줌 · `followup` 꼬리질문) |
| `turn_source` | 봇이 "이 조각 봤어요"라고 준 근거. 봇 쪽 조각이라 `chunk`와 FK 없음 |
| `judge_run` | 답안지 하나를 MARKER 한 버전으로 채점한 1회 |
| `verdict` | 질문 × attempt마다 최종 판정 한 줄 (되묻기가 있어도 대화 전체에 하나, `turn_id`는 그 대화의 `seq = 1` 턴). 중간 판정은 `detail`, 되묻기 횟수는 `clarify_count` |
| `label` | 사람이 답 하나에 매긴 라벨 (MARKER 채점을 검증하는 정답지) |

### chatbot 스키마

| 표 | 뜻 |
| --- | --- |
| `chunk` | 챗봇이 답할 때 찾아보는 문서 조각. 문서마다 파일 이름이 달라서 문서 표는 두지 않음. 어느 봇의 조각인지 `bot`에 적음 (봇마다 자르는 방법이 달라서) ([007](../server/sql/007_chatbot_chunk_bot.sql)). 조각마다 붙이는 정보는 `meta` JSONB 한 칸에 적고, 없으면 `{}`. 예: `{"company": "A사", "generation": 4, "effective_date": "2021-07-01", "clause_no": "제4조", "refs": ["제3조", "별표 1"]}` (`generation`은 숫자, `effective_date`는 같은 세대 안의 개정판을 구분하는 시행일로 `YYYY-MM-DD` 글자). 값이 없으면 `null`을 넣지 않고 그 키를 뺌. 키 이름은 봇끼리 똑같이 맞춤 ([011](../server/sql/011_chunk_meta.sql)) |

### 에이전트 평가 (질문마다 저장)

새 표나 칸 없이 있는 표에 넣어요. 질문 하나가 끝날 때마다 질문 · 답 · 판정을 한 트랜잭션으로 저장해요 (`server/live.py` · `runs_db.PgStore.save_result`).

- **질문**: 평가마다 `question_set`을 하나 만들어(`자동 출제 {run id}`) 거기에 넣어요. 에이전트의 질문 번호(`Q001`)는 다음 시험에서 다른 질문일 수 있어서 평가끼리 시험지를 나눠 쓰지 않아요. 문서와 이어 두어서(`question_set_document` · `run_document`) 문서를 지우면 같이 지워져요.
- **사람이 올린 시험지와 구별**: 그 평가의 `judge_run.config`에 `{"agent": true}`가 있어요. 시험지를 고르는 화면이나 API를 만들 때는 `runs_db.AUTO_SET` 조건으로 빼요. 평가 하나만 지우는 API를 만들 때는 이 시험지도 같이 지워야 해요 (지금은 그 API가 없어요).
- **`verdict.detail`**: `stage` · `origin` · `parent_id` · `needs_review` · `evidence`(`[{documentId, filename, page, quote}]`) · `cause` · `agent_chunk_id`, 나중에 점수에서 뺐으면 `excluded`(이유)
- **`question.expected_answer`**: 에이전트가 보낸 정답이에요. 정답 없이 물은 질문이면 NULL이에요.
- **`judge_run.config`**: `progress`(`{done, total, totalFixed}`) · `cost_usd`(지금까지 쓴 돈의 합. 결과를 저장할 때마다 새 값으로 바꿔요) · `fail_reason` · `stop_requested`(멈추라고 함) · `stop_reason`(`user` · `time_limit`) · `incomplete` · `save_failed`
- **멈춘 평가**는 `run.status` · `judge_run.status`가 `stopped`예요.
- **`verdict.evidence_chunk_id`**: 첫 근거 문장이 통째로 들어 있는 조각이에요. 조각 둘에 걸치면 NULL이에요.
- **같은 결과가 또 오면** `turn`의 UNIQUE에 걸려서 아무것도 바꾸지 않아요.

## 4. 이름과 값 규칙

**칸 이름은 밑줄 표기**예요 (`question_id`). `data-format.md`의 JSON 이름과는 이렇게 대응해요.

| data-format.md | DB |
| --- | --- |
| 질문 `id` | `question.code` |
| `botName` · `botVersion` | `bot.name` · `bot.version` |
| `llm` | `run.llm` (선택 칸, 외부 봇은 비어 있을 수 있음) |
| `sources[].chunk_id` | `turn_source.bot_chunk_ref` (MARKER 조각과 섞지 않음) |
| `evidenceChunkId` | `verdict.evidence_chunk_id` (MARKER 조각만, 없으면 NULL) |
| `missingPoints` | `verdict.missing_points` |

**정해진 값** (DB가 CHECK로 막아요)

| 칸 | 값 | 정한 곳 |
| --- | --- | --- |
| `verdict.verdict` | `grounded` · `unknown_ok` · `clarified` · `partial` · `contradiction` · `hallucination` · `missed` · `duplicate`, 판정 실패면 NULL | judging.md "판정 검사" |
| `verdict.judge` | `rule` · `jev` · `llm` (누가 최종 판정을 냈나) | data-format.md |
| `verdict.score` | NULL 또는 0~1 | judging.md 코드 검사 표 |
| `verdict.clarify_count` | 0~3 (되묻기 횟수, 없으면 0) | data-format.md |
| `question.clarify_with` | `type = 'ambiguous'`일 때만 값, 나머지는 NULL (1주차 시험지) | data-format.md |
| `question.clarify` | `type = 'ambiguous'`일 때만, JSON 객체 `{botShouldAsk, branches: [{userReply, gold_answer, goldFacts, gold_pages}]}` (2주차부터, [009](../server/sql/009_exam_format_v2.sql)) | data-format.md "시험지 · 열쇠 · 지어낸 답" |
| `question.gold_facts` | JSON 배열 `[{text, required}]` (시험지 `goldFacts`). 없으면 NULL | data-format.md |
| `question.media` | `table` · `image`, 글이면 NULL (열쇠 `media`) | data-format.md |
| `turn.kind` | `clarify` · `followup`, 첫 질문은 NULL | api.md |
| `document.status` | `queued`(기본) · `running` · `done` · `failed` | api.md |
| `verdict.flags` | `not_in_bot_sources` · `judge_failed` · `no_answer` · 경고 딱지 `style_issue` · `off_question` (없으면 `{}`). `verdict`가 NULL이면 `judge_failed`가 꼭 있고, 있으면 NULL이에요. 경고 딱지는 점수와 따로예요 ([008](../server/sql/008_flags_style_off.sql)) | data-format.md |
| `label.human_verdict` | `correct` · `partial` · `wrong` | data-format.md |
| `question.type` | `short`(기본) · `condition` · `trap` · `ambiguous` · `false_premise`(틀린 전제, 2주차부터, [009](../server/sql/009_exam_format_v2.sql)) | data-format.md |
| `question_set.split` | `tune` · `test` | |
| `document.source_type` | `upload` · `url` · `bot_api` | 12/3 회의 |

- 사람 라벨은 3가지예요. 거절 · 되물음이 맞았는지는 질문 종류로 구분해요 (함정 질문에 잘 거절 = 정답, 답이 있는 질문에 거절 = 오답).
- 봇 버전 이름은 `v번호-장르` (예: `v1-finance`, `v2-public`). 챗봇 조각 번호는 `f07-p7-c1` 모양이에요.

## 5. 중복 막기 (UNIQUE)

같은 데이터가 두 번 저장돼서 점수가 두 번 세지는 걸 DB에서 마지막으로 막아요. 조합에 쓰는 칸은 모두 NOT NULL이에요 (칸 하나라도 NULL이면 UNIQUE가 중복을 못 막아요).

| 표 | 한 번만 들어가는 조합 | 막는 사고 |
| --- | --- | --- |
| `bot` | 프로젝트 · 이름 · 버전 | 같은 봇이 두 번 등록돼 결과가 나뉨 |
| `question` | 시험지 · 질문 코드 | 같은 시험지에 같은 질문이 두 번 |
| `turn` | 시험 · 질문 · 몇 번째 물음(`attempt`) · 순서(`seq`) | 봇 답이 두 번 저장돼 점수가 두 번 세짐 |
| `verdict` | 채점 실행 · 턴 | 한 답에 판정이 두 개 붙음 (재채점 · m2 · m6도 최종만 한 줄) |
| `label` | 턴 · 사람 · 차수(`round`) | 한 사람이 같은 답에 라벨을 두 번 남김. 2차 라벨은 `round = 2`로 따로 |
| `document` | 프로젝트 · 봇 · 내용 해시 | 같은 문서가 두 번 들어가 검색 결과가 겹침. 봇이 없는 공통 문서끼리도 막도록 `NULLS NOT DISTINCT` |

- 라벨은 앞 차수를 지우지 않고 남겨서, 차수별로 사람끼리 일치율(kappa)을 비교해요.

## 6. 리포트 시간 · 비용

| 화면 숫자 | 저장할 재료 | 표 |
| --- | --- | --- |
| 답 하나당 채점 시간 | `judge_ms` | `verdict` |
| 답 하나당 비용 | `input_tokens` · `output_tokens` · `cost_usd` | `verdict` |
| LLM으로 넘긴 비율 | `judge = 'llm'` 비율, Jev에서 넘긴 건 `escalated = true` | `verdict` |
| 판정 실패 개수 | `verdict`가 NULL + `flags`에 `judge_failed` | `verdict` |
| 요약 "답 240개 · 3분 · 120원" | `started_at` · `finished_at` · `marker_version` | `judge_run` |
| 봇 답 시간 (채점 시간과 따로) | `latency_ms` | `turn` |

- **비용은 계산한 값 그대로 저장해요.** 토큰만 두고 나중에 계산하면 LLM 가격이 바뀔 때 옛 리포트 숫자까지 바뀌어요.
- **단위는 달러(`cost_usd`)예요.** LLM이 달러로 청구돼서 그게 원본 숫자예요. 화면에서 원화로 바꿔 보여 줘요.
- Jev → LLM 2단이면 시간 · 비용은 두 단계를 더한 값, 단계별 값은 `detail`에 넣어요.
- "누가 판정했나"는 `judge` 칸 하나로 세요. 같은 값을 담는 칸을 따로 두지 않아요.

## 7. 임베딩

- 임베딩 칸은 **크기를 정하지 않은 `VECTOR`**예요. 모델 이름은 `embed_model`에 같이 적어요. 임베딩 모델은 계속 바뀔 예정이라 칸을 새로 만들지 않으려고요. 크기를 정하지 않아도 **모델별 색인(HNSW)은 걸 수 있어서** 검색 속도는 같아요.
- 색인은 **모델별로** 따로 만들어요.
  ```sql
  CREATE INDEX ON chatbot.chunk USING hnsw ((embedding::vector(1024)) vector_cosine_ops)
  WHERE embed_model = 'nlpai-lab/KURE-v1';
  ```
- 검색할 때는 **모델 조건과 크기 변환을 꼭 붙여요.** 안 붙이면 색인을 안 쓰거나, 크기가 다른 조각끼리 비교하다 오류가 나요.
- 차원이 2000을 넘는 모델은 `vector` 색인이 안 돼서 `halfvec`으로 색인을 만들어요.
- 챗봇 조각은 PK가 `(bot, chunk_version, id, embed_model)`이에요. 봇마다 자르는 방법이 달라 같은 조각 번호도 내용이 달라서 `bot`을 넣었고, 같은 조각을 모델별로 따로 저장할 수 있게 `embed_model`도 넣었어요. 자르는 방법이 바뀌면 `chunk_version`을 2, 3 …으로 올려요. 장르 칸은 없어요 (봇 하나가 장르 하나만 맡아서 `bot`으로 알 수 있어요).
- 봇은 자기 조각만 검색해요. 검색할 때 `bot` 조건도 꼭 붙여요.
- MARKER 조각은 **본문(`chunk`)과 임베딩(`chunk_embedding`)을 나눠요** ([002](../server/sql/002_chunk_embedding.sql)). 질문 · 판정 표가 `chunk.id`를 가리키고 있어서 조각 키는 그대로 두고, 임베딩만 모델마다 한 줄씩 넣어요. BM25만 쓰는 조각은 임베딩 줄이 없어요.
- MARKER 조각 id는 `doc<문서 id>-p<쪽>-c<쪽 안 순서>`예요 (예: `doc1-p9-c3`). 자르는 방법이 바뀌면 2부터 자르기 번호를 넣어서 겹치지 않게 해요 (예: `doc1-v2-p9-c3`).
- MARKER 조각은 500자(겹침 50)예요. 겹치는 부분이 있어서 조각을 이어 붙여도 쪽 원문이 그대로 나오지 않아요. 쪽 원문이 필요하면 서버에 남겨 둔 원본 PDF를 다시 읽어요.

## 8. 계정과 권한

| 계정 | 누가 | 할 수 있는 것 |
| --- | --- | --- |
| `markeradminister` | 유능한 | 전부 (표 만들기 · 바꾸기, 계정 관리) |
| `marker` | 팀원 공용 | 데이터 보기 · 넣기 · 고치기 · 지우기만 (`team_rw`) |

- 팀원 계정은 표를 만들거나 바꾸거나 통째로 비울(TRUNCATE) 수 없어요. DB가 막아요.
- 조건 없는 `DELETE`처럼 데이터를 한꺼번에 지우는 일은 담당에게 먼저 말해 주세요.
- 접속 정보는 **카카오톡 1:1로만** 주고받고 (Slack은 DM도 안 돼요), 각자 `.env`의 `DATABASE_URL`에만 둬요. 레포 · 노션 · 코드 · 로그에 적지 않아요.
- 서버(SSH)는 담당만 들어가요. 팀원은 DBeaver나 코드로 DB(25432)에만 접속해요.

## 9. 표를 바꾸는 방법

1. 바꾸기 전에 Slack에 먼저 알려요. 칸 추가는 비교적 안전하고, 이름 바꾸기 · 지우기는 다른 사람 코드를 깨뜨릴 수 있어요.
2. 바꾸는 SQL을 **새 번호 파일**로 만들어 PR로 올려요 (`server/sql/001_create_tables.sql`, `002_…`).
3. 이미 돌린 파일은 고치지 않아요. 고칠 게 있으면 다음 번호 파일을 만들어요.
4. 배포용 DB를 따로 만들면 같은 파일을 순서대로 다시 돌려요.

## 10. 접속 · 백업 · 복구

- **접속**: 허락한 IP에서만 돼요. 새 장소에서 접속이 안 되면 담당에게 공인 IP("내 IP 확인" 검색)를 DM으로 보내 주세요.
- **서버 설정**: 지금 서버(메모리 8GB)는 `shared_buffers = 1GB`, `maintenance_work_mem = 512MB`예요. 서버 크기마다 달라서 표 만들기 SQL에는 넣지 않고 서버에서 따로 정해요 (`ALTER SYSTEM SET …` 후 DB 재시작). 작은 서버에 1GB를 주면 DB가 안 켜질 수 있어요.
- **백업**: 매일 0시 · 12시 자동 (`pg_dump`), 7일 보관. 계정 정보도 따로 백업해요.
- **복구**: 먼저 백업을 옆 DB(`marker_restore`)에 풀어서 확인하고, 필요한 표만 되돌려요. 전체 되돌리기는 팀에 알리고 해요.

## 11. 아직 정할 것

- 임베딩 모델 최종 선택과 그 모델의 색인 (칸은 `VECTOR`로 확정, 색인만 모델이 정해지면 추가)
- 배포용 DB를 따로 둘지 (W6)
- 사용자 · 로그인 표 (서버 구조 정한 뒤)
