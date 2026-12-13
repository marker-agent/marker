"""PDF를 쪽마다 글로 읽기 (PyMuPDF) + 그 쪽을 OCR로 다시 읽어야 하는지 규칙으로 표시.

근거 검색 실험 1단계(12/13, 하윤 결정): PyMuPDF는 pypdf · pdfplumber와 정확도가 같고 가장 빠름 (쪽당 0.018초).
PyMuPDF는 AGPL-3.0이에요. MARKER를 서비스로 내기 전에 팀 확인이 필요해요.

OCR 표시 규칙 v4 (LLM 없음, 기준값은 실험으로 맞춤)
  1. 글자 층이 거의 없음: 글자 수 < MIN_CHARS
  2. 쪽 전체가 그림이고 글자 층이 얇음: 가장 큰 그림 >= FULL_IMAGE 이고 글자 < THIN_CHARS
  3. 글자 층이 깨짐: 한국어 문서에 나올 리 없는 문자(U+0300~U+08FF) + (cid:숫자) 비율 > BROKEN_RATIO
  4. 그림이 많은 쪽(image_rich): 반복 그림을 뺀 그림 면적 > IMAGE_RICH (차트 속 숫자가 그림인 쪽)
     한 문서에서 REPEAT쪽 이상 똑같이 나오는 그림(로고 · 머리 장식)은 뺌
걸린 쪽은 OCR 글을 원래 글 뒤에 '덧붙일' 예정이에요 (바꿔치기 아님). OCR 붙이기는 다음 작업.
"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pymupdf

MIN_CHARS = 50
FULL_IMAGE = 0.9
THIN_CHARS = 300
BROKEN_RATIO = 0.1
IMAGE_RICH = 0.10
REPEAT = 3

_BAD = re.compile("[" + chr(0x0300) + "-" + chr(0x08FF) + "]")
_CID = re.compile(r"\(cid:\d+\)")


def page_stats(text: str, page, repeated: frozenset = frozenset()) -> dict:
    s = re.sub(r"\s", "", text)
    area = page.rect.width * page.rect.height or 1
    imgs = [pymupdf.Rect(i["bbox"]) & page.rect for i in page.get_image_info(hashes=True) if i["digest"] not in repeated]
    img_area = sum(abs(r) for r in imgs) / area
    biggest = max((abs(r) for r in imgs), default=0) / area
    cid = len(_CID.findall(text))
    broken = (len(_BAD.findall(text)) + cid) / max(len(s), 1)
    return {"chars": len(s), "image_ratio": round(min(img_area, 1.0), 3), "biggest_image": round(biggest, 3),
            "broken_ratio": round(broken, 3)}


def decide(st: dict) -> dict:
    """수치 → {needs_ocr, image_rich, reason}. 둘 중 하나라도 참이면 OCR 글을 덧붙일 쪽."""
    reason = []
    if st["chars"] < MIN_CHARS:
        reason.append("글자 층 없음")
    if st["biggest_image"] >= FULL_IMAGE and st["chars"] < THIN_CHARS:
        reason.append("쪽 전체 그림")
    if st["chars"] >= MIN_CHARS and st["broken_ratio"] > BROKEN_RATIO:
        reason.append("글자 층 깨짐")
    return {"needs_ocr": bool(reason), "image_rich": st["image_ratio"] > IMAGE_RICH, "reason": reason, **st}


def _repeated_images(doc) -> frozenset:
    cnt = Counter(h for p in doc for h in {i["digest"] for i in p.get_image_info(hashes=True)})
    return frozenset(h for h, n in cnt.items() if n >= REPEAT)


def parse_pages(spec: str | None) -> set[int]:
    """"49-57,60" → {49, ..., 57, 60}. 문서 목록의 rag_exclude_pages 칸 모양."""
    out = set()
    for part in filter(None, (spec or "").split(",")):
        a, _, b = part.strip().partition("-")
        out |= set(range(int(a), int(b or a) + 1))
    return out


def read_pdf(path: str | Path, doc_id: str | None = None, exclude: set[int] = frozenset()) -> list[dict]:
    """[{doc_id, source, page, text, scan}] — page는 1부터. exclude 쪽은 뺌."""
    path = Path(path)
    doc_id = doc_id or path.stem
    out = []
    with pymupdf.open(path) as doc:
        rep = _repeated_images(doc)
        for i, pg in enumerate(doc, 1):
            if i in exclude:
                continue
            text = pg.get_text()
            out.append({"doc_id": doc_id, "source": path.name, "page": i, "text": text,
                        "scan": decide(page_stats(text, pg, rep))})
    return out
