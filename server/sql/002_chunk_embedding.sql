-- =========================================================
-- 002_chunk_embedding.sql
-- MARKER 조각의 임베딩을 모델별 표로 분리
-- 실행 계정: markeradminister
--
-- 왜: marker.chunk는 키가 id 하나라서 같은 조각을 임베딩 모델 2개로 넣을 수 없고,
--     BM25만 쓰는 조각도 embed_model을 지어내야 했어요.
--     question.source_chunk_id · verdict.evidence_chunk_id가 chunk.id를 가리키고 있어서
--     chunk의 키는 그대로 두고, 임베딩만 따로 뺐어요.
--     - 조각 글(본문)은 chunk에 한 번만
--     - 임베딩은 chunk_embedding에 모델마다 한 줄 (BM25만 쓰면 줄이 없음)
-- =========================================================

-- 1) 자르기 번호: 자르는 방법이 바뀌면 2, 3 … (조각 id에도 버전을 넣어 겹치지 않게)
ALTER TABLE marker.chunk
  ADD COLUMN chunk_version INT NOT NULL DEFAULT 1 CHECK (chunk_version >= 1);

-- 2) 모델별 임베딩 표
CREATE TABLE marker.chunk_embedding (
    chunk_id    VARCHAR(100) NOT NULL REFERENCES marker.chunk(id) ON DELETE CASCADE,
    embed_model VARCHAR(100) NOT NULL,
    embedding   VECTOR       NOT NULL,                         -- 크기 자유, 색인은 모델별로
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (chunk_id, embed_model)
);

-- 3) chunk에서 임베딩 칸 빼기 (지금 marker.chunk는 비어 있어서 옮길 데이터 없음)
ALTER TABLE marker.chunk
  DROP COLUMN embedding,
  DROP COLUMN embed_model;

-- 참고: 색인은 모델이 정해지면 모델마다 하나씩
-- CREATE INDEX ON marker.chunk_embedding USING hnsw ((embedding::vector(1024)) vector_cosine_ops)
-- WHERE embed_model = 'nlpai-lab/KURE-v1';
