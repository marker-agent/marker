"""문서 처리 흐름(server/documents.py)과 엔진 연결. 가짜 저장소 · 가짜 임베딩으로 돈다 (모델을 받지 않음)."""

import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from server import documents, engine
from server.config import ROOT
from server.documents_db import _vector


def pdf_bytes(*pages: str) -> bytes:
    """글자가 있는 작은 PDF를 손으로 만든다 (쪽마다 영어 한 줄)."""
    n = len(pages)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(n))
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {n} >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, text in enumerate(pages):
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET"
        objs.append(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>"
        )
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    out, offsets = b"%PDF-1.4\n", []
    for i, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{obj}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += (
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    ).encode()
    return out


class FakeStore:
    """조각 · 벡터를 메모리에 들고 PgDocumentStore처럼 군다."""

    def __init__(self, queued=True, deleted=False):
        self.queued, self.deleted = queued, deleted
        self.status = "queued"
        self.reason = self.saved = None
        self.vectors, self.batches = {}, []

    def start(self, document_id):
        if self.queued:
            self.status = "running"
        return self.queued

    def save_chunks(self, document_id, pages, parse_method, chunks):
        if self.deleted:
            return False
        self.saved = (pages, parse_method, chunks)
        return True

    def finish(self, document_id):
        self.status = "done"
        return True

    def fail(self, document_id, reason):
        self.status, self.reason = "failed", reason

    def chunks_without_vector(self, document_id, model):
        return [
            (c["id"], c["text"])
            for c in self.saved[2]
            if (c["id"], model) not in self.vectors
        ]

    def save_vectors(self, document_id, model, vectors):
        if self.deleted:
            return False
        self.batches.append(len(vectors))
        self.vectors |= {(cid, model): list(v) for cid, v in vectors}
        return True


class FakeEmbedder:
    model_id = "fake-model"

    def __init__(self, fail_at=None):
        self.calls, self.fail_at = [], fail_at

    def encode(self, texts):
        if len(self.calls) == self.fail_at:
            raise MemoryError
        self.calls.append(texts)
        return np.array([[float(len(t)), 1.0] for t in texts], dtype=np.float32)


def fake_engine(**kw):
    # load_embedder가 없다: 문서 처리가 임베딩을 부르면 바로 에러
    base = {"read_pdf": engine.read_pdf, "split_text": engine.split_text}
    return SimpleNamespace(**(base | kw))


@pytest.fixture(autouse=True)
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "UPLOAD_DIR", tmp_path)
    return tmp_path


def test_process_reads_splits_saves():
    documents.file_path(1).write_bytes(
        pdf_bytes("Deposit is 100 won", "Refund in 7 days")
    )
    store = FakeStore()
    assert documents.process(1, store, fake_engine()) == "done"
    assert store.status == "done" and store.vectors == {}
    pages, method, chunks = store.saved
    assert pages == 2 and method in ("pymupdf", "pypdf")
    assert [c["id"] for c in chunks] == ["doc1-p1-c1", "doc1-p2-c1"]
    assert "100 won" in chunks[0]["text"]


def test_process_never_imports_embedding_packages(tmp_path):
    """임베딩 패키지가 없는 환경에서도 done이 된다 (새 파이썬에서 import를 막고 돌림)."""
    documents.file_path(1).write_bytes(pdf_bytes("hello"))
    code = """
import sys
for name in ("torch", "sentence_transformers", "transformers"):
    sys.modules[name] = None  # import하면 ImportError
from pathlib import Path
from server import documents, engine
from server.config import ROOT
from server.tests.test_documents import FakeStore
documents.UPLOAD_DIR = Path(sys.argv[1])
print(documents.process(1, FakeStore(), engine))
"""
    out = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert out.stdout.strip() == "done", out.stderr


