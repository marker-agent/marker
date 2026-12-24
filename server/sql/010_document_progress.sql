-- =========================================================
-- 010_document_progress.sql
-- 문서 처리(글자 읽기 → 자르기 → 저장)의 실패 이유와 시작 시각 (docs/api.md "문서")
-- 실행 계정: markeradminister (AWS DB 반영 완료 2026-12-24, DBeaver)
--
-- 왜: 처리가 실패해도 이유를 적을 곳이 없고,
--     작업자가 죽어 running으로 남은 문서를 언제 시작했는지 몰라서 정리할 수 없어요.
-- 조각 수(chunks) · 임베딩한 수(chunksDone)는 칸 없이 chunk · chunk_embedding 개수로 세요.
-- 칸 두 개를 더하기만 해서 지금 있는 줄과 다른 코드에는 영향이 없어요.
-- =========================================================

BEGIN;

ALTER TABLE marker.document
  ADD COLUMN fail_reason VARCHAR(100),   -- 짧은 이유만 (에러 원문 · 경로 없음). failed가 아니면 NULL
  ADD COLUMN started_at  TIMESTAMPTZ;    -- 작업자가 문서를 집은 시각. 아직이면 NULL

COMMIT;
