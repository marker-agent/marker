-- =========================================================
-- 006_run_document.sql
-- 평가(run)가 채점할 때 쓴 문서 기록 (api.md #154 "평가 ↔ 문서")
-- 실행 계정: markeradminister (AWS DB 반영 완료 2026-12-11, DBeaver)
--
-- 왜: 005의 question_set_document는 "시험지를 만든 문서"만 적어요.
--     사람이 올린 시험지(문서로 만들지 않음)도 평가할 때 문서를 근거로 써요.
--     문서를 지울 때 "그 문서를 쓴 평가"를 찾아 같이 지우려면 이 기록이 필요해요.
--     평가 하나가 문서 여러 개를 쓸 수 있어서 칸이 아니라 연결 표예요.
-- 언제 적나: 평가를 시작할 때(POST /api/runs) 그 평가에 쓰는 문서들을 적어요.
-- =========================================================

CREATE TABLE marker.run_document (
    run_id      BIGINT NOT NULL REFERENCES marker.run(id)      ON DELETE CASCADE,
    document_id BIGINT NOT NULL REFERENCES marker.document(id) ON DELETE CASCADE,
    PRIMARY KEY (run_id, document_id)
);

-- 문서 삭제 순서 (005 순서를 바꿈, 서버가 한 트랜잭션으로)
--   1. 지울 평가 찾기 = (question_set_document로 찾은 시험지의 평가) + (run_document로 찾은 평가)
--      지울 시험지 찾기 = question_set_document로 찾은 시험지만 (사람이 올린 시험지는 남김)
--   2. 평가: label → judge_run(verdict 같이) → turn(turn_source 같이) → run(run_document 같이)
--   3. 시험지: question → question_set (question_set_document 같이)
--   4. document (chunk → chunk_embedding 같이, 다른 데서 가리키던 칸은 SET NULL)
