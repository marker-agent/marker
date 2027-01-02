"""그림 · 스캔 쪽만 OCR · VLM으로 다시 읽어 그 쪽 글 뒤에 덧붙이기 (#221).

12/13~14 하윤 결정(data/m3/selection, scan.py v4)을 그대로 옮긴 것:
1. **코드가 먼저 고른다**: reader.py의 OCR 표시 규칙 v4가 `scan.needs_ocr`(글자 층 없음 · 쪽 전체 그림 · 깨짐)
   또는 `scan.image_rich`(반복 그림을 뺀 그림 면적 > 10%)를 붙인 쪽만 읽는다. 그 밖의 쪽은 엔진을 부르지 않는다.
2. **두 엔진 다 덧붙인다**: RapidOCR(한국어) + gpt-5.4-nano(VLM). 원래 글은 그대로 두고 뒤에 덧붙인다 (바꿔치기 아님).
   - 왜 덧붙이기: 새 시험지 문서는 모두 글자 층이 있어서 바꿔치면 손해 (PDF 글 100% vs RapidOCR 84% · nano 97%)
   - 왜 두 엔진: 올거나이즈 102문항(그림 22) 상한 92.7, nano 전 쪽 89.9, 두 엔진 덧붙이기(그림 > 10%) 90.4.
     IMAGE_RICH 0.3 → 0.15 → 0.10에서 그림 질문 72% → 83% → 88% (두 엔진)
   - 새 시험지 4장르 기준 읽는 쪽은 251쪽 (전체의 약 11%)

방식 (MARKER_OCR 환경변수 또는 read_pdf(ocr=...))
- both: 두 엔진 (결정한 기본). RapidOCR 설치 + OPENAI_API_KEY가 있으면 기본
- rapidocr: 로컬 · 무료 · 같은 쪽은 늘 같은 결과. 쪽당 약 5~10초 (CPU). 키가 없으면 기본
- vlm: gpt-5.4-nano만 (쪽당 약 $0.0015, 12/13 실험 123쪽 $0.19)
- off: 읽지 않음 (예전과 같음). RapidOCR이 설치돼 있지 않으면 기본
선택 설치 `uv sync --extra ocr` (rapidocr · onnxruntime · pypdfium2). 쪽을 그림으로 바꾸는 건 pypdfium2(Apache-2.0 / BSD)라
PyMuPDF(AGPL) 없이도 돈다. RapidOCR 모델 파일은 처음 실행 때 받는다.
표는 OCR · VLM이 필요 없음: PyMuPDF 표 구조화가 더 나음 (data/m3/table2, 92% vs VLM 73%, #185).
"""

from __future__ import annotations

import base64
import io
import os
from collections.abc import Callable
from pathlib import Path

ENGINES = ("rapidocr", "vlm")
MODES = ("both", "rapidocr", "vlm", "off")
DPI = 200
HEADER = "[그림에서 읽은 글 · {engine}]"
VLM_MODEL = "gpt-5.4-nano"

# 12/13 실험(data/m3/selection/code/extract.py)과 같은 지시. 건후님 marker-bots #68 Gemini 실험과도 같음.
# 프롬프트 레지스트리(agent/prompts, #198)가 합쳐지면 파일로 옮김
VLM_PROMPT = (
    "이 PDF 한 쪽의 내용을 빠짐없이 한국어 텍스트로 옮겨 적어 주세요.\n"
    "- 본문 글자는 그대로 옮겨요.\n"
    "- 표는 마크다운 표로 옮기고, 칸의 숫자 · 단위를 그대로 적어요.\n"
    "- 그래프 · 그림은 제목, 축 이름, 범례, 보이는 숫자 값을 글로 적어요.\n"
    "- 없는 내용을 지어내지 말고, 설명이나 요약은 붙이지 마세요."
)


def engines_for(mode: str) -> tuple[str, ...]:
    if mode not in MODES:
        raise ValueError(f"OCR 방식은 {' · '.join(MODES)} 중 하나여야 해요: {mode!r}")
    return ENGINES if mode == "both" else () if mode == "off" else (mode,)


def available_mode() -> str:
    """MARKER_OCR이 있으면 그것. 없으면 RapidOCR이 설치돼 있을 때 OPENAI_API_KEY가 있으면 both, 없으면 rapidocr. 설치 안 됐으면 off."""
    want = os.environ.get("MARKER_OCR")
    if want:
        engines_for(want)  # 이름 확인
        return want
    try:
        import pypdfium2  # noqa: F401
        import rapidocr  # noqa: F401
    except ImportError:
        return "off"
    return "both" if os.environ.get("OPENAI_API_KEY") else "rapidocr"


def needs_reading(page: dict) -> bool:
    s = page.get("scan") or {}
    return bool(s.get("needs_ocr") or s.get("image_rich"))


