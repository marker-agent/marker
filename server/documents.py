"""문서 처리 흐름. DB 일(store)과 엔진은 밖에서 넣는다.

- process: PDF 글자 읽기 → 자르기 → 조각 저장 → done. 임베딩 모델 · torch를 쓰지 않는다.
- embed: done인 문서의 조각 중 벡터가 없는 것만 임베딩. 따로 도는 작업이고 기본은 꺼짐
  (config의 DOCUMENT_EMBED). 실패해도 문서와 조각은 done 그대로 남는다.

자르는 크기 · 겹침 · 임베딩 모델은 agent/evidence의 값을 쓴다 (server/engine.py).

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
EMBED_BATCH = 16  # 이만큼씩 임베딩하고 저장 (중간에 멈춰도 저장한 만큼은 남음)


def file_path(document_id: int) -> Path:
    return UPLOAD_DIR / f"{document_id}.pdf"


def chunk_id(document_id: int, page: int, order: int) -> str:
    version = f"-v{CHUNK_VERSION}" if CHUNK_VERSION > 1 else ""
    return f"doc{document_id}{version}-p{page}-c{order}"


def make_chunks(document_id: int, pages: list[dict], split) -> list[dict]:
    """쪽마다 잘라 [{id, page, order, text, version}]. order는 그 쪽 안 순서(1부터)."""
    out = []
    for page in pages:
        # NUL 글자는 PostgreSQL이 받지 않는다. 자른 뒤에 빼야 자르는 자리가 근거 검색과 같다
        pieces = [t.replace("\x00", "") for t in split(page["text"])]
        pieces = [t for t in pieces if t.strip()]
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
    """문서 하나를 읽고 잘라 저장한다. 돌려주는 값: done · failed · skipped(queued가 아님 · 그사이 지워짐)."""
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
        return "done" if store.finish(document_id) else "skipped"
    except Exception as e:
        # 에러 원문에는 경로 · 접속 정보가 섞일 수 있어서 단계와 종류만 남긴다
        return _fail(store, document_id, f"{step}_failed: {type(e).__name__}")


def embed(document_id: int, store, embedder) -> int:
    """done인 문서에서 이 모델의 벡터가 없는 조각만 임베딩한다. 새로 저장한 조각 수.

    다시 돌려도 있는 벡터는 건너뛴다. 채울 것이 없으면 모델을 읽지 않는다 (encode 때 처음 읽음).
    에러는 그대로 올려 RQ 실패 기록에 남긴다. 문서 상태는 바꾸지 않는다.
    """
    todo = store.chunks_without_vector(document_id, embedder.model_id)
    saved = 0
    for i in range(0, len(todo), EMBED_BATCH):
        batch = todo[i : i + EMBED_BATCH]
        vectors = embedder.encode([text for _, text in batch])
        pairs = [(cid, v) for (cid, _), v in zip(batch, vectors, strict=True)]
        if not store.save_vectors(document_id, embedder.model_id, pairs):
            break  # 그사이 문서가 지워짐
        saved += len(pairs)
    return saved


def _fail(store, document_id: int, reason: str) -> str:
    log.warning("문서 %d 처리 실패: %s", document_id, reason)
    store.fail(document_id, reason)
    return "failed"
