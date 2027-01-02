# agent

기술 스택이 정해지면 여기에 시작 방법을 적습니다. 파이썬 환경은 레포 맨 위에서 `uv sync` 한 번이면 돼요 ([setup.md](../docs/setup.md)).

## 처음 써 보기: 깔고 5분 (서버 · DB · API 키 없이)

레포를 받지 않아도 돼요. 빈 폴더 하나에서 따라 해요. 윈도 · 맥 둘 다 돼요.

**1. uv 깔기** (이미 있으면 넘어가요). 깐 뒤에는 터미널을 새로 열어요

```powershell
# 윈도 (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

```bash
# 맥
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**2. MARKER 깔기** (git이 필요해요. 파이썬 3.11은 uv가 알아서 받아요)

```bash
uv tool install --python 3.11 "marker[ui] @ git+https://github.com/marker-agent/marker@dev"
```

- `marker`를 못 찾는다고 나오면 `uv tool update-shell`을 한 번 치고 터미널을 새로 열어요
- 새 버전으로 바꾸기: 같은 명령에 `--reinstall`을 붙여요. 지우기: `uv tool uninstall marker`

**3. 연습봇 켜기.** 빈 폴더를 만들고 그 안에서 쳐요. 이 터미널은 켜 둬요

```bash
marker demo
```

지어낸 연습 파일이 생겨요: 봇 설정 `bots/practice-v1.json` · `practice-v2.json`, 질문 `data/practice.jsonl` (6문항).

**4. 화면 열기.** 같은 폴더에서 터미널을 하나 더 열어요

```bash
marker ui
```

1. **새 검사** → 검사할 봇 `연습봇 · v1`, 시험지 `data/practice.jsonl`
   - 화면의 검사는 늘 최종 채점(지금은 `m2`)이라 **OpenAI 키가 필요하고 비용이 조금 들어요**. 채점 칸의 "키 넣기"나 옵션 → 모델 → API 키에 붙여 넣으면 지금 폴더의 `.env`에 저장돼요
   - 키 없이 해 보려면 아래 명령을 쓰고, 끝난 뒤 `marker ui`에서 결과를 봐요
2. **검사 시작** → 실시간 화면에서 문항이 하나씩 채점돼요. 끝나면 "결과 보기"
3. 검사할 봇만 `연습봇 · v2`로 바꿔 한 번 더 → **비교**에서 무엇이 나아졌는지 봐요 (v1은 6개 중 2개, v2는 5개 맞혀요)

