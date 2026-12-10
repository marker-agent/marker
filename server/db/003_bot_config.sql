-- =========================================================
-- 003_bot_config.sql
-- 봇 연결 설정을 JSON 한 칸에 저장
-- 실행 계정: markeradminister (AWS DB 반영 완료 2026-12-08)
--
-- 왜: 연결 방식(REST API · 웹 위젯 · 앱)마다 필요한 칸이 달라서 칸을 여러 개 만들지 않고 JSON 한 칸에 담아요.
--     들어가는 것: connector · headers · request · response (docs/api.md "봇 등록")
--     키 값은 넣지 않고 ${이름}만 넣어요. 실제 값은 서버 .env에.
--     endpoint 칸은 그대로 둬요 (비우면 답을 파일로 받은 봇).
-- =========================================================

ALTER TABLE marker.bot ADD COLUMN config JSONB NOT NULL DEFAULT '{}';