def render_png(path: str | Path, page: int, dpi: int = DPI) -> bytes:
    """쪽(1부터)을 PNG로. 한 색뿐인 빈 쪽은 b"" (읽을 것이 없음). pypdfium2 (선택 설치 ocr)."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(path))
    try:
        img = doc[page - 1].render(scale=dpi / 72).to_pil()
    finally:
        doc.close()
    if all(low == high for low, high in img.convert("RGB").getextrema()):
        return b""
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


_RAPID = None


def rapidocr_reader() -> Callable[[bytes], str]:
    """PNG → 글. PP-OCRv5 mobile 한국어 (12/13 실험과 같은 설정). 모델은 한 번만 올린다."""

    def read(png: bytes) -> str:
        global _RAPID
        if _RAPID is None:
            from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR

            v, mt = OCRVersion.PPOCRV5, ModelType.MOBILE
            _RAPID = RapidOCR(
                params={
                    "Det.ocr_version": v,
                    "Det.model_type": mt,
                    "Rec.ocr_version": v,
                    "Rec.model_type": mt,
                    "Rec.lang_type": LangRec.KOREAN,
                }
            )
        from PIL import Image

        out = _RAPID(Image.open(io.BytesIO(png)))
        return "\n".join(t for t in (out.txts or ()) if t.strip())

    return read


def vlm_reader(chat) -> Callable[[bytes], str]:
    """PNG → 글. chat은 judge.llm의 OpenAIChat · CachedChat처럼 (messages, response_format) → Reply. 답은 그냥 글.
    마지막 쪽에 쓴 토큰은 read.tokens에 남겨 add_page_text가 쪽마다 적는다 (비용 세기용)."""

    def read(png: bytes) -> str:
        url = "data:image/png;base64," + base64.b64encode(png).decode()
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": VLM_PROMPT},
                    {"type": "image_url", "image_url": {"url": url}},
                ],
            }
        ]
        r = chat(msgs, {"type": "text"})
        read.tokens = [r.input_tokens, r.output_tokens]
        return r.text.strip()

    return read


def default_readers(engines) -> dict[str, Callable[[bytes], str]]:
    out = {}
    if "rapidocr" in engines:
        out["rapidocr"] = rapidocr_reader()
    if "vlm" in engines:
        from judge.llm import OpenAIChat

        # nano는 minimal을 안 받아서 none (12/13 실험과 같음)
        out["vlm"] = vlm_reader(
            OpenAIChat(VLM_MODEL, temperature=None, reasoning_effort="none")
        )
    return out


def add_page_text(
    pages: list[dict],
    path: str | Path,
    mode: str,
    readers: dict[str, Callable[[bytes], str]] | None = None,
    render: Callable[[str | Path, int], bytes] = render_png,
) -> list[dict]:
    """표시된 쪽만 엔진마다 읽어 글을 덧붙인 새 목록.
    쪽마다 ocr = {mode, engines: {엔진: {chars, tokens(VLM만)} 또는 {error}}}. 한 엔진 · 한 쪽이 실패해도 나머지는 계속.
    readers를 안 주면 mode에 맞는 기본 엔진 (RapidOCR 모델 · VLM 채팅)."""
    engines = engines_for(mode)
    if not engines:
        return pages
    if readers is None:
        readers = default_readers(engines)
    out = []
    for pg in pages:
        if not needs_reading(pg):
            out.append(pg)
            continue
        pg = dict(pg)
        info, parts = {}, []
        try:
            png = render(path, pg["page"])
        except Exception as e:
            pg["ocr"] = {"mode": mode, "error": f"{type(e).__name__}: {e}"[:200]}
            out.append(pg)
            continue
        if not png:
            # 빈 쪽을 VLM에 보내면 "글자가 보이지 않습니다…"라고 답하고, 그 말이 원문으로 들어감 (12/31)
            pg["ocr"] = {"mode": mode, "blank": True}
            out.append(pg)
            continue
        for eng in engines:
            try:
                got = readers[eng](png)
            except Exception as e:  # 모델 · 네트워크 실패가 문서 전체를 막지 않게
                info[eng] = {"error": f"{type(e).__name__}: {e}"[:200]}
                continue
            info[eng] = {"chars": len(got)}
            if getattr(readers[eng], "tokens", None):  # 돈 드는 엔진(VLM)만
                info[eng]["tokens"] = readers[eng].tokens
            if got:
                parts.append(HEADER.format(engine=eng) + "\n" + got)
        pg["ocr"] = {"mode": mode, "engines": info}
        if parts:
            head = pg["text"].rstrip() + "\n\n" if pg["text"].strip() else ""
            pg["text"] = head + "\n\n".join(parts)
        out.append(pg)
    return out
