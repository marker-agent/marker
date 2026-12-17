"""그림 · 스캔 쪽을 OCR이나 VLM으로 다시 읽어 그 쪽 글 뒤에 덧붙이기 (#221).

어느 쪽을 읽나: reader.py의 OCR 표시 규칙 v4가 붙인 `scan.needs_ocr` 또는 `scan.image_rich`인 쪽만.
원래 글은 그대로 두고 뒤에 덧붙인다 (바꿔치기 아님). 쪽마다 `ocr` 칸에 어느 방식으로 몇 글자 읽었는지 남긴다.

방식 (MARKER_OCR 환경변수 또는 read_pdf(ocr=...))
- rapidocr: 로컬 OCR, PP-OCRv5 mobile 한국어 모델. 무료 · 같은 쪽은 늘 같은 결과. 쪽당 약 5~8초 (CPU).
  선택 설치 `uv sync --extra ocr` (rapidocr · onnxruntime · pypdfium2). 설치돼 있으면 기본.
  모델 파일은 처음 실행 때 받는다.
- vlm: LLM(기본 gpt-5.4-mini)이 쪽 그림을 보고 글 · 마크다운으로 옮김. **돈이 든다** → 직접 켰을 때만.
  OPENAI_API_KEY 필요. 같은 쪽은 CachedChat으로 다시 부르지 않게 할 수 있음 (read_pdf(vlm_chat=...)).
- off: 읽지 않음 (예전과 같음)

왜 이 둘인가: marker-bots #68 (12/11, 48쪽 · 정답 숫자 137개) 이미지 쪽 pypdf 45% → RapidOCR 한국어 97% · Gemini 93%.
표는 OCR · VLM이 필요 없음: 글자가 있는 PDF의 표는 PyMuPDF 표 구조화가 더 나음 (data/m3/table2, 92% vs VLM 73%).
쪽을 그림으로 바꾸는 건 pypdfium2 (Apache-2.0 / BSD) → PyMuPDF(AGPL) 없이도 OCR이 돈다.
"""

from __future__ import annotations

import base64
import io
import json
import os
from collections.abc import Callable
from pathlib import Path

MODES = ("rapidocr", "vlm", "off")
DPI = 200
HEADER = "[그림에서 읽은 글 · {mode}]"
VLM_MODEL = "gpt-5.4-mini"

# 프롬프트 레지스트리(agent/prompts, #198)가 합쳐지면 파일로 옮김
VLM_SYSTEM = (
    "문서 한 쪽의 그림입니다. 이 쪽에 보이는 글자를 빠짐없이 옮기세요. "
    "표는 행 · 열 제목을 붙인 마크다운 표로, 그래프 · 도표는 제목 · 축 · 항목마다 값을 글로 적으세요. "
    "그림에 없는 내용을 지어내거나 요약하지 마세요. 글자가 없으면 빈 문자열을 답하세요."
)


def available_mode() -> str:
    """쓸 방식: MARKER_OCR이 있으면 그것, 없으면 rapidocr가 설치돼 있을 때 rapidocr, 아니면 off. vlm은 기본으로 고르지 않음."""
    want = os.environ.get("MARKER_OCR")
    if want:
        if want not in MODES:
            raise ValueError(
                f"MARKER_OCR은 {' · '.join(MODES)} 중 하나여야 해요: {want!r}"
            )
        return want
    try:
        import pypdfium2  # noqa: F401
        import rapidocr  # noqa: F401

        return "rapidocr"
    except ImportError:
        return "off"


def needs_reading(page: dict) -> bool:
    s = page.get("scan") or {}
    return bool(s.get("needs_ocr") or s.get("image_rich"))


def render_png(path: str | Path, page: int, dpi: int = DPI) -> bytes:
    """쪽(1부터)을 PNG로. pypdfium2 (선택 설치 ocr)."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(path))
    try:
        img = doc[page - 1].render(scale=dpi / 72).to_pil()
    finally:
        doc.close()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


_RAPID = None


def rapidocr_reader() -> Callable[[bytes], str]:
    """PNG → 글. 모델은 한 번만 올린다. 글상자를 위 → 아래 순서로 줄바꿈해서 잇는다."""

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
    """PNG → 글. chat은 judge.llm의 OpenAIChat · CachedChat처럼 (messages, response_format) → Reply."""
    fmt = {
        "type": "json_schema",
        "json_schema": {
            "name": "page_text",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
                "additionalProperties": False,
            },
        },
    }

    def read(png: bytes) -> str:
        url = "data:image/png;base64," + base64.b64encode(png).decode()
        msgs = [
            {"role": "system", "content": VLM_SYSTEM},
            {
                "role": "user",
                "content": [{"type": "image_url", "image_url": {"url": url}}],
            },
        ]
        return json.loads(chat(msgs, fmt).text).get("text", "").strip()

    return read


def default_vlm_chat():
    from judge.llm import OpenAIChat

    return OpenAIChat(VLM_MODEL, temperature=None, reasoning_effort="low")


def add_page_text(
    pages: list[dict],
    path: str | Path,
    mode: str,
    read: Callable[[bytes], str] | None = None,
    render: Callable[[str | Path, int], bytes] = render_png,
) -> list[dict]:
    """표시된 쪽만 읽어 글을 덧붙인 새 목록. 쪽마다 ocr = {mode, chars} 또는 실패면 {mode, error}.
    read를 안 주면 mode에 맞는 기본 읽기 (rapidocr 모델 · VLM 채팅). 한 쪽이 실패해도 나머지는 계속."""
    if mode == "off":
        return pages
    if mode not in MODES:
        raise ValueError(f"OCR 방식은 {' · '.join(MODES)} 중 하나여야 해요: {mode!r}")
    if read is None:
        read = (
            rapidocr_reader() if mode == "rapidocr" else vlm_reader(default_vlm_chat())
        )
    out = []
    for pg in pages:
        if not needs_reading(pg):
            out.append(pg)
            continue
        pg = dict(pg)
        try:
            got = read(render(path, pg["page"]))
        except Exception as e:  # 모델 · 네트워크 실패가 문서 전체를 막지 않게
            pg["ocr"] = {"mode": mode, "error": f"{type(e).__name__}: {e}"[:200]}
            out.append(pg)
            continue
        pg["ocr"] = {"mode": mode, "chars": len(got)}
        if got:
            pg["text"] = (
                (pg["text"].rstrip() + "\n\n" if pg["text"].strip() else "")
                + HEADER.format(mode=mode)
                + "\n"
                + got
            )
        out.append(pg)
    return out
