# agent

기술 스택이 정해지면 여기에 시작 방법을 적습니다.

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
| `flags` | `partial` · `refused`(문서에 답이 있는데 모른다고 함) · `not_in_bot_sources`(맞다고 봤는데 봇 근거에 정답 쪽 없음) · `no_answer` |

부분 정답의 `verdict`는 정해질 때까지 `grounded` + `flags: ["partial"]`로 둬요.

### 실행 (이 폴더에서)

```bash
pytest -q                                   # LLM 안 부름
python -m judge.run_m0 --answers ../data/m0/answers-tune.jsonl --out ../data/m0/m0-tune.jsonl
python -m judge.run_m0 --answers ... --out ... --labels ../data/m0/labels.csv   # 사람 라벨과 비교
```

- `answers-tune.jsonl`: marker-bots `korag-admin/collect.py`가 저장한 답 (82문항 × v1 · v2). 답은 다시 받지 않고 고정해서 써요
- `labels.csv`: `id, version, label(정답/부분/오답)`
- `data/`는 git 제외. 시험용 28문항은 열지 않아요
