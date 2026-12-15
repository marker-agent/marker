-- =========================================================
-- 008_flags_style_off.sql
-- 판정 경고 딱지 style_issue · off_question을 flags 허용 목록에 추가
-- 실행 계정: markeradminister (AWS DB 반영 완료 2026-12-15, DBeaver)
--
-- 왜: data-format.md(#179, 12/14 · 12/15 회의)에서 flags에 경고 딱지 2개를 넣기로 했어요.
--     점수와 따로 붙이는 딱지라 verdict는 그대로예요. 칸은 이미 있어서 허용 목록만 넓혀요.
--     - style_issue : 말투가 서비스에 안 맞음 (반말 · 영어 섞임 · 너무 길고 어려움)
--     - off_question: 물은 것과 답 모양이 안 맞음 (예/아니요 질문에 예/아니요 없음 등)
-- =========================================================

ALTER TABLE marker.verdict DROP CONSTRAINT verdict_flags_allowed;
ALTER TABLE marker.verdict ADD CONSTRAINT verdict_flags_allowed
  CHECK (flags <@ ARRAY['not_in_bot_sources', 'judge_failed', 'no_answer',
                        'style_issue', 'off_question']::text[]);
