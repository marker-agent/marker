"""PDF를 쪽마다 글로 읽기 + 그 쪽을 OCR로 다시 읽어야 하는지 규칙으로 표시.

엔진 두 개 (#184: 12/14 결정 "기본 pypdf"를 12/15 표 실험으로 바꿈)
- **PyMuPDF** (AGPL-3.0): 기본. 표가 있는 쪽은 표를 '행 · 열 제목이 붙은 마크다운 표'로 바꿔 넣음 (tables.py).
  그림 위치 · 크기를 알아서 OCR 표시도 정확함. 표 찾기 때문에 쪽당 약 0.3초 (표 끄면 `tables=False`)
- **pypdf** (BSD): `MARKER_PDF_ENGINE=pypdf` 또는 PyMuPDF가 없을 때. 표 구조 없음 (scan.tables = None)
- 결과 모양은 두 엔진이 같음: [{doc_id, source, page, text, scan, engine}]. 표가 없는 쪽의 글은 예전(get_text)과 같음

OCR 표시 규칙 v4 (LLM 없음, 기준값은 실험으로 맞춤)
  1. 글자 층이 거의 없음: 글자 수 < MIN_CHARS
  2. 쪽 전체가 그림이고 글자 층이 얇음: 가장 큰 그림 >= FULL_IMAGE 이고 글자 < THIN_CHARS
  3. 글자 층이 깨짐: 한국어 문서에 나올 리 없는 문자(U+0300~U+08FF) + (cid:숫자) 비율 > BROKEN_RATIO
  4. 그림이 많은 쪽(image_rich): 반복 그림을 뺀 그림 면적 > IMAGE_RICH (차트 속 숫자가 그림인 쪽)
     한 문서에서 REPEAT쪽 이상 똑같이 나오는 그림(로고 · 머리 장식)은 뺌

pypdf에서 OCR 표시가 되는 범위 (그림의 쪽 위 위치 · 크기를 알 수 없어서)
  - 규칙 1 · 3: 그대로 됨 (글자 수 · 깨진 글자만 봄)
  - 규칙 2: **추정**. 그림이 하나라도 있고 글자 < THIN_CHARS면 "쪽 전체 그림(추정)". 면적은 모름
  - 규칙 4: **안 됨**. image_rich는 늘 False, image_ratio · biggest_image는 None (차트 속 숫자 쪽을 못 잡음)
  - 반복 그림 빼기: 안 됨
걸린 쪽은 OCR · VLM으로 다시 읽은 글을 원래 글 뒤에 덧붙여요 (바꿔치기 아님, evidence/ocr.py, #221).
"""

from __future__ import annotations

import os
import re
from collections import Counter
from pathlib import Path

MIN_CHARS = 50
FULL_IMAGE = 0.9
THIN_CHARS = 300
BROKEN_RATIO = 0.1
IMAGE_RICH = 0.10
REPEAT = 3

ENGINES = ("pymupdf", "pypdf")
_BAD = re.compile("[" + chr(0x0300) + "-" + chr(0x08FF) + "]")
_CID = re.compile(r"\(cid:\d+\)")


def available_engine() -> str:
    """쓸 엔진: 환경변수 MARKER_PDF_ENGINE이 있으면 그것, 없으면 PyMuPDF가 설치돼 있을 때 pymupdf, 아니면 pypdf."""
    want = os.environ.get("MARKER_PDF_ENGINE")
    if want:
        if want not in ENGINES:
            raise ValueError(
                f"MARKER_PDF_ENGINE은 {' · '.join(ENGINES)} 중 하나여야 해요: {want!r}"
            )
        return want
    try:
        import pymupdf  # noqa: F401

        return "pymupdf"
    except ImportError:
        return "pypdf"


def text_stats(text: str) -> dict:
    """글자 수 · 깨진 글자 비율 (두 엔진 공통)."""
    s = re.sub(r"\s", "", text)
    broken = (len(_BAD.findall(text)) + len(_CID.findall(text))) / max(len(s), 1)
    return {"chars": len(s), "broken_ratio": round(broken, 3)}


def decide(st: dict) -> dict:
    """수치 → {needs_ocr, image_rich, reason}. 둘 중 하나라도 참이면 OCR 글을 덧붙일 쪽.

    st의 image_ratio · biggest_image가 None이면(pypdf) 그림 면적 규칙은 건너뛰고, has_image로 규칙 2만 추정한다."""
    reason = []
    if st["chars"] < MIN_CHARS:
        reason.append("글자 층 없음")
    if st.get("biggest_image") is not None:
        if st["biggest_image"] >= FULL_IMAGE and st["chars"] < THIN_CHARS:
            reason.append("쪽 전체 그림")
    elif st.get("has_image") and MIN_CHARS <= st["chars"] < THIN_CHARS:
        reason.append("쪽 전체 그림(추정)")
    if st["chars"] >= MIN_CHARS and st["broken_ratio"] > BROKEN_RATIO:
        reason.append("글자 층 깨짐")
    rich = st.get("image_ratio") is not None and st["image_ratio"] > IMAGE_RICH
    return {"needs_ocr": bool(reason), "image_rich": rich, "reason": reason, **st}