def test_chunks_match_evidence_index():
    """저장하는 조각이 근거 검색(agent/evidence/index.py)이 임베딩하는 조각과 같다."""
    words = "보증금은 100원이고 이자는 연 2.5%예요. 해지하면 7일 안에 돌려받아요."
    pages = [
        {"doc_id": "d", "source": "a.pdf", "page": 1, "text": words * 40},
        {"doc_id": "d", "source": "a.pdf", "page": 2, "text": "  \n "},
        {
            "doc_id": "d",
            "source": "a.pdf",
            "page": 3,
            "text": "\n\n".join(f"{i}조\n{words}" * (i % 4 + 1) for i in range(30)),
        },
        {"doc_id": "d", "source": "a.pdf", "page": 4, "text": "가" * 1300},
        {
            "doc_id": "d",
            "source": "a.pdf",
            "page": 5,
            "text": "[표] 금리\n" + "| 1년 | 연 2% |\n" * 80,
        },
    ]
    chunks = documents.make_chunks(1, pages, engine.split_text)
    from evidence.index import EvidenceIndex  # split_text가 agent/를 경로에 넣은 뒤

    embedder = FakeEmbedder()
    EvidenceIndex(pages, embedder)
    assert [c["text"] for c in chunks] == embedder.calls[0]
    assert len(chunks) > 10


def test_embedder_uses_evidence_default_model():
    embedder = engine.load_embedder()  # 만드는 것만으로는 torch가 필요 없다
    from evidence.embed import DEFAULT_MODEL

    assert embedder.model_id == DEFAULT_MODEL


def done_store(n=40):
    store = FakeStore()
    pages = [{"page": i, "text": f"글 {i}", "engine": "e"} for i in range(1, n + 1)]
    documents.file_path(1).write_bytes(b"x")
    assert documents.process(1, store, fake_engine(read_pdf=lambda p: pages)) == "done"
    return store


def test_embed_in_batches_and_again_does_nothing():
    store, embedder = done_store(), FakeEmbedder()
    assert documents.embed(1, store, embedder) == 40
    assert store.batches == [16, 16, 8]
    assert documents.embed(1, store, embedder) == 0
    assert len(embedder.calls) == 3  # 채울 것이 없으면 모델을 부르지 않는다


def test_embed_failure_keeps_document_and_resumes():
    store = done_store()
    with pytest.raises(MemoryError):
        documents.embed(1, store, FakeEmbedder(fail_at=1))
    assert store.status == "done" and len(store.saved[2]) == 40
    assert len(store.vectors) == 16
    assert documents.embed(1, store, FakeEmbedder()) == 24


def test_embed_stops_when_document_deleted():
    store = done_store()
    store.deleted = True
    embedder = FakeEmbedder()
    assert documents.embed(1, store, embedder) == 0
    assert len(embedder.calls) == 1


def test_make_chunks_ids_and_text(monkeypatch):
    pages = [{"page": 9, "text": "가" * 900 + "\x00"}, {"page": 10, "text": " \n "}]
    chunks = documents.make_chunks(3, pages, engine.split_text)
    assert [c["id"] for c in chunks] == ["doc3-p9-c1", "doc3-p9-c2"]  # 빈 쪽은 없음
    assert all("\x00" not in c["text"] and len(c["text"]) <= 500 for c in chunks)
    monkeypatch.setattr(documents, "CHUNK_VERSION", 2)
    assert documents.chunk_id(1, 9, 3) == "doc1-v2-p9-c3"


def test_process_not_queued_is_skipped():
    store = FakeStore(queued=False)
    assert documents.process(1, store, fake_engine()) == "skipped"
    assert store.reason is None


def test_process_stops_when_document_deleted():
    documents.file_path(1).write_bytes(pdf_bytes("hello"))
    store = FakeStore(deleted=True)
    assert documents.process(1, store, fake_engine()) == "skipped"
    assert store.status == "running" and store.reason is None


def test_process_file_missing():
    store = FakeStore()
    assert documents.process(1, store, fake_engine()) == "failed"
    assert store.reason == "file_missing"


def test_process_scanned_pdf_has_no_text():
    documents.file_path(1).write_bytes(pdf_bytes("", ""))
    store = FakeStore()
    assert documents.process(1, store, fake_engine()) == "failed"
    assert store.reason == "no_text"


def test_process_error_keeps_only_kind(caplog):
    documents.file_path(1).write_bytes(pdf_bytes("hello"))

    def broken(path):
        raise RuntimeError("secret-path C:/hidden")

    store = FakeStore()
    assert documents.process(1, store, fake_engine(read_pdf=broken)) == "failed"
    assert store.reason == "read_failed: RuntimeError"
    assert "secret-path" not in caplog.text


def test_process_broken_pdf():
    documents.file_path(1).write_bytes(b"%PDF-1.4 broken")
    store = FakeStore()
    assert documents.process(1, store, fake_engine()) == "failed"
    assert store.reason.startswith("read_failed: ")


def test_vector_text():
    assert _vector([0.5, -1]) == "[0.5,-1.0]"
