-- =========================================================
-- 004_attempt_clarify.sql
-- 같은 질문 여러 번 묻기(attempt) · 되묻기(clarify) 저장 (12/9 합의, data-format.md "DB 저장")
-- 실행 계정: markeradminister (AWS DB 반영 완료 2026-12-10)
--
-- 왜: MARKER가 같은 질문을 여러 번 물어 흔들림을 보거나(attempt),
--     m3에서 봇이 되물으면 대화가 여러 말로 이어져요(seq). 두 번호를 섞지 않아요.
--     - attempt = 같은 질문을 몇 번째로 물었나 (1, 2, 3)
--     - seq     = 그 대화 안에서 몇 번째 말인가 (질문 → 되묻기 → 최종 답)
--     지금 DB 데이터(turn 164줄)는 전부 seq 1이라 attempt = 1로 채워지고 막히는 줄은 없어요.
-- =========================================================

-- 1) turn: 몇 번째로 물었나
ALTER TABLE marker.turn
  ADD COLUMN attempt INT NOT NULL DEFAULT 1 CHECK (attempt >= 1);

-- 겹침 방지 키를 (run_id, question_id, seq) → (run_id, question_id, attempt, seq)로
ALTER TABLE marker.turn DROP CONSTRAINT turn_run_id_question_id_seq_key;
ALTER TABLE marker.turn
  ADD CONSTRAINT turn_run_question_attempt_seq_key UNIQUE (run_id, question_id, attempt, seq);

-- 2) question: 애매한 질문에 봇이 되물으면 MARKER가 한 번에 주는 조건 (data-format.md clarifyWith)
ALTER TABLE marker.question
  ADD COLUMN clarify_with TEXT,
  ADD CONSTRAINT question_clarify_only_ambiguous
    CHECK (clarify_with IS NULL OR type = 'ambiguous');

-- 3) verdict: 봇이 되물은 횟수 (data-format.md clarifyCount, 봇 비교용 · 채점에는 안 씀)
--    봇끼리 SQL로 바로 비교하려고 JSONB가 아니라 칸으로 둬요. 상한 3번(안전장치).
ALTER TABLE marker.verdict
  ADD COLUMN clarify_count INT NOT NULL DEFAULT 0 CHECK (clarify_count BETWEEN 0 AND 3);

-- 참고: 판정은 "질문 × attempt"마다 한 줄이에요 (되묻기가 있어도 대화 전체에 하나).
--       verdict.turn_id는 그 대화의 첫 턴(seq = 1)을 가리켜요. 이 약속은 코드에서 지켜요.
