-- =========================================================
-- 005_kind_status_set_document.sql
-- api.md(#154) 화면에 필요한 칸 + 문서 삭제(전부 지우기) 준비
-- 실행 계정: markeradminister (AWS DB 반영 완료 2026-12-11, DBeaver)
-- =========================================================

-- 1) turn: 되묻기(clarify) / 꼬리질문(followup) 구분. 첫 질문(seq 1)은 NULL
--    is_followup(참/거짓)으로는 둘을 못 나눠서 kind로 바꾸고 is_followup은 지움
--    (지금 turn 164줄은 전부 is_followup = false라 잃는 데이터 없음)
ALTER TABLE marker.turn
  ADD COLUMN kind VARCHAR(10) CHECK (kind IN ('clarify', 'followup'));
ALTER TABLE marker.turn DROP COLUMN is_followup;

-- 2) document: 처리 상태 (업로드 → 읽기 · 자르기 · 임베딩, Celery 일꾼이 바꿈)
--    done이 아니면 평가 시작을 막음 (409 documents_not_ready)
ALTER TABLE marker.document
  ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'queued'
    CHECK (status IN ('queued', 'running', 'done', 'failed'));

-- 3) 시험지(골드셋) ↔ 문서: 시험지 하나를 문서 여러 개로 만들 수 있어서 잇는 표
--    문서를 지우면 이 문서로 만든 시험지와 그 평가를 서버가 같이 지움 (api.md DELETE /documents)
--    함정 질문은 조각을 안 가리켜서, 질문이 아니라 시험지 단위로 이어야 함
CREATE TABLE marker.question_set_document (
    question_set_id BIGINT NOT NULL REFERENCES marker.question_set(id) ON DELETE CASCADE,
    document_id     BIGINT NOT NULL REFERENCES marker.document(id)     ON DELETE CASCADE,
    PRIMARY KEY (question_set_id, document_id)
);

-- 4) 이 문서로 만들지 않은 시험지의 질문 · 판정이 이 문서 조각을 가리키는 경우:
--    질문 · 판정은 남기고 가리키는 칸만 비움 (문서 삭제가 막히지 않게)
ALTER TABLE marker.question DROP CONSTRAINT question_source_chunk_id_fkey;
ALTER TABLE marker.question
  ADD CONSTRAINT question_source_chunk_id_fkey
    FOREIGN KEY (source_chunk_id) REFERENCES marker.chunk(id) ON DELETE SET NULL;
ALTER TABLE marker.verdict DROP CONSTRAINT verdict_evidence_chunk_id_fkey;
ALTER TABLE marker.verdict
  ADD CONSTRAINT verdict_evidence_chunk_id_fkey
    FOREIGN KEY (evidence_chunk_id) REFERENCES marker.chunk(id) ON DELETE SET NULL;

-- 참고: 문서 삭제 순서 (서버가 한 트랜잭션으로)
--   1. question_set_document로 이 문서로 만든 시험지 찾기
--   2. 그 시험지의 평가: label → judge_run(verdict 같이 지워짐) → turn(turn_source 같이) → run
--   3. 그 시험지의 question → question_set (question_set_document 같이 지워짐)
--   4. document (chunk → chunk_embedding 같이 지워짐)
