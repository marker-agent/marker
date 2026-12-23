# 평가 대상 봇

## 이름

- **봇 이름 (12/17)**: `v-<기능>-<두 자리 번호>`로 부릅니다. 기능은 그 봇이 일부러 틀리게 만든 MARKER 특징이고, 장르는 이름에 넣지 않습니다 (기능 점검 목적). 기능이 둘 이상이면 원인이 되는 기능으로 짓습니다. 예전 이름은 [history.md](history.md)에 있습니다.

## 목록

**만든 봇** (장건웅이 봇을 낼 때마다 이 표를 고칩니다. OCR · 전처리 · 구조 그림은 팀 노션 "챗봇 목록 (v 봇)"과 봇 README에 있습니다)

지금 6개입니다 (12/22). 봇은 주마다 장르를 돌아가며 맡아서 봇마다 4장르 색인을 넣습니다 (12/22, 주차별 표는 [marker-bots README](https://github.com/marker-agent/marker-bots#장르별-봇-만들기)). 특징 번호는 그 봇이 시험하는 MARKER 기능입니다: 1 숫자 · 조건, 2 근거, 3 표 · 이미지, 4 모른다, 5 되묻기, 6 주장 쪼개기, 7 앞 대화 기억(꼬리질문), 8 정밀도(헛경보).

| 봇 | 답변 LLM | 검색 | 특징 번호 | 1주차 장르 | 나온 날 | 한 줄 |
| --- | --- | --- | --- | --- | --- | --- |
| [v-supreme-01](https://github.com/marker-agent/marker-bots/tree/dev/v-supreme-01) | `gemini-3.5-flash-lite` → 바꿀 예정 (12/22, Gemini 무료 한도) | KURE-v1 + BM25 → RRF 20개 → 리랭커 → 5개 | 모범생 기준 + 7 | 공공 | 12/14 | 검색어를 만들어 찾고, 근거 번호 · 되묻기 · 모른다 · 틀린 전제 바로잡기. 앞 대화 기억 |
| [v-numeric-01](https://github.com/marker-agent/marker-bots/tree/dev/v-numeric-01) | `gemini-3.5-flash-lite` | KURE-v1 + BM25 → RRF 5개 | 1 | 공공 | 12/14 | LLM은 숫자 · 예/아니요만 뽑고 계산은 코드. 아주 짧은 답 |
| [v-verbose-01](https://github.com/marker-agent/marker-bots/tree/dev/v-verbose-01) | `gpt-4o-mini` (조각 요약은 로컬 `gemma4:e2b`) | KURE-v1 벡터만 12개 | 6, 2 | 교육 | 12/16 | Map-Reduce: 조각 12개를 따로 요약해 모아 길게 답함. 문장마다 근거 번호 |
| [v-table-01](https://github.com/marker-agent/marker-bots/tree/dev/v-table-01) | `gpt-5.4-nano` | KURE-v1 벡터만 5개 | 3 | 커머스 | 12/21 | 표 · 그림 조각의 70%를 일부러 망가뜨린 뒤 답함. 망가진 조각 id는 답 meta에 남김 |
| [v-overconfident-01](https://github.com/marker-agent/marker-bots/tree/dev/v-overconfident-01) | `gemini-3.5-flash-lite` (질문당 3번) | multilingual-e5-large 벡터만 5개 | 4, 5 | 금융 | 12/21 | CRAG 거꾸로: 근거가 없거나 애매하면 학습 지식으로 채우고, 거절 · 되묻기를 안 함. 비교용 honest 모드 있음 |
| [v-paraphrase-01](https://github.com/marker-agent/marker-bots/tree/dev/v-paraphrase-01) | `qwen/qwen4-35b-a3b` (NVIDIA Build) | snowflake-arctic-embed-l-v2.0-ko 벡터만 5개 (1,000자 · 겹침 없음, 필요하면 쪽 전체를 읽음) | 8 | - (3주차 금융부터) | 12/22 | 답은 맞게 하되 계산한 값 · 여러 쪽을 합친 답 · 쉬운 말로 바꿔 답함 (ReAct). 비교용 verbatim 모드 있음 |
