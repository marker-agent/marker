"""문서 처리 흐름: PDF 글자 읽기 → 자르기 → 임베딩 → 저장. DB 일(store)과 엔진은 밖에서 넣는다.

올린 원본은 UPLOAD_DIR에 `{documentId}.pdf`로 둔다 (올린 파일 이름은 경로에 쓰지 않음).
API 서버와 작업자가 같은 폴더를 봐야 한다 (docker-compose.yml document-worker).
"""

from __future__ import annotations

import logging
from pathlib import Path

from server.config import ROOT

log = logging.getLogger(__name__)

UPLOAD_DIR = ROOT / "data" / "uploads"  # data/는 .gitignore · .dockerignore에 있음
# 자르는 방법을 바꾸면 올린다. 1은 id에 안 적고(doc1-p9-c3) 2부터 적는다(doc1-v2-p9-c3)
CHUNK_VERSION = 1
EMBED_BATCH = 16  # 이만큼씩 임베딩하고 저장 (chunksDone이 이 단위로 늘어남)


def file_path(document_id: int) -> Path:
    return UPLOAD_DIR / f"{document_id}.pdf"


def chunk_id(document_id: int, page: int, order: int) -> str:
    version = f"-v{CHUNK_VERSION}" if CHUNK_VERSION > 1 else ""
    return f"doc{document_id}{version}-p{page}-c{order}"


def make_chunks(document_id: int, pages: list[dict], split) -> list[dict]:
    """쪽마다 잘라 [{id, page, order, text, version}]. order는 그 쪽 안 순서(1부터)."""
    out = []
    for page in pages:
        # NUL 글자는 PostgreSQL이 받지 않는다
        pieces = [t for t in split(page["text"].replace("\x00", "")) if t.strip()]
        for order, text in enumerate(pieces, 1):
            out.append(
                {
                    "id": chunk_id(document_id, page["page"], order),
                    "page": page["page"],
                    "order": order,
                    "text": text,
                    "version": CHUNK_VERSION,
                }
            )
    return out


def process(document_id: int, store, engine) -> str:
    """문서 하나를 끝까지. 돌려주는 값: done · failed · skipped(queued가 아님 · 그사이 지워짐)."""
    if not store.start(document_id):
        return "skipped"
    step = "read"
    try:
        path = file_path(document_id)
        if not path.is_file():
            return _fail(store, document_id, "file_missing")
        pages = engine.read_pdf(path)
        step = "split"
        chunks = make_chunks(document_id, pages, engine.split_text)
        if not chunks:  # 스캔한 PDF 등 글자가 없는 문서
            return _fail(store, document_id, "no_text")
        step = "save"
        if not store.save_chunks(document_id, len(pages), pages[0]["engine"], chunks):
            return "skipped"
        step = "embed"
        embedder = engine.load_embedder()
        for i in range(0, len(chunks), EMBED_BATCH):
            batch = chunks[i : i + EMBED_BATCH]
            vectors = embedder.encode([c["text"] for c in batch])
            pairs = [(c["id"], v) for c, v in zip(batch, vectors, strict=True)]
            if not store.save_vectors(document_id, embedder.model_id, pairs):
                return "skipped"
        return "done" if store.finish(document_id) else "skipped"
    except Exception as e:
        # 에러 원문에는 경로 · 접속 정보가 섞일 수 있어서 단계와 종류만 남긴다
        return _fail(store, document_id, f"{step}_failed: {type(e).__name__}")


def _fail(store, document_id: int, reason: str) -> str:
    log.warning("문서 %d 처리 실패: %s", document_id, reason)
    store.fail(document_id, reason)
    return "failed"
