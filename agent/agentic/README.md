# MARKER Agent (실험)

약점을 따라 파고드는 챗봇 검증 에이전트. **판단은 Agent, 채점은 고정 Harness.**

```
사용자 ↔ Claude Code · Codex (호스트)
            ↕ MCP (stdio)
MARKER Agent
├─ LangGraph (탐색과 회귀 실행, 예산에 따른 종료)
├─ Planner (LLM) + Decider(Jev 자리): 다음 행동 · 끝내기
├─ Modular RAG (탐색용): Hybrid · Query Rewriting · Adaptive · Iterative · Recursive(참조 따라가기)
├─ 고정 채점 Harness: 직접 채점(A) + 모범 답 채점(m3.2.4) Fusion + 코드 방향 검사
│     └ Router: 두 채점이 엇갈리면만 근거를 넓혀 한 번 더
├─ 상태: 질문 · 판정 · 약점 · Agent 판단 기록 · 예산 (runs/<run_id>/)
└─ 평가 대상 챗봇 (connect.clarify: 되물으면 조건을 줌)
```

| 파일 | 하는 일 |
| --- | --- |
| `harness.py` | 고정 채점. 판정 = 세 채점 중 가장 무거운 것 (12/17 실험: 합집합 89%, A + 코드 84%) |
| `rag.py` | 탐색용 검색 모듈. 채점 근거는 일부러 넓히지 않음 (korag: 근거를 늘리면 재현율 하락) |
| `probes.py` | 탐색 질문 (경계값 · 예외 · 비슷한 약점 · 기본). 원문 인용이 없으면 버림 |
| `planner.py` | 다음 행동: probe_boundary · probe_exception · follow_reference · search_evidence · finish |
| `jev.py` | Jev Decision API (`JEV_API_KEY`). 확신 ≥ 0.7이면 그 행동으로 고정, 아니면 LLM |
| `agent.py` | LangGraph 실행, 약점 묶기, 회귀 시험지 내보내기 |
| `report.py` | 리포트 · 실행 비교 · 실패 근거 |
| `mcp_server.py` | MCP 도구 9개 |
| `__main__.py` | 명령줄 |

프롬프트는 `agent/prompts/agent.*.v1.0.txt` (레지스트리 등록).

## 실행 흐름

```text
prepare → ask_and_grade (대기 질문을 하나씩 처리)
             ├─ 회귀 → 고정 시험지 소진 시 종료
             └─ 탐색 → plan
                       ├─ probe → 새 질문을 ask_and_grade에 전달
                       ├─ follow_reference → 참조 조항을 모아 다시 plan
                       ├─ search_evidence → 검색어를 바꿔 근거를 모아 다시 plan
                       └─ finish → 종료
```

질문 수, 판단 횟수, 비용 한도와 중지 요청을 확인합니다. 결과는 기존 `runs/<run_id>/`에 저장합니다.
LangSmith 추적은 꺼져 있습니다. 웹 서버 작업자와는 독립적으로 실행합니다.

## 설치 (데스크톱)

```
uv sync --extra agent --extra pymupdf --extra ocr --extra embed
```
문서 읽기는 12/13 결정대로: 쪽마다 규칙 v4로 글자 · 표 · 그림을 가르고, 표는 PyMuPDF 표 구조화, 그림 · 스캔 쪽만 RapidOCR + gpt-5.4-nano로 읽어 덧붙임. 결과는 runs/_docs/에 저장해 다시 씀.
`inspect`는 임베딩을 만들지 않습니다. 탐색과 회귀를 시작하면 배경 작업에서 색인을 준비합니다.
기본 검색은 BM25 50%와 `dragonkue/BGE-m3-ko` 50%입니다. 첫 실행에 모델 가중치 약 2.3GB를 받고, 여러 조각으로 나뉜 문서의 벡터는 `runs/_embeddings/`에 저장합니다.
CPU를 지정하려면 `python -m agentic --device cpu explore ...`처럼 하위 명령 앞에 옵션을 넣습니다.
BM25만 쓰려면 `--extra embed`를 빼고 `python -m agentic --no-embed explore ...` 또는 `python -m agentic --no-embed mcp`로 실행하세요. 모델 로딩이 실패하면 오류를 기록하고 실행을 중단합니다.

