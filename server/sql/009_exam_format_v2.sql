-- 009: 2주차 시험지 새 형식 (docs/data-format.md "시험지 · 열쇠 · 지어낸 답", #225)
-- 시험지(_튜닝40)와 열쇠(_열쇠40)는 id로 합쳐서 marker.question 한 줄에 넣어요.
-- 1주차까지 시험지는 그대로 들어가요 (clarify_with 유지, 새 칸은 NULL).
-- 넣지 않는 것: kind · note · premise (사람이 보는 메모), trap_answer · 지어낸 답 (MARKER 실험용, 봇 점수와 섞지 않음)

BEGIN;

-- 1) 질문 종류에 false_premise(틀린 전제) 추가
ALTER TABLE marker.question DROP CONSTRAINT question_type_check;
ALTER TABLE marker.question
  ADD CONSTRAINT question_type_check
    CHECK (type IN ('short', 'condition', 'trap', 'ambiguous', 'false_premise'));

-- 2) 정답 핵심 · 곁가지 (시험지 goldFacts: [{"text": "...", "required": true}, ...])
--    채점기가 곁가지 감점을 안 하려고 읽어요. 없으면 NULL
ALTER TABLE marker.question
  ADD COLUMN gold_facts JSONB,
  ADD CONSTRAINT question_gold_facts_is_array
    CHECK (gold_facts IS NULL OR jsonb_typeof(gold_facts) = 'array');

-- 3) 정답이 있는 곳: 표 · 그림 (열쇠 media). 글이면 NULL
ALTER TABLE marker.question
  ADD COLUMN media VARCHAR(10),
  ADD CONSTRAINT question_media_check
    CHECK (media IS NULL OR media IN ('table', 'image'));

-- 4) 되묻기 가지 (열쇠 clarify: {"botShouldAsk": "...", "branches": [{"userReply", "gold_answer", "goldFacts", "gold_pages"}, ...]})
--    애매한 질문에만. 1주차용 clarify_with는 그대로 둬요
ALTER TABLE marker.question
  ADD COLUMN clarify JSONB,
  ADD CONSTRAINT question_clarify_ambiguous_object
    CHECK (clarify IS NULL OR (type = 'ambiguous' AND jsonb_typeof(clarify) = 'object'));

COMMIT;

-- 확인
-- SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint
--  WHERE conrelid = 'marker.question'::regclass AND contype = 'c' ORDER BY conname;
-- SELECT column_name, data_type FROM information_schema.columns
--  WHERE table_schema = 'marker' AND table_name = 'question' ORDER BY ordinal_position;
