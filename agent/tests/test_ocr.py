"""그림 · 스캔 쪽 OCR · VLM 덧붙이기 (#221, 12/13 하윤 결정: 코드로 고른 쪽만 · 두 엔진 덧붙이기).
진짜 OCR 모델 · LLM은 부르지 않아요 (가짜 읽기 · 가짜 채팅). read_pdf로 진짜 PDF를 쓰는 건 선택 설치(--extra ocr)가 있을 때만."""

import importlib.util
from pathlib import Path

import pytest
from evidence.ocr import (
    HEADER,
    VLM_PROMPT,
    add_page_text,
    available_mode,
    engines_for,
    vlm_reader,
)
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


def readers(seen=None, fail=()):
    def make(eng):
        def read(png):
            if seen is not None:
                seen.append((eng, png))
            if (eng, png) in fail:
                raise RuntimeError("모델 오류")
            return f"{eng} 글 {png.decode()}"

        return read

    return {"rapidocr": make("rapidocr"), "vlm": make("vlm")}


def test_only_flagged_pages_are_read_by_both_engines_and_appended():
    pages = [
        pg(1, "글자 쪽"),
        pg(2, "", needs_ocr=True),
        pg(3, "그래프 제목", image_rich=True),
    ]
    seen = []
    out = add_page_text(
        pages, "d.pdf", "both", readers=readers(seen), render=fake_render
    )
    assert [p for _, p in seen] == [
        b"png-2",
        b"png-2",
        b"png-3",
        b"png-3",
    ]  # 표시된 쪽만, 두 엔진
    assert out[0] == pages[0] and "ocr" not in out[0]  # 그 밖의 쪽은 그대로
    assert out[1]["text"] == (
        HEADER.format(engine="rapidocr")
        + "\nrapidocr 글 png-2\n\n"
        + HEADER.format(engine="vlm")
        + "\nvlm 글 png-2"
    )
    assert out[2]["text"].startswith(
        "그래프 제목\n\n"
    )  # 원래 글은 남기고 뒤에 덧붙임 (바꿔치기 아님)
    assert out[2]["ocr"] == {
        "mode": "both",
        "engines": {
            "rapidocr": {"chars": len("rapidocr 글 png-3")},
            "vlm": {"chars": len("vlm 글 png-3")},
        },
    }
    assert pages[1]["text"] == ""  # 받은 목록은 바꾸지 않음


def test_one_engine_failing_keeps_the_other_and_the_document():
    pages = [pg(1, "", needs_ocr=True), pg(2, "", needs_ocr=True)]
    out = add_page_text(
        pages,
        "d.pdf",
        "both",
        readers=readers(fail={("vlm", b"png-1")}),
        render=fake_render,
    )
    assert "error" in out[0]["ocr"]["engines"]["vlm"] and out[0]["text"].endswith(
        "rapidocr 글 png-1"
    )
    assert "vlm 글 png-2" in out[1]["text"]


def test_single_engine_modes_and_off():
    pages = [pg(1, "x", needs_ocr=True)]
    assert add_page_text(pages, "d.pdf", "off") is pages
    out = add_page_text(
        pages, "d.pdf", "rapidocr", readers=readers(), render=fake_render
    )
    assert (
        list(out[0]["ocr"]["engines"]) == ["rapidocr"]
        and "vlm 글" not in out[0]["text"]
    )
    empty = add_page_text(
        pages, "d.pdf", "vlm", readers={"vlm": lambda png: ""}, render=fake_render
    )
    assert empty[0]["text"] == "x" and empty[0]["ocr"]["engines"] == {
        "vlm": {"chars": 0}
    }


def test_mode_names_and_default(monkeypatch):
    assert engines_for("both") == ("rapidocr", "vlm") and engines_for("off") == ()
    with pytest.raises(ValueError):
        engines_for("gemini")
    monkeypatch.setenv("MARKER_OCR", "tesseract")
    with pytest.raises(ValueError):
        available_mode()
    monkeypatch.delenv("MARKER_OCR")
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    assert available_mode() == ("both" if HAS_OCR else "off")
    monkeypatch.delenv("OPENAI_API_KEY")
    assert available_mode() == (
        "rapidocr" if HAS_OCR else "off"
    )  # 키가 없으면 VLM은 안 부름


def test_vlm_sends_tested_prompt_and_page_image_as_plain_text_request():
    sent = []

    def chat(messages, fmt):
        sent.append((messages, fmt))
        return Reply("  | 구분 | 2024 |\n| 금리 | 3.5% |  ", 10, 5)

    got = vlm_reader(chat)(b"\x89PNG")
    msgs, fmt = sent[0]
    text, image = msgs[0]["content"]
    assert text == {"type": "text", "text": VLM_PROMPT}  # 12/13 실험과 같은 지시
    assert image["image_url"]["url"].startswith("data:image/png;base64,")
    assert fmt == {"type": "text"} and got == "| 구분 | 2024 |\n| 금리 | 3.5% |"


def test_read_pdf_default_is_unchanged_when_ocr_off():
    assert all("ocr" not in p for p in read_pdf(SAMPLE, engine="pypdf"))


@pytest.mark.skipif(
    not HAS_OCR, reason="OCR 선택 설치(--extra ocr)가 없음. CI는 기본 설치라 건너뜀"
)
def test_read_pdf_reads_only_flagged_pages_of_a_real_pdf():
    pages = read_pdf(
        SAMPLE,
        engine="pypdf",
        ocr="both",
        ocr_readers={"rapidocr": lambda png: "가짜 OCR", "vlm": lambda png: "가짜 VLM"},
    )
    flagged = [
        p["page"] for p in pages if p["scan"]["needs_ocr"] or p["scan"]["image_rich"]
    ]
    assert flagged and [p["page"] for p in pages if "ocr" in p] == flagged
    # 2쪽은 글자도 그림도 없는 빈 쪽이라 표시만 되고 엔진에는 안 보냄
    blank = [p["page"] for p in pages if (p.get("ocr") or {}).get("blank")]
    assert blank == [2] and flagged != blank
    assert all(
        p["text"].endswith("가짜 VLM") == (p["page"] not in blank)
        for p in pages
        if "ocr" in p
    )


@pytest.mark.skipif(not HAS_OCR, reason="OCR 선택 설치(--extra ocr)가 없음")
def test_blank_page_is_not_sent_to_any_engine(tmp_path):
    """빈 쪽을 VLM에 보내면 "글자가 보이지 않습니다…"라는 말이 원문이 됨 (12/31 서버 테스트에서 발견)."""
    from pypdf import PdfWriter

    w = PdfWriter()
    w.add_blank_page(200, 200)
    w.write(tmp_path / "blank.pdf")
    asked = []
    pages = read_pdf(
        tmp_path / "blank.pdf",
        engine="pypdf",
        ocr="vlm",
        ocr_readers={"vlm": lambda png: asked.append(png) or "글자가 안 보입니다"},
    )
    assert asked == [] and pages[0]["text"].strip() == "" and pages[0]["ocr"]["blank"]