`.env`에 `OPENAI_API_KEY` (필수), `JEV_API_KEY` (Jev를 쓸 때만).

## 명령줄 (agent 폴더에서)

```
cd agent
uv run python -m agentic inspect --docs ../data/rag-dec2026/public/pdfs
uv run --extra embed python -m agentic explore --bot connect/bots/v-public-01.json --docs ../data/rag-dec2026/public/pdfs \
    --seeds seeds.jsonl --max-questions 20 --max-usd 1.0
uv run --extra embed python -m agentic regression --bot connect/bots/v-public-01.json --docs ... --suite runs/<run_id>/suite.json
uv run python -m agentic report <run_id>
uv run python -m agentic compare <이전 run_id> <새 run_id>
```
시드 질문 파일은 JSONL 한 줄에 `{"id", "text", "clarifyWith"}` (튜닝 시험지 그대로 써도 됨). 없으면 문서에서 basic 질문을 만듦.

## Claude Code에 붙이기 (MCP)

```
claude mcp add marker -- uv run --directory <레포>/agent --extra agent --extra embed --extra pymupdf --extra ocr python -m agentic --runs runs mcp
```
그다음 Claude Code에 "공공 봇 v-public-01을 공공 문서로 검증해 줘, 질문 20개 · $1 안에서"처럼 말하면 호스트가
`inspect_documents` → (`suggest_personas` → 사용자 확인) → `start_explore` → `get_status` → `get_report` · `explain_failure` 순서로 부릅니다.

| 도구 | 입력 | 돌려주는 것 |
| --- | --- | --- |
| `inspect_documents` | docs | 문서 · 쪽 · 표 수, 그림 · 스캔 쪽을 OCR · VLM으로 읽은 수, 그래도 못 읽은 쪽 |
| `submit_page_text` | docs, doc_id, page, text | 호스트가 읽은 그림 쪽 글을 덧붙임 (출처 표시) |
| `suggest_personas` | docs, n | 페르소나 후보 n명 (LLM 한 번). 사용자 확인 뒤 start_explore에 넘김, 일반인은 늘 30% 이상 섞임 |
| `start_explore` | bot_config, docs, seeds, max_questions, max_usd, max_steps, personas | run_id (백그라운드). personas는 JSON 글 또는 파일 경로 |
| `start_regression` | bot_config, docs, suite, max_usd | run_id |
| `get_status` | run_id | 진행 · 틀린 수 · 약점 수 · 비용 |
| `get_report` | run_id | 판정 분포 · 약점 · Agent 판단 기록 · 확인 필요 문항 · 비용 |
| `explain_failure` | run_id, qid | 대화 · 두 채점 · 코드 검사 · 근거 원문 |
| `compare_runs` | before, after | 해결 · 유지 · 신규 (같은 시험지일 때만 비교 가능) |
| `export_suite` | run_id | 회귀 시험지 |

## 지키는 것

- **채점은 Agent가 바꾸지 않음**: Explore에서도 Harness는 고정. 같은 질문의 모범 답은 한 번만 만듦
- **탐색 질문의 의도한 답은 채점에 안 씀**: 채점은 질문만 보고 따로 (같은 눈 편향 막기). 다르면 리포트에서 확인
- **예산**: 질문 수 · 판단 횟수 · 돈(Metered가 부르기 전에 확인). 다 쓰면 거기까지 저장하고 끝
- **기록**: Agent가 고른 행동과 이유, 만든 · 버린 탐색 질문을 `events.jsonl`에 전부 남김
- **비밀값**: 봇 키 · 헤더는 state · 리포트에 안 남김

## 아직 안 한 것

- 실제 봇 · LLM으로 돌린 실험 (12/19 하윤: 구현만, 테스트 뒤에 실험)
- Jev를 Harness 분류(거절 · 주장별 뒷받침)에 쓰기: 사람 라벨과 비교한 뒤
- 증명 실험: 고정 시험지 vs 무작위 vs Agent, 같은 질문 수로 사람이 확인한 진짜 오류 수

