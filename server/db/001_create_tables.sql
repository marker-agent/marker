-- =========================================================
-- 001_create_tables.sql
-- MARKER DB 만들기 (2026-12-07 AWS DB 기준)
-- PostgreSQL 16 + pgvector, DB 이름 marker
-- 실행 계정: markeradminister (최초 관리자)
-- 설명은 docs/db.md
-- =========================================================

-- ---------- 0. DB 설정: 서버 크기마다 달라서 여기서는 실행 안 함 (docs/db.md "서버 설정") ----------
-- ALTER SYSTEM SET shared_buffers = '1GB';
-- ALTER SYSTEM SET maintenance_work_mem = '512MB';

-- ---------- 1. 스키마 ----------
CREATE SCHEMA chatbot;   -- 챗봇이 답할 때 씀
CREATE SCHEMA marker;    -- MARKER가 채점할 때 씀 (두 스키마 사이 FK 없음)

-- ---------- 2. 권한 ----------
-- 팀원 권한 묶음: 데이터만 (표 구조 바꾸기 · TRUNCATE 없음)
CREATE ROLE team_rw NOLOGIN;
GRANT USAGE ON SCHEMA chatbot, marker TO team_rw;
ALTER DEFAULT PRIVILEGES FOR ROLE markeradminister IN SCHEMA chatbot, marker
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO team_rw;
ALTER DEFAULT PRIVILEGES FOR ROLE markeradminister IN SCHEMA chatbot, marker
  GRANT USAGE, SELECT ON SEQUENCES TO team_rw;

-- 팀원 공용 계정 (비밀번호는 여기 적지 말고 실행할 때만 바꿔 넣기)
-- 팀원 공용 계정: 아래 줄은 실행되지 않아요.
-- 비밀번호를 직접 정해서 이 줄만 따로 실행하세요. 정한 비밀번호는 레포에 적지 마세요.
-- CREATE ROLE marker LOGIN PASSWORD '여기에_비밀번호' IN ROLE team_rw;

-- ---------- 3. chatbot 스키마 ----------
CREATE TABLE chatbot.chunk (
    chunk_version INT          NOT NULL DEFAULT 1,
    id            TEXT         NOT NULL,                       -- f07-p7-c1 (/chat 응답의 chunk_id)
    source        VARCHAR(500) NOT NULL,
    page          INT          NOT NULL,
    content       TEXT         NOT NULL,
    chunk_type    VARCHAR(10)  NOT NULL DEFAULT '문단'
                  CHECK (chunk_type IN ('문단', '표', '그림')),
    embedding     VECTOR       NOT NULL,                       -- 크기 자유, 색인은 모델별로
    embed_model   VARCHAR(100) NOT NULL,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (chunk_version, id, embed_model)
);

