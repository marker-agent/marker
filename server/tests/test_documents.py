"""문서 처리 흐름(server/documents.py)과 엔진 연결. 가짜 저장소 · 가짜 임베딩으로 돈다."""

from types import SimpleNamespace

import pytest

from server import documents, engine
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
    def __init__(self, queued=True, deleted_at=None):
        self.queued, self.deleted_at = queued, deleted_at
        self.status = "queued"
        self.reason = self.saved = None
        self.vectors, self.batches = {}, []

    def start(self, document_id):
        if self.queued:
            self.status = "running"
        return self.queued

    def save_chunks(self, document_id, pages, parse_method, chunks):
        if self.deleted_at == "chunks":
            return False
        self.saved = (pages, parse_method, chunks)
        return True

    def save_vectors(self, document_id, model, vectors):
        if self.deleted_at == "vectors":
            return False
        self.batches.append(len(vectors))
        self.vectors |= {cid: (model, list(v)) for cid, v in vectors}
        return True

    def finish(self, document_id):
        self.status = "done"
        return True

    def fail(self, document_id, reason):
        self.status, self.reason = "failed", reason


class FakeEmbedder:
    model_id = "fake-model"

    def encode(self, texts):
        return [[float(len(t)), 1.0] for t in texts]


def fake_engine(**kw):
    base = {
        "read_pdf": engine.read_pdf,
        "split_text": engine.split_text,
        "load_embedder": FakeEmbedder,
    }
    return SimpleNamespace(**(base | kw))


@pytest.fixture(autouse=True)
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "UPLOAD_DIR", tmp_path)
    return tmp_path


def test_process_reads_splits_embeds():
    documents.file_path(1).write_bytes(
        pdf_bytes("Deposit is 100 won", "Refund in 7 days")
    )
    store = FakeStore()
    assert documents.process(1, store, fake_engine()) == "done"
    pages, method, chunks = store.saved
    assert pages == 2 and method in ("pymupdf", "pypdf")
    assert [c["id"] for c in chunks] == ["doc1-p1-c1", "doc1-p2-c1"]
    assert "100 won" in chunks[0]["text"]
    assert set(store.vectors) == {"doc1-p1-c1", "doc1-p2-c1"}
    assert store.vectors["doc1-p1-c1"][0] == "fake-model"


def test_process_embeds_in_batches():
    documents.file_path(1).write_bytes(b"x")
    pages = [{"page": i, "text": f"글 {i}", "engine": "e"} for i in range(1, 41)]
    store = FakeStore()
    assert documents.process(1, store, fake_engine(read_pdf=lambda p: pages)) == "done"
    assert store.batches == [16, 16, 8]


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


@pytest.mark.parametrize("when", ["chunks", "vectors"])
def test_process_stops_when_document_deleted(when):
    documents.file_path(1).write_bytes(pdf_bytes("hello"))
    store = FakeStore(deleted_at=when)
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

    def broken():
        raise RuntimeError("secret-path C:/hidden")

    store = FakeStore()
    assert documents.process(1, store, fake_engine(load_embedder=broken)) == "failed"
    assert store.reason == "embed_failed: RuntimeError"
    assert "secret-path" not in caplog.text


def test_process_broken_pdf():
    documents.file_path(1).write_bytes(b"%PDF-1.4 broken")
    store = FakeStore()
    assert documents.process(1, store, fake_engine()) == "failed"
    assert store.reason.startswith("read_failed: ")


def test_vector_text():
    assert _vector([0.5, -1]) == "[0.5,-1.0]"