def parse_pages(spec: str | None) -> set[int]:
    """ "49-57,60" → {49, ..., 57, 60}. 문서 목록의 rag_exclude_pages 칸 모양."""
    out = set()
    for part in filter(None, (spec or "").split(",")):
        a, _, b = part.strip().partition("-")
        out |= set(range(int(a), int(b or a) + 1))
    return out


# ── PyMuPDF (기본) ──────────────────────────────────────────


def _pymupdf_pages(path: Path, tables: bool = True):
    import pymupdf

    from evidence.tables import page_text

    with pymupdf.open(path) as doc:
        cnt = Counter(
            h for p in doc for h in {i["digest"] for i in p.get_image_info(hashes=True)}
        )
        repeated = {h for h, n in cnt.items() if n >= REPEAT}
        for pg in doc:
            raw = pg.get_text()
            # 표가 있는 쪽은 표를 '행 · 열 제목이 붙은 마크다운 표'로 (tables.py). 없으면 raw와 같은 글
            text, n_tables = page_text(pg) if tables else (raw, 0)
            area = pg.rect.width * pg.rect.height or 1
            imgs = [
                pymupdf.Rect(i["bbox"]) & pg.rect
                for i in pg.get_image_info(hashes=True)
                if i["digest"] not in repeated
            ]
            img_area = sum(abs(r) for r in imgs) / area
            biggest = max((abs(r) for r in imgs), default=0) / area
            yield (
                text,
                {
                    **text_stats(
                        raw
                    ),  # OCR 판단은 원래 글자 층 기준 (표 마크다운의 | --- 는 세지 않음)
                    "tables": n_tables,
                    "image_ratio": round(min(img_area, 1.0), 3),
                    "biggest_image": round(biggest, 3),
                    "has_image": bool(imgs),
                },
            )


# ── pypdf (대안) ────────────────────────────────────────────


def _pypdf_has_image(page) -> bool:
    """쪽에 그림(XObject Image)이 있나. 그림을 풀지 않고 자원 목록만 본다."""
    try:
        xobjs = page["/Resources"].get_object().get("/XObject")
        if not xobjs:
            return False
        return any(
            x.get_object().get("/Subtype") == "/Image"
            for x in xobjs.get_object().values()
        )
    except Exception:  # 자원 모양이 이상한 PDF도 글은 읽어야 하니 그림 없음으로
        return False


def _pypdf_pages(path: Path):
    from pypdf import PdfReader

    for pg in PdfReader(path).pages:
        text = pg.extract_text() or ""
        yield (
            text,
            {
                **text_stats(text),
                "image_ratio": None,
                "biggest_image": None,
                "has_image": _pypdf_has_image(pg),
                "tables": None,  # pypdf는 표를 못 찾음
            },
        )


def read_pdf(
    path: str | Path,
    doc_id: str | None = None,
    exclude: set[int] = frozenset(),
    engine: str | None = None,
    tables: bool = True,
    ocr: str | None = None,
    ocr_readers=None,
) -> list[dict]:
    """[{doc_id, source, page, text, scan, engine}] — page는 1부터. exclude 쪽은 뺌.
    engine: pymupdf · pypdf. 없으면 available_engine() (PyMuPDF가 있으면 그것, 없으면 pypdf).
    ocr: both · rapidocr · vlm · off. 없으면 ocr.available_mode() (MARKER_OCR, 없으면 설치 · 키에 따라 both → rapidocr → off).
      scan.needs_ocr · image_rich인 쪽만 엔진마다 다시 읽어 글 뒤에 덧붙이고 그 쪽에 ocr 칸을 남김 (#221, 12/13 하윤 결정).
    ocr_readers: {엔진: PNG → 글} 직접 줄 때 (테스트 · VLM 캐시)."""
    path = Path(path)
    doc_id = doc_id or path.stem
    engine = engine or available_engine()
    pages = _pymupdf_pages(path, tables) if engine == "pymupdf" else _pypdf_pages(path)
    out = []
    for i, (text, st) in enumerate(pages, 1):
        if i in exclude:
            continue
        out.append(
            {
                "doc_id": doc_id,
                "source": path.name,
                "page": i,
                "text": text,
                "scan": decide(st),
                "engine": engine,
            }
        )
    from evidence.ocr import add_page_text, available_mode

    return add_page_text(out, path, ocr or available_mode(), readers=ocr_readers)