-- ---------- 4. marker 스키마 ----------
CREATE TABLE marker.project (
    id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE marker.bot (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id BIGINT       NOT NULL REFERENCES marker.project(id),
    name       VARCHAR(100) NOT NULL,                          -- botName
    version    VARCHAR(20)  NOT NULL,                          -- v1-finance 등
    endpoint   VARCHAR(500),                                   -- 비우면 답을 파일로 받은 봇
    UNIQUE (project_id, name, version)
);

CREATE TABLE marker.document (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id   BIGINT       NOT NULL REFERENCES marker.project(id),
    bot_id       BIGINT       REFERENCES marker.bot(id),       -- 비우면 프로젝트 공통 문서
    filename     VARCHAR(500) NOT NULL,
    source_type  VARCHAR(20)  NOT NULL CHECK (source_type IN ('upload', 'url', 'bot_api')),
    content_hash VARCHAR(64)  NOT NULL,
    pages        INT,
    parse_method VARCHAR(50),
    UNIQUE NULLS NOT DISTINCT (project_id, bot_id, content_hash)
);

CREATE TABLE marker.chunk (
    id          VARCHAR(100) PRIMARY KEY,
    document_id BIGINT       NOT NULL REFERENCES marker.document(id) ON DELETE CASCADE,
    page        INT          NOT NULL,
    paragraph   INT,
    content     TEXT         NOT NULL,
    embedding   VECTOR,
    embed_model VARCHAR(100) NOT NULL
);

CREATE TABLE marker.question_set (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id BIGINT       NOT NULL REFERENCES marker.project(id),
    name       VARCHAR(100) NOT NULL,
    split      VARCHAR(10)  NOT NULL CHECK (split IN ('tune', 'test'))
);

CREATE TABLE marker.question (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    question_set_id BIGINT       NOT NULL REFERENCES marker.question_set(id),
    code            VARCHAR(50)  NOT NULL,                     -- q48, 000048
    type            VARCHAR(20)  NOT NULL DEFAULT 'short'
                    CHECK (type IN ('short', 'condition', 'trap', 'ambiguous')),
    text            TEXT         NOT NULL,
    expected_answer TEXT,
    source_chunk_id VARCHAR(100) REFERENCES marker.chunk(id),
    gold_source     VARCHAR(500),
    gold_pages      INT[],
    UNIQUE (question_set_id, code)
);

CREATE TABLE marker.run (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    bot_id          BIGINT       NOT NULL REFERENCES marker.bot(id),
    question_set_id BIGINT       NOT NULL REFERENCES marker.question_set(id),
    status          VARCHAR(20)  NOT NULL,
    llm             VARCHAR(100),                              -- /chat 응답의 llm
    started_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    finished_at     TIMESTAMPTZ
);

CREATE TABLE marker.turn (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id      BIGINT  NOT NULL REFERENCES marker.run(id),
    question_id BIGINT  NOT NULL REFERENCES marker.question(id),
    seq         INT     NOT NULL DEFAULT 1,
    is_followup BOOLEAN NOT NULL DEFAULT false,
    prompt      TEXT,
    answer      TEXT,
    latency_ms  INT,
    error       TEXT,
    UNIQUE (run_id, question_id, seq)                          -- 같은 질문 여러 번은 run을 새로
);

CREATE TABLE marker.turn_source (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    turn_id       BIGINT       NOT NULL REFERENCES marker.turn(id) ON DELETE CASCADE,
    rank          INT          NOT NULL,
    source        VARCHAR(500),
    page          INT,
    bot_chunk_ref VARCHAR(200),                                -- 봇이 준 chunk_id 그대로
    text          TEXT
);

CREATE TABLE marker.judge_run (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id         BIGINT      NOT NULL REFERENCES marker.run(id),
    marker_version VARCHAR(20) NOT NULL,                       -- m0, m1 …
    config         JSONB       NOT NULL DEFAULT '{}',
    status         VARCHAR(20) NOT NULL,
    started_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at    TIMESTAMPTZ
);

CREATE TABLE marker.verdict (
    id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    judge_run_id      BIGINT       NOT NULL REFERENCES marker.judge_run(id) ON DELETE CASCADE,
    turn_id           BIGINT       NOT NULL REFERENCES marker.turn(id),
    verdict           VARCHAR(20)                              -- 판정 실패면 NULL
                      CHECK (verdict IN ('grounded', 'unknown_ok', 'clarified', 'partial',
                                         'contradiction', 'hallucination', 'missed', 'duplicate')),
    judge             VARCHAR(10)  NOT NULL CHECK (judge IN ('rule', 'jev', 'llm')),
    score             REAL         CHECK (score BETWEEN 0 AND 1),
    escalated         BOOLEAN      NOT NULL DEFAULT false,
    reason            TEXT,
    evidence_chunk_id VARCHAR(100) REFERENCES marker.chunk(id),
    flags             TEXT[]       NOT NULL DEFAULT '{}',
    missing_points    TEXT[],                                  -- 부분 정답일 때 빠진 내용
    detail            JSONB,                                   -- 버전별 추가 정보, 중간 판정
    judge_ms          INT          CHECK (judge_ms >= 0),      -- 답 하나 채점 시간
    input_tokens      INT,
    output_tokens     INT,
    cost_usd          NUMERIC(10,6),
    UNIQUE (judge_run_id, turn_id),                            -- 최종 판정만 저장
    -- 판정이 비었다 = judge_failed가 있다 (양쪽 방향)
    CONSTRAINT verdict_null_iff_failed
      CHECK ((verdict IS NULL) = ('judge_failed' = ANY(flags))),
    -- flags에는 data-format.md에 정한 값만
    CONSTRAINT verdict_flags_allowed
      CHECK (flags <@ ARRAY['not_in_bot_sources', 'judge_failed', 'no_answer']::text[])
);

CREATE TABLE marker.label (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    turn_id       BIGINT      NOT NULL REFERENCES marker.turn(id),
    labeler       VARCHAR(50) NOT NULL,
    round         INT         NOT NULL DEFAULT 1 CHECK (round >= 1),   -- 라벨 차수
    human_verdict VARCHAR(10) NOT NULL CHECK (human_verdict IN ('correct', 'partial', 'wrong')),
    note          TEXT,
    UNIQUE (turn_id, labeler, round)
);