## 최종 구조 한 사이클 (12/28, `agentic cycle`)

하윤 결정 (12/28): 테스트셋 중심 기준은 정확성 · 근거 충실성 · 강건성 3축, 세부 기준 8개. 질문은 만들자마자 쓰지 않고 한 번 더 검증합니다.

```text
원본 문서 ─▶ ① 색인 (혼합 검색 + LLM 위키: 주장마다 원문 인용 · 쪽)
          ─▶ ①b 위키 점검 (코드 · 빈 쪽 다시 뽑기 · 인용 충실 · 충돌 · 망가뜨린 주장 섞기, 표시만)
          ─▶ ② 설계서 (위키 주제 × 질문 유형 9종, 분류가 고르게)
          ─▶ ③ 출제 + 자체 검증 (주제 주장을 초점으로 · 강한 모델 다시 풀기 · 고치기 · '사용'만 · 겹친 질문 빼기)
          ─▶ ⑤ 본 시험 (Jev '맞음'만 확정 → 나머지는 LLM 주장 단위 채점)
          ─▶ ⑥ 강건성 (바꿔 말하기 · 반복 · 멀티턴 + 한 번에 묻는 짝)
          ─▶ ⑦ 약한 부분 추가 질문 (오류 코드 → 전략, 틀린 질문 · 정답 근거를 초점으로, 최대 2바퀴) ⟲
          ─▶ ⑧ 감사 (틀린 것 · 멀티턴 · 맞은 것 표본을 강한 모델로 다시 풀어 MARKER 정답 오류를 뺌)
          ─▶ ⑨ 지표 · 리포트 (3축 카드 · 유형별 n · 95% 구간 · 오류 코드 · 추가 질문 · 위키 점검)
```

| 파일 | 하는 일 |
| --- | --- |
| `wiki.py` | 문서 → 주제 · 주장(종류 · 쉬운 말 · 원문 인용 · 쪽). 인용은 코드로 확인 |
| `appendix.py` | 약관 끝 '인용 법령' 부록은 위키에서 뺌 (검색에는 남김). 정해진 시작 문장이 있는 문서만 |
| `wiki_lint.py` | 위키 점검. 고치지 않고 `lint` 표시 → 설계서 후보에서 빠짐. 자기 검사(망가뜨린 주장 섞기)로 점검 성능을 잼 |
| `design.py` | 설계서: 주제 문장 종류로 낼 수 있는 유형을 정하고 고르게 배정 |
| `cycle.py` | 조립 부품: 주제 쪽 ±1, 주제 초점, author3 결과 → 시험지 · 반례 표, 겹친 질문 빼기 |
| `robust.py` | 강건성 문항. 멀티턴은 'A → B' 모양 반례만 |
| `followup.py` | 약한 부분 추가 질문: 오류 코드 → 유형 전략(`STRATEGY`) · 신호 초점 |
| `audit.py` | 감사 (INVALID_TEST_CASE) |
| `metrics.py` | 지표. 강건성 · 탐색 · 추가 질문은 본 점수와 따로 |
| `report_html.py` | 비개발자용 리포트 한 장 |

```bash
uv run --extra embed python -m agentic [--jev-grade] cycle \
  --bot <봇 설정.json> --docs <PDF 폴더> --out-dir <폴더> [--wiki 위키.json] [--max-usd 3] \
  [--robust 5,5,3] [--followup-rounds 2] [--no-lint] [--no-focus]
```

Jev는 확신한 '맞음'만 최종으로 쓰고 '틀림'은 LLM이 채점해요 (`--jev-trust-wrong`을 켜면 '틀림'도 Jev).

`--jev-no-shadow`로 Jev 확정 답의 LLM 채점을 건너뛰면 그 답은 주장 분석이 없어요. 5개에 1개는 LLM도 돌려 확인하고(`--jev-sample`, 0 = 안 함), 리포트에 분석 안 한 답 수를 적어요.

실험 기록: `data/experiments/final/RESULT.md` (로컬, 교보 문서는 내부 시험용 · 재배포 금지라 레포에 넣지 않음).
