"""문서 폴더에서 근거 찾기를 명령 하나로 해 보기.

    uv run python -m evidence.search --pdf <PDF 또는 폴더> "질문" ["질문" ...]
    uv run python -m evidence.search --pdf ../data/docs --no-embed "질문"   # 임베딩 없이 BM25만

임베딩(기본 BGE-m3-ko)은 `uv sync --extra embed` 뒤에 써요. 조각 벡터는 --cache 폴더에 저장돼 두 번째부터 빨라요.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from evidence.index import EvidenceIndex
from evidence.reader import read_pdf


def load_pages(paths: list[str]) -> list[dict]:
    files = []
    for p in map(Path, paths):
        files += sorted(p.glob("*.pdf")) if p.is_dir() else [p]
    if not files:
        sys.exit("PDF를 찾지 못했어요")
    return [pg for f in files for pg in read_pdf(f)]


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("queries", nargs="+")
    ap.add_argument(
        "--pdf", nargs="+", required=True, help="PDF 파일이나 PDF가 든 폴더"
    )
    ap.add_argument("-k", type=int, default=5)
    ap.add_argument("--no-embed", action="store_true", help="임베딩 없이 BM25만")
    ap.add_argument(
        "--model", default=None, help="임베딩 모델 (기본 dragonkue/BGE-m3-ko)"
    )
    ap.add_argument("--device", default=None, help="cpu / cuda (기본: 알아서)")
    ap.add_argument(
        "--cache", default="../data/evidence/cache", help="조각 벡터 저장 폴더"
    )
    ap.add_argument("--json", action="store_true", help="결과를 JSON 줄로")
    a = ap.parse_args(argv)

    t0 = time.perf_counter()
    pages = load_pages(a.pdf)
    embedder = None
    if not a.no_embed:
        from evidence.embed import DEFAULT_MODEL, SentenceEmbedder

        embedder = SentenceEmbedder(
            a.model or DEFAULT_MODEL, device=a.device, cache_dir=a.cache
        )
    idx = EvidenceIndex(pages, embedder)
    ocr = sum(p["scan"]["needs_ocr"] or p["scan"]["image_rich"] for p in pages)
    print(
        f"쪽 {len(pages)} (OCR이 필요해 보이는 쪽 {ocr}) · 색인 {time.perf_counter() - t0:.1f}초"
        f" · {'BM25 + ' + embedder.model_id if embedder else 'BM25만'}",
        file=sys.stderr,
    )

    for q in a.queries:
        hits = idx.search(q, a.k)
        if a.json:
            print(
                json.dumps(
                    {
                        "query": q,
                        "hits": [
                            {k: v for k, v in h.items() if k != "text"} for h in hits
                        ],
                    },
                    ensure_ascii=False,
                )
            )
            continue
        print(f"\n■ {q}")
        for r, h in enumerate(hits, 1):
            snippet = " ".join(h["text"].split())[:80]
            print(f"  {r}. {h['chunk_id']}  ({h['score']:.3f})  {snippet}")


if __name__ == "__main__":
    main()
