"""그림 · 스캔 쪽 OCR · VLM 덧붙이기 (#221). 진짜 OCR 모델 · LLM은 부르지 않아요 (가짜 읽기 · 가짜 채팅).
진짜 RapidOCR 한 번은 선택 설치(--extra ocr)가 있을 때만."""

import importlib.util
import json
from pathlib import Path

import pytest
from evidence.ocr import HEADER, add_page_text, available_mode, vlm_reader
from evidence.reader import read_pdf
from judge.llm import Reply

SAMPLE = Path(__file__).parent / "fixtures" / "scan-sample.pdf"
HAS_OCR = all(
    importlib.util.find_spec(m) for m in ("rapidocr", "pypdfium2", "onnxruntime")
)


def pg(n, text, needs_ocr=False, image_rich=False):
    return {
        "doc_id": "d",
        "source": "d.pdf",
        "page": n,
        "text": text,
        "scan": {"needs_ocr": needs_ocr, "image_rich": image_rich},
    }


def fake_render(path, page):
    return f"png-{page}".encode()


def test_only_flagged_pages_are_read_and_text_is_appended():
    pages = [
        pg(1, "글자 쪽"),
        pg(2, "", needs_ocr=True),
        pg(3, "그래프 제목", image_rich=True),
    ]
    seen = []

    def read(png):
        seen.append(png)
        return f"읽은 글 {png.decode()}"

    out = add_page_text(pages, "d.pdf", "rapidocr", read=read, render=fake_render)
    assert seen == [b"png-2", b"png-3"]  # 표시된 쪽만
    assert out[0] == pages[0] and "ocr" not in out[0]  # 그 밖의 쪽은 그대로
    assert out[1]["text"] == HEADER.format(mode="rapidocr") + "\n읽은 글 png-2"
    assert out[2]["text"].startswith("그래프 제목\n\n")  # 원래 글은 남기고 뒤에 덧붙임
    assert out[2]["ocr"] == {"mode": "rapidocr", "chars": len("읽은 글 png-3")}
    assert pages[1]["text"] == ""  # 받은 목록은 바꾸지 않음


def test_one_failed_page_does_not_stop_the_document():
    pages = [pg(1, "", needs_ocr=True), pg(2, "", needs_ocr=True)]

    def read(png):
        if png == b"png-1":
            raise RuntimeError("모델 오류")
        return "둘째 쪽 글"

    out = add_page_text(pages, "d.pdf", "rapidocr", read=read, render=fake_render)
    assert "error" in out[0]["ocr"] and out[0]["text"] == ""
    assert out[1]["ocr"]["chars"] == len("둘째 쪽 글")


def test_off_and_empty_result_change_nothing():
    pages = [pg(1, "x", needs_ocr=True)]
    assert add_page_text(pages, "d.pdf", "off") is pages
    out = add_page_text(
        pages, "d.pdf", "rapidocr", read=lambda png: "", render=fake_render
    )
    assert out[0]["text"] == "x" and out[0]["ocr"] == {"mode": "rapidocr", "chars": 0}


def test_mode_from_env(monkeypatch):
    monkeypatch.setenv("MARKER_OCR", "vlm")
    assert available_mode() == "vlm"
    monkeypatch.setenv("MARKER_OCR", "tesseract")
    with pytest.raises(ValueError):
        available_mode()
    monkeypatch.delenv("MARKER_OCR")
    assert available_mode() == (
        "rapidocr" if HAS_OCR else "off"
    )  # vlm은 기본으로 안 고름 (돈이 듦)
    with pytest.raises(ValueError):
        add_page_text(
            [pg(1, "", needs_ocr=True)],
            "d.pdf",
            "gemini",
            read=lambda p: "",
            render=fake_render,
        )


def test_vlm_sends_page_image_and_reads_json():
    sent = []

    def chat(messages, fmt):
        sent.append((messages, fmt))
        return Reply(json.dumps({"text": " | 구분 | 2024 |\n| 금리 | 3.5% | "}), 10, 5)

    got = vlm_reader(chat)(b"\x89PNG")
    msgs, fmt = sent[0]
    part = msgs[1]["content"][0]
    assert part["type"] == "image_url" and part["image_url"]["url"].startswith(
        "data:image/png;base64,"
    )
    assert fmt["json_schema"]["schema"]["required"] == ["text"]
    assert got == "| 구분 | 2024 |\n| 금리 | 3.5% |"


def test_read_pdf_default_is_unchanged_when_ocr_off():
    pages = read_pdf(SAMPLE, engine="pypdf")
    assert all("ocr" not in p for p in pages)


@pytest.mark.skipif(
    not HAS_OCR, reason="OCR 선택 설치(--extra ocr)가 없음. CI는 기본 설치라 건너뜀"
)
def test_read_pdf_with_fake_reader_reads_only_flagged_pages():
    pages = read_pdf(
        SAMPLE, engine="pypdf", ocr="rapidocr", ocr_read=lambda png: "가짜 OCR"
    )
    flagged = [
        p["page"] for p in pages if p["scan"]["needs_ocr"] or p["scan"]["image_rich"]
    ]
    assert flagged and [p["page"] for p in pages if "ocr" in p] == flagged
    assert all(p["text"].endswith("가짜 OCR") for p in pages if "ocr" in p)