화면 없이 명령으로만 돌릴 수도 있어요. 채점 방식(`--judge`)은 명령에서만 골라요 (#355).

```bash
marker run --bot bots/practice-v1.json --questions data/practice.jsonl --judge m0
```

**키가 필요한가요?** `m0`은 규칙으로만 채점해서 키도 비용도 없어요. `m1` · `m2`는 LLM이 채점해서 지금 폴더의 `.env`에 `OPENAI_API_KEY`가 있어야 하고 **비용이 들어요**. `--judge`를 안 적으면 `m2`예요.

**내 봇으로 해 보기:** `bots/`에 봇 설정 파일을 하나 더 만들어요. 모양은 아래 [connect: 봇 연결](#connect-봇-연결)를 봐요.

## marker 명령 (#233)

레포 맨 위에서 `uv sync` 한 번 하면 어디서든 `uv run marker …`로 써요. 아래 두 부품을 짧게 부르는 이름이에요.

```bash
uv run marker run --bot agent/connect/bots/v1-alvin777-max.json --questions <질문.jsonl> --limit 3   # = pipeline.run
uv run marker ui                      # data/runs/의 결과 폴더 전부, 최신 순 (첫 폴더가 지금 검사)
uv run marker ui <결과 폴더> [...]     # 고른 폴더만. 폴더 안의 verdicts.jsonl · answers.jsonl을 알아서 찾음
uv run marker demo                    # 연습 파일을 만들고 연습봇을 켬 (레포 맨 위 bots/ · data/, 커밋 안 됨)
```

- 설치되는 건 `agent/marker_cli` 하나예요. 나머지 부품은 `server/engine.py`처럼 `agent/`를 경로에 넣어 불러요
- 검사 목록에는 폴더 이름과 채점기 이름(`report.json`의 `markerVersion`)이 보여요

### 설치본으로 쓸 때 (`uv tool install`, #241)

레포 밖 아무 폴더에서 `marker …`로 써요. 그 **지금 폴더**가 기준이에요.

| 무엇 | 레포(`uv run marker`) | 설치본(`marker`) |
| --- | --- | --- |
| 키 (`.env`) | 레포 맨 위 `.env` | 지금 폴더의 `.env` |
| 결과 폴더 | 레포 맨 위 `data/runs/` | 지금 폴더의 `data/runs/` |
| 봇 설정 | `agent/connect/bots/`, 그다음 레포 맨 위 `bots/`(커밋 안 됨) | 지금 폴더의 `bots/*.json` 먼저, 예시 봇은 "예시 ·"로 뒤에 |
| 질문 파일 상대 경로 | 레포 맨 위 기준 | 지금 폴더 기준 |

"레포인가 설치본인가"는 `marker_cli.places()` 한 곳에서 정해요. `marker ui` 화면(봇 목록 · 키 상태 · 검사 시작)도 이걸 불러 써요.

## pipeline: 한 번에 돌리기 (#157)

봇에 질문 → 답 저장 → 채점 → 리포트를 **명령 하나로** 돌려요. 우리 서버 · DB가 없어도 돼요. 봇을 먼저 켜 두세요.

```bash
uv run python -m pipeline.run --bot connect/bots/v1-alvin777-max.json --questions <질문.jsonl> --limit 3 --open
uv run python -m pipeline.run ... --judge m0   # LLM 키 없이 규칙만
```

- `--judge`로 채점 방식을 이름으로 골라요 (#231). 기본은 **m2**
  | 이름 | 채점 | 키 |
  | --- | --- | --- |
  | `m0` | 규칙만 (`judge/rule.py`) | 필요 없음 |
  | `m1` | LLM만 (`judge/run_m1.py`) | `.env`의 `OPENAI_API_KEY` |
  | `m2` | m1 + 숫자 · 날짜 대조 경고 (`run_m1.py`의 grep) | 같음 |
- m1 · m2 모델은 팀이 정한 `gpt-5.4-mini` · `low`가 기본이에요 (`--model` · `--reasoning-effort`로 바꿈). 같은 답은 `verdicts.cache.jsonl`에서 꺼내 LLM을 다시 부르지 않고, 채점 설정은 `verdicts.config.json`에 남아요
- 같은 `--out-dir`을 다른 채점기 · 모델로 이어 쓰면 점수가 섞이지 않게 멈춰요. 새 폴더로 돌려 주세요
- 새 채점기(m3 등)는 `pipeline/run.py`의 `JUDGES` 표에 한 줄 더하면 돼요
- 봇 답을 받을 때마다 바로 채점해 `verdicts.jsonl`에 한 줄씩 쌓아요 (`LIVE_JUDGES`, `marker ui` 실시간 화면용). 다 물은 뒤 `JUDGES`가 빠진 것을 채우고 점수를 정해요. 이미 채점한 답은 LLM에 다시 묻지 않아요

- 결과는 `data/runs/<봇>-<버전>-<시각>/`에 남아요: `answers.jsonl` · `verdicts.jsonl` · `report.json` · `report.html`
- 질문 파일은 JSONL이나 CSV예요. CSV는 첫 줄에 칸 이름(`id`, `type`, `text`, `gold_answer`, `gold_source`, `gold_pages`)을 적어요. `text`만 꼭 있으면 되고, 엑셀에서 저장한 한글 CSV도 읽어요
- `--open`: 끝나면 리포트를 브라우저로 열어요
- `--out-dir <폴더>`: 같은 폴더로 다시 돌리면 이미 받은 답은 다시 묻지 않고 이어서 해요
- 봇이 한 번도 답하지 못하면 리포트를 만들지 않고 알려 줘요. 중간에 멈추면 받은 답까지만 채점하고 리포트에 적어요
- 형광펜은 채점기가 틀린 위치를 알려 주는 버전부터 넣어요

### 되묻기까지 보기 (m4, #170)

```bash
uv run python -m pipeline.run --bot connect/bots/v-public-temp1.json --questions <질문.jsonl> --clarify --open
```

- 질문 하나를 **대화 하나**로 물어요. 봇이 조건을 되물으면 질문 파일의 `clarifyWith`를 한 번에 주고, 같은 대화(`session_id`)로 이어서 물어요. 조건 칸이 없는 질문이면 "질문에 조건이 다 있어요"
- **지금은 1주차 시험지(`clarifyWith`)만 돼요.** 2주차 열쇠의 `clarify.branches`는 아직 못 읽어서, 2주차 시험지로 돌리면 봇이 잘 되물어도 "질문에 조건이 다 있어요"라고 답해요 (#287)
- 되물었는지는 **MARKER가 LLM으로 판단**해요 (기본 `gpt-5.4-mini` low, `--clarify-model`로 바꿈). 외부 봇은 답 종류 표시를 안 주니까요. 봇이 주는 표시(`meta.status` 등)는 기록만 해요. 판단은 `answers.clarify-cache.jsonl`에 남아서 다시 돌려도 같아요
- 되묻기는 3번까지. 4번째도 되물으면 멈추고 `missed`
- 판정: 애매한 질문에 되물은 뒤 맞게 답함 → `clarified`, 일부만 · 틀림은 그대로 `partial` · `hallucination`. 판정마다 `clarifyCount`
- 답 파일에 `turns`(대화 모든 줄) · `clarifyCount` · `clarifyExhausted` · `sessionId`가 붙어요 ([data-format.md](../docs/data-format.md) "답")
- 봇 설정: 대화 번호 칸 이름이 다르면 `request.session_field`, 틀을 쓰는 외부 봇은 `request.body`에 `"{session_id}"`
- `--clarify` 없이 돌리면 예전처럼 한 번만 물어요 (애매한 질문은 리포트에 경고)

## judge: 채점

| 버전 | 파일 | 방식 |
| --- | --- | --- |
| m0 | `judge/rule.py` | LLM 없이 규칙만. 정답의 숫자(단위 포함) · 날짜 · 기관명이 답에 있나, 한글 2글자 겹침, "자료에 없다" 거절, 봇 근거 쪽이 정답 쪽인가 |

결과는 [docs/data-format.md](../docs/data-format.md)의 판정 형식(`judge: "rule"`)에 칸을 몇 개 더 붙여요. 기존 칸은 바꾸지 않아요.

| 칸 | 뜻 |
| --- | --- |
| `score` | data-format의 "확신 정도"(나중에 Jev 확률). 규칙은 확률이 없어서 `null` |
| `grade` | 정답 / 부분 / 오답 (사람 라벨과 같은 3단계) |
| `overlap` | 정답 단어가 답에 있는 비율. 질문에 이미 있는 단어는 뺌 |
| `flags` | `not_in_bot_sources`(맞다고 봤는데 봇 근거에 정답 쪽 없음, "찍어서 맞힘") · `no_answer`(빈 답 · 봇 오류) |

`verdict`는 [data-format.md](../docs/data-format.md) 표를 따라요.

| m0 판단 | verdict | grade (사람 라벨) |
| --- | --- | --- |
| 핵심값 · 겹침이 맞음 | `grounded` | 정답 |
| 일부만 맞음 | `partial` | 부분 |
| 틀린 값 · 엉뚱한 답 | `hallucination` (contradiction도 여기로 묶음) | 오답 |
| 답이 있는데 "자료에 없다" · 빈 답 · 봇 오류 | `missed` | 오답 |
| 함정 질문(trap)에 모른다고 함 | `unknown_ok` | 정답 |

### 실행 (이 폴더에서)

```bash
uv run pytest -q                            # LLM 안 부름
uv run python -m judge.run_m0 --answers ../data/m0/answers-tune.jsonl --out ../data/m0/m0-tune.jsonl
uv run python -m judge.run_m0 --answers ... --out ... --labels ../data/m0/labels.csv   # 사람 라벨과 비교
```

- `answers-tune.jsonl`: marker-bots `korag-admin/collect.py`가 저장한 답 (82문항 × v1 · v2). 답은 다시 받지 않고 고정해서 써요
- `labels.csv`: `id, version, label(정답/부분/오답)`. 같은 버전의 봇이 여러 개면 `id, bot, version, label` (bot 칸 없이 같은 버전 봇이 여럿이면 에러)
- 요약은 `봇 이름 · 버전`마다 나와요 (예: `alvin777-max · v1-finance`). 봇 이름이 없는 예전 답 파일은 버전만으로 묶어요
- `data/`는 git 제외. 시험용 28문항은 열지 않아요

### m1: LLM 채점만 (#94)

질문 · 정답 · 봇 답만 LLM(OpenAI)에게 주고 판정해요. 문서 검색 · 코드 채점 규칙은 없어요 (근거 검색은 m4부터).
키는 레포 맨 위 `.env`의 `OPENAI_API_KEY`.

```bash
uv run python -m judge.run_m1 --answers ../data/m0/answers-tune.jsonl --out ../data/m1/m1-korag.jsonl --model <모델> --dry-run   # LLM 안 부르고 프롬프트 · 글자 수
uv run python -m judge.run_m1 --answers ... --out ... --model <모델> --labels ../data/m0/labels.csv --price-in <입력 단가> --price-out <출력 단가>
```

- LLM 판정은 `judge/check.py`(판정 검사)를 거쳐요. 두 번 다 걸리면 판정 실패(`verdict: null`, `judge_failed`)
- **연결 실패**(타임아웃 · 429 · 5xx)는 판정으로 적지 않고 건너뛰어요 → 요약 `not_judged`(채점 못 함). 다시 돌리면 그것만 채점해요. 연달아 5문항 실패하면 멈춰요. 키 · 모델 이름 · 크레딧 부족은 바로 멈춰요
- 판정은 한 줄씩 바로 저장해서, 멈춰도 앞 결과는 남아요
- 답마다 `m1` 칸에 모델 · 시도 수 · 토큰 · 시간 · 금액(단가를 줬을 때, USD / 100만 토큰 기준)이 남고, 요약 `cost`에 합계와 답 하나당 값이 나와요
- `--temperature none`: temperature를 못 받는 모델일 때
- 답 파일에 `context_type`(문단 · 표 · 이미지)이 있으면 요약 `labels.by_context_type`에 종류별 재현율 · 정밀도가 따로 나와요. 쉬운 문항이 전체 숫자를 부풀리는지 보는 용도예요
- 마지막 줄에 "전부 틀림으로 찍었을 때 정밀도"를 같이 보여 줘요. 틀린 답이 많은 데이터에서는 이 기준선보다 높아야 의미가 있어요
- 재현율 · 정밀도 옆에 **Wilson 95% 구간**(`recall_ci` · `precision_ci`)이 같이 나와요 (m0 요약도 같음). 문항이 적어서 숫자 하나만 보면 우연인지 몰라요
- `--labels-note "Claude 재판정 (임시)"`: 사람 라벨이 아니면 출처를 적어 두세요. 요약 `labels_source`와 마지막 줄에 `⚠️ 라벨: …`로 나와요
- 판정이 `partial`이 아닌데 LLM이 `missingPoints`를 채우면 코드가 `[]`로 비워요 (판정 이름은 그대로, 영동님 12/8 결정). 비운 답 수는 요약 `cleared_missing_points`
- **gpt-5 계열처럼 temperature를 못 받는 모델**: `--temperature none --reasoning-effort low` (생각 단계. 12/11 실험에서 minimal보다 low가 재현율 +3~4문항)
- **캐시**: LLM 답을 `<out>.cache.jsonl`에 저장해요. 같은 입력(모델 · 설정 · 프롬프트 · 몇 번째 시도)이면 다시 안 부르고 저장한 답을 써서, 같은 답에는 같은 판정이 나오고 돈도 안 들어요 (요약 `cost.cached_tries`). 끄려면 `--no-cache`, 다른 곳에 두려면 `--cache <경로>`
- **프롬프트 (#197)**: 프롬프트 글은 `prompts/`의 `이름.버전.txt`에서 읽어요 (`judge.system` v1.4 · `judge.type-note` v1.1 · `judge.clarify-note` v1.0 · 되묻기 판단 `clarify.classifier` v1.0 · m2 `grep-warning.head` v1.0 · 모범 답안 `expected.system` v3.1). 쓰는 버전은 `judge/llm.py` · `judge/grep_warn.py`의 `PROMPTS`에 있고, 실행마다 `<out>.config.json`(= DB `judge_run.config`)의 `"prompts"`에 남아요. 바꿀 땐 새 버전 파일을 더하고 `registry.json`에 왜 · 결과를 적은 뒤 `PROMPTS` 번호만 올려요 (옛 파일은 지우지 않기)
- **심판 모델 (12/14)**: 원래 공식이던 gpt-5-mini가 12/11에 종료돼서(API 404) **gpt-5.4-mini · low**로 바꿨어요. 대체 후보 비교(korag 164, 사람 라벨 r4, m2, 각 2회): gpt-5.4-mini low 재현율 94.6% · 정밀도 81.5% · $0.24 / gpt-5.4-nano low 94.6% · 약 75% · $0.07 / gpt-4.1-mini 91~93% · 67% (바닥선 70% 아래) · $0.09

```bash
# 공식 (12/14): gpt-5.4-mini · low. 라벨은 r4
uv run python -m judge.run_m1 --answers ../data/m0/answers-tune.jsonl --out ../data/m1/m1-korag.jsonl \
  --model gpt-5.4-mini --temperature none --reasoning-effort low \
  --labels ../data/labels/korag/labels-korag-r4.csv --price-in 0.75 --price-out 4.5 --limit 3
```

### m2: m1 + 숫자 · 날짜 경고 (grep, #114)

`--grep`을 붙이면 m2예요. 코드가 정답과 봇 답의 숫자 · 날짜 · 시간을 먼저 대조해서(`judge/grep_warn.py`, 숫자 비교는 `judge/numbers.py`) 어긋난 걸 경고로 프롬프트에 붙이고, 최종 판정은 LLM이 해요.

- 경고 두 가지: `missing`(정답에 있는데 봇 답에 없음) · `extra`(봇 답에만 있음, **missing이 있을 때만** 줌. 맞는 설명을 덧붙인 경우가 많아서)
- 경고가 없는 답은 m1과 프롬프트가 똑같아요 (캐시를 같이 쓰고, 차이는 경고 효과뿐)
- 규칙(m0) 판정과 경고는 판정의 `detail`에 같이 남아요 (최종 판정에는 안 씀, m6 Jev 비교용)
- 판정 표시(setup)에 `grep: g-해시`가 붙어요. 경고 규칙을 바꾸면 예전 결과 파일에 이어 쓰지 않고 멈춰요

| gpt-5.4-mini · low, korag 162 (r4), 각 2회 | 재현율 | 정밀도 | 3단계 일치 | 흔들림 (두 회차 사이 3단계 / 이진) |
| --- | --- | --- | --- | --- |
| m1 | 94.6% · 92.9% | 84.1% · 77.6% | 132 · 125 | 12 / 8 |
| m2 (`--grep`) | 94.6% · 94.6% | 81.5% · 81.5% | 131 · 131 | 6 / 4 |
| m2, 프롬프트 v1.4 (m4 #173, 12/23) | 94.6% · 94.6% | 82.8% · 81.5% | 133 · 130 | 16 / 7 |

공공 80(사람 최종 라벨, 각 2회, 12/23)으로도 확인: v1.3 89.5% · 94.7% / 77.3% · 66.7% / 일치 71 · 66 / 흔들림 6 · 5, v1.4 84.2% · 94.7% / 64.0% · 75.0% / 일치 65 · 69 / 흔들림 7 · 7. 차이는 흔들림 안이고, 대화 없이 받은 답에 `clarified`를 붙인 경우는 v1.3 3번 → v1.4 0번 (v1.4의 목적).

모델을 바꾼 뒤로 m1과 m2의 재현율 · 정밀도 차이는 흔들림 안이에요 (두 회차 모두 같은 쪽으로 바뀐 문항 0개). m2는 **판정이 덜 흔들려요** (두 회차 사이 바뀐 판정이 절반).

### 왜 틀렸나: 원인 분석 (#358)

채점이 끝난 답 중 맞지 않은 것만 받아 원인을 적어요. 판정은 바꾸지 않아요.

1. `judge/cause.py`: 정답 쪽과 봇이 본 글을 코드로 비교해요 (AI 안 부름). 분명하면 여기서 끝나요.
2. `judge/cause_agent.py`: 애매한 답만 에이전트가 조사해요. 원문 찾기 · 쪽 열기 · 봇이 본 글 보기 · 정답 원문을 주고 다시 묻기 중에서 스스로 골라요 (답 하나에 최대 5번, 다시 묻기는 1번). 증거 문장이 있어야 할 자리에 정말 있는지는 코드가 확인하고, 못 찾으면 `unknown`으로 끝내요. 정답 쪽에서 봇이 못 본 줄은 코드가 먼저 찾아 보여 줘요. 에이전트의 결론은 늘 추정(`sure: false`)이에요.

답 파일에 `type`이 있어야 함정 질문(`trap`)인지 알 수 있어요. 없으면 정답 쪽이 빈 질문은 `unknown`으로 두고 에이전트에 넘겨요.

```bash
uv run python -m judge.run_cause --answers <답> --verdicts <판정> --out ../data/cause.jsonl                # 1단계만
uv run python -m judge.run_cause --answers <답> --verdicts <판정> --out ../data/cause.jsonl --pdf <문서 폴더> \
  --model gpt-5.4-mini --temperature none --reasoning-effort low --price-in 0.75 --price-out 4.5 --max-usd 0.5   # 2단계까지
```

돈이 들기 전에 `--dry-run`으로 몇 개가 넘어가는지와 최대 비용을 먼저 보세요. 봇에게 다시 물으려면 `--bot <설정 파일>`을 더해요.

## connect: 봇 연결

질문 파일을 봇의 HTTP API(`POST /chat`)에 하나씩 묻고, 답을 [docs/data-format.md](../docs/data-format.md)의 "답" 모양으로 저장해요. 저장한 파일은 m0에 그대로 넣어 채점할 수 있어요.

| 파일 | 하는 일 |
| --- | --- |
| `connect/http_bot.py` | `ask()`: 질문 하나 보내고 답 · 근거 · llm 받기. 근거 조각 번호는 `chunk_id`로 맞춤 (예전 이름 `chunkId`도 받음) |
| `connect/run_ask.py` | 질문 파일 → 답 파일. 멈춘 데서 이어 하기 |
| `connect/bots/*.json` | 봇 설정 (주소 · 질문 칸 이름 · 기다릴 시간). 비밀값은 적지 않아요 |

### 실행 (이 폴더에서, 봇을 먼저 켠 뒤)

```bash
uv run python -m connect.run_ask --bot connect/bots/v1-alvin777-max.json --questions <질문.jsonl> --out <답.jsonl>
uv run python -m judge.run_m0 --answers <답.jsonl> --out <판정.jsonl>
```

- 질문 파일 한 줄: `{"id", "type", "text", "gold_answer", "gold_source", "gold_pages"}`. `gold_*`는 m0 채점용으로 답 파일에 그대로 옮겨 적어요
- `--limit 3`: 앞에서 3개만 (시험 삼아 돌릴 때)
- 다시 실행하면 그 봇이 성공한 질문은 건너뛰고 실패한 질문만 다시 물어요
- 봇은 `(name, version)`으로 나눠요. 버전은 `v번호-장르`(예: `v1-finance`)라서 같은 장르의 v1 봇 여러 개가 같은 버전이어도, 봇 설정의 `name`이 다르면 한 답 파일에 같이 쌓을 수 있어요

### 외부 챗봇 API (#101)

API 모양이 우리 봇과 다른 외부 봇도 설정만 더하면 붙어요. 안 적은 칸은 우리 봇 모양 그대로예요.

```json
{
  "name": "some-bank-bot", "version": "v1-finance",
  "url": "https://api.example.com/v1/chat",
  "headers": { "Authorization": "Bearer ${SOME_BANK_BOT_KEY}" },
  "request":  { "body": { "query": "{question}", "user": "marker" } },
  "response": { "answer_path": "data.reply", "llm_path": "meta.model", "sources_path": "data.refs" }
}
```

| 칸 | 뜻 | 안 적으면 |
| --- | --- | --- |
| `headers` | 보낼 헤더. `${이름}`은 레포 맨 위 `.env`의 값으로 바뀌어요 | `Content-Type`만 |
| `request.body` | 보내는 모양 틀. `"{question}"` 자리에 질문이 들어가요 (문장 속에 있어도 됨) | `{question_field: 질문}` (기본 `message`) |
| `response.answer_path` | 답이 있는 곳. 점으로 이어요, 목록은 번호 (`choices.0.message.content`) | `answer` |
| `profile` | 봇 설명서 (주제 · 대상 · 해야 할 것 · 하면 안 되는 것). 모양은 `docs/data-format.md` "봇 설명서". 봇에게는 보내지 않아요 | 설명서 없음 |
| `response.llm_path` · `sources_path` | LLM 이름 · 근거가 있는 곳 (없어도 돼요) | `llm` · `sources` |

- **키는 봇 설정에 직접 적지 말고** `${이름}`만 적고, 값은 `.env`에 넣어요 (`.env.example`에는 이름만)
- `.env`에 그 이름이 없으면 봇을 부르기 전에 바로 멈춰요. 에러 메시지에 키 값은 나오지 않아요
- 저장되는 답 파일은 외부 봇이어도 data-format "답" 모양 그대로예요
- 대화 이어 가기(세션)는 아직 없어요 (되묻기 m4 때)

### 봇이 아프거나 고장 났을 때

| 봇 응답 | 어댑터 |
| --- | --- |
| 429 · 5xx · 시간 초과 · 연결 끊김 | 기다렸다 다시 (2초 → 4초, `Retry-After`가 오면 그만큼, 최대 3번). 다 실패하면 그 질문에 `error`를 적고 다음 질문 |
| 그 밖의 4xx (401 키 오류 · 404 주소 오류 등) | 바로 전체 멈춤. 설정을 고쳐야 해요 |
| 200인데 JSON이 아니거나 `answer`가 없음 | 그 질문에 `error`를 적고 다음 질문 |
| 질문 5개가 연달아 실패 | 전체 멈춤 (키 오류를 500으로 돌려주는 봇도 있어서) |

봇 설정에서 `timeout_sec` · `max_attempts` · `retry_base_sec`로 바꿀 수 있어요. 리랭커를 쓰는 느린 봇은 `timeout_sec`을 늘려요.

## ui: 개발자 화면 (#213)

서버 · DB 없이, 채점 결과 파일만 읽어서 `marker ui` 창에 그려요 (`docs/judging.md` "③ 개발자 화면"). 모든 메뉴(검사 목록 · 새 검사 · 실시간 · 결과 · 비교 · 시험지 · 문서)가 실제 값이에요.

```bash
uv sync --extra ui    # 창(pywebview). 없으면 브라우저로 열어요
uv run --extra ui python -m ui.dashboard m2_run1.jsonl m2_run2.jsonl --answers answers_80.jsonl --labels labels_80.csv
uv run python -m ui.dashboard m2_run1.jsonl --answers answers_80.jsonl --out dash.html   # 창 없이 파일만
```

- 판정 파일을 여러 개 주면 첫 파일이 지금 검사, 나머지는 검사 목록에 나와요. "결과 보기 →"를 누르면 그 검사 결과로 바뀌어요
- 문서: `data/` 아래 PDF를 화면을 열 때 하나씩 읽어요 (`evidence/reader.py`, 표 찾기는 끔). 쪽 글 · OCR이 필요한 쪽 · 그 쪽을 근거로 쓴 문항(`gold_source` · `gold_pages`, 봇의 `sources`)이 보여요. 문서 이름은 `gold_source`와 맞춰요
- 판정은 쉬운 이름과 코드 이름을 같이 보여 줘요 ("문서와 다름" + `contradiction`)
- 보여 주는 것: 오답 · 부분 · LLM이 채점한 답 · 채점 실패 · 답 하나당 채점 시간 · 비용, 문항 목록(판정 · 이유 · 빠진 내용 · 정답 쪽), 사람 라벨이 있으면 혼동행렬 · 재현율 · 정밀도
- 부분은 재현율 · 정밀도에서 틀림 쪽 (`judge/run_m0.py`와 같은 표). 키는 "설정됨 / 없음"만 보이고 값은 화면 데이터에 안 들어가요. 창은 `127.0.0.1`에서만 열려요
- 새 검사의 봇 칸에서 봇 설명서를 적을 수 있어요. "저장"이나 "검사 시작"을 누르면 봇 설정 파일의 `profile`에 들어가요 (설치본의 예시 봇은 못 고쳐요)
- 옵션 창에서 바꿀 수 있는 것은 테마 · 글꼴 · 글자 크기 · 밀도와 OpenAI 키예요. 보기 설정은 `~/.marker/ui.json`에, 키는 `.env`에만 저장돼요 (#355). 나머지 줄은 지금 쓰는 값을 보여 주거나 "준비 중"이에요. 영어 화면도 준비 중이에요
- 화면 틀 `ui/app.html`은 디자인 시안(개발자 화면 `ko.html`)을 `ui/build_template.py`로 고친 거예요. 시안이 바뀌면 그 스크립트를 다시 돌려요

## evidence: 근거 검색 (#93)

문서를 쪽마다 읽고, 검색어(질문 · 정답 · 봇이 한 말)의 근거가 있을 **쪽**을 찾아요. 채점기가 근거를 보고 판정하게 하는 바탕이에요 (채점기 연결은 다음 작업).

| 파일 | 하는 일 |
| --- | --- |
| `evidence/reader.py` | PDF → 쪽마다 글. 엔진은 PyMuPDF가 깔려 있으면 PyMuPDF(서버), 없으면 pypdf(개발자 모드 기본). `MARKER_PDF_ENGINE=pymupdf` · `pypdf`로 고를 수 있음. 표가 있는 쪽은 표를 행 · 열 제목이 붙은 마크다운 표로 넣어요 (`evidence/tables.py`). 결과 모양은 같고 `engine` 칸에 어느 엔진인지 남아요. 그림 · 스캔 쪽은 OCR이 필요하다고 `scan` 칸에 표시 (규칙 v4, LLM 없음. OCR 붙이기는 m3.1) |
| `evidence/index.py` | 글자 2개 + BM25Okapi, 임베딩(500자 조각 → 쪽마다 가장 높은 점수), 둘을 0.5 : 0.5로 섞어 찾기 |
| `evidence/embed.py` | 임베딩 모델 (기본 `dragonkue/BGE-m3-ko`). 조각 벡터는 저장해 두고 다시 씀 |
| `evidence/tables.py` | PyMuPDF 표 → 마크다운 표. 합친 칸을 칸 좌표로 채우고, 여러 줄 열 제목은 "위 · 아래"로 합치고, 표 제목(표 안 제목 줄 또는 바로 위 1~2줄)을 붙여요 |
| `evidence/split.py` | 500자 조각 자르기 (langchain과 같은 결과, 라이브러리 없이) |
| `evidence/search.py` | 명령 하나로 찾아 보기 |
| `evidence/highlight.py` | PDF에서 정답 숫자만 칠할 자리(네모) 찾기. 근거 문장 안에서만 찾고, 확실하지 않으면 빈 목록이라 화면은 쪽만 열어요. PyMuPDF가 있어야 하고 LLM은 안 써요. 아직 화면에는 안 붙임 |

```bash
uv sync --extra embed      # 임베딩까지 쓸 때만 (sentence-transformers + torch, 무거움)
uv run python -m evidence.search --pdf ../data/docs "질문" -k 3
uv run python -m evidence.search --pdf ../data/docs --no-embed "질문"   # BM25만
```

- 결과: `[{chunk_id, doc_id, source, page, text, score}]`. `chunk_id`는 `<문서 id>-p<쪽>`이고 판정의 `evidenceChunkId`에 들어갈 MARKER 조각 번호예요
- 왜 이 조합인지 (12/13 실험, 팀 튜닝 시험지 144문항, 전체/최저 장르)

| 검색 | 질문만으로 정답 쪽 5위 안 | 봇이 덧붙인 말의 근거 5위 안 | 그 근거가 1위 |
| --- | --- | --- | --- |
| BM25만 | .847 / .750 | .821 / .714 | .410 |
| **BM25 + BGE-m3-ko (지금 코드)** | **.924 / .833** | **.846 / .727** | **.538** |

- 임베딩 없이도 돌아가요(BM25만). GPU가 없으면 임베딩이 느려요 (시험 문서 2,286쪽: GPU 약 2분, 노트북 CPU 1~2시간)
- **PDF 엔진 (#184, 12/17 조영동 결정)**: 서버는 PyMuPDF(AGPL-3.0) + 표 구조화, 개발자 모드 기본은 pypdf. 표 읽기는 선택 설치 `uv sync --extra pymupdf` (라이선스 · 개발자 PC 속도 · 표 이득은 새 문항으로 다시 재서 확정)
  - 어려운 표 질문 30개 × 3회 (튜닝용 문서 8개, 500자 조각 검색): PyMuPDF 표 83/90 · pypdf 77 · pdfplumber 74 · VLM 73 · docling 50
  - 표가 줄글로 풀리면 조각에서 "45 이하"가 야간 값인지 주간 값인지 열 제목과 떨어져요
  - 위 근거 검색 점수(144문항)는 표 구조화 뒤에도 같아요: BM25 + BGE-m3-ko 질문 쪽@5 .924/.833 → .917/.833, 질문+정답 .979/.917 → .979/.917 (1문항 안팎, pypdf도 .924/.833)
  - 읽는 시간: 표 찾기 때문에 쪽당 약 0.3초 (시험 문서 2,286쪽 약 12분, pypdf는 1분). 쪽 글은 한 번 읽고 저장해서 다시 써요
- **pypdf로 바꿨을 때 OCR 표시가 되는 범위**: pypdf는 그림의 쪽 위 위치 · 크기를 몰라요
  | 규칙 | PyMuPDF | pypdf |
  | --- | --- | --- |
  | 1. 글자 층 없음 (50자 미만) | ✅ | ✅ |
  | 2. 쪽 전체 그림 + 글자 300자 미만 | ✅ (가장 큰 그림 90% 이상) | 추정 (그림이 하나라도 있으면, `쪽 전체 그림(추정)`) |
  | 3. 글자 층 깨짐 | ✅ | ✅ |
  | 4. 그림이 많은 쪽 (`image_rich`, 차트 속 숫자) | ✅ | ❌ 늘 False |
  | 로고처럼 반복되는 그림 빼기 | ✅ | ❌ |
