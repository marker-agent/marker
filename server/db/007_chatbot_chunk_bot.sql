-- =========================================================
-- 007_chatbot_chunk_bot.sql
-- 챗봇 조각에 "어느 봇의 조각인지" 칸 추가
-- 실행 계정: markeradminister (AWS DB 반영 완료 2026-12-15, DBeaver)
--
-- 왜: 봇 색인을 Chroma에서 chatbot.chunk로 옮기려는데(장건웅 요청 12/12 · 12/14),
--     봇마다 자르는 방법이 달라 같은 조각 번호(f07-p7-c1)도 내용이 달라요.
--     같은 임베딩 모델(KURE-v1)을 쓰면 기본키가 겹쳐서, 기본키에 bot을 넣어요.
--     장르(domain) 칸은 안 만들어요. 봇 하나가 장르 하나만 맡아서 bot으로 알 수 있어요.
--     지금 chatbot.chunk는 비어 있어서 기본값 없이 NOT NULL로 넣었어요.
-- =========================================================

ALTER TABLE chatbot.chunk ADD COLUMN bot VARCHAR(100) NOT NULL;   -- 예: v-public-temp2

ALTER TABLE chatbot.chunk DROP CONSTRAINT chunk_pkey;
ALTER TABLE chatbot.chunk ADD PRIMARY KEY (bot, chunk_version, id, embed_model);
