"""시험 대상 문서(PDF)를 팀 Hugging Face에서 받아 data/ 아래에 둔다. 원본은 레포에 넣지 않는다.

받는 곳: 비공개 HF 데이터셋 marker-agent/marker-rag-dec2026-<장르> (팀원만 받을 수 있음)
놓는 곳: data/rag/<장르>/documents.csv, data/rag/<장르>/<파일명>.pdf (data/는 git 제외)
확인: documents.csv의 sha256과 받은 PDF가 같은지 하나씩 비교한다.

출처 · 라이선스 · 공개 가능 여부는 docs/data-sources.md에 있다.
파이썬 기본 기능만 쓴다 (새 의존성 없음). 토큰은 HF_TOKEN 환경 변수, 없으면 `hf auth login`이 저장한 파일.

실행 (레포 맨 위에서):
    uv run python scripts/download_data.py                 # 장르 5개 전부
    uv run python scripts/download_data.py finance public  # 고른 장르만
    uv run python scripts/download_data.py --check         # 받지 않고 이미 받은 파일의 sha256만 확인
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "rag"
GENRES = ("finance", "public", "commerce", "education", "law")
HF = "https://huggingface.co"


def repo_id(genre: str) -> str:
    return f"marker-agent/marker-rag-dec2026-{genre}"


def token() -> str | None:
    if os.getenv("HF_TOKEN"):
        return os.environ["HF_TOKEN"]
    home = Path(os.getenv("HF_HOME", Path.home() / ".cache" / "huggingface"))
    path = home / "token"
    return path.read_text(encoding="utf-8").strip() if path.exists() else None


def get(url: str, tok: str | None) -> bytes:
    req = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {tok}"} if tok else {}
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            raise SystemExit(
                f"받을 수 없어요 ({e.code}): {url}\n"
                "팀 HF 조직에 들어가 있는지, HF_TOKEN 또는 `hf auth login`을 했는지 확인하세요."
            ) from e
        raise


def list_pdfs(genre: str, tok: str | None) -> list[str]:
    """저장소 안의 PDF 경로 목록 (pdfs/ 폴더든 맨 위든)."""
    tree = json.loads(
        get(f"{HF}/api/datasets/{repo_id(genre)}/tree/main?recursive=true", tok)
    )
    return sorted(
        f["path"]
        for f in tree
        if f.get("type") == "file" and f["path"].lower().endswith(".pdf")
    )


def file_url(genre: str, path: str) -> str:
    return f"{HF}/datasets/{repo_id(genre)}/resolve/main/{urllib.parse.quote(path)}"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_documents(csv_path: Path) -> list[dict]:
    with csv_path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def check(genre: str) -> list[str]:
    """documents.csv의 문서마다 PDF가 있고 sha256이 같은지. 문제 목록을 돌려준다 (없으면 빈 목록)."""
    folder = OUT / genre
    csv_path = folder / "documents.csv"
    if not csv_path.exists():
        return [f"{genre}: documents.csv가 없어요 (먼저 받기)"]
    problems = []
    for row in read_documents(csv_path):
        pdf = folder / row["file_name"]
        if not pdf.exists():
            problems.append(f"{row['doc_id']}: 파일 없음 ({row['file_name']})")
        elif row.get("sha256") and sha256(pdf) != row["sha256"]:
            problems.append(f"{row['doc_id']}: sha256이 달라요 ({row['file_name']})")
    return problems


def download(genre: str, tok: str | None) -> None:
    folder = OUT / genre
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "documents.csv").write_bytes(get(file_url(genre, "documents.csv"), tok))
    want = {
        r["file_name"]: r.get("sha256", "")
        for r in read_documents(folder / "documents.csv")
    }
    for path in list_pdfs(genre, tok):
        name = path.rsplit("/", 1)[-1]
        dest = folder / name
        if dest.exists() and want.get(name) and sha256(dest) == want[name]:
            continue  # 이미 받았고 내용도 같음
        dest.write_bytes(get(file_url(genre, path), tok))
        print(f"  {genre}: {name}", flush=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="시험 대상 문서를 팀 HF에서 받아 data/rag/에 둔다"
    )
    ap.add_argument(
        "genres", nargs="*", help=f"받을 장르 {' · '.join(GENRES)} (빼면 전부)"
    )
    ap.add_argument("--check", action="store_true", help="받지 않고 sha256만 확인")
    a = ap.parse_args(argv)
    if unknown := [g for g in a.genres if g not in GENRES]:
        ap.error(f"모르는 장르: {', '.join(unknown)} (가능: {', '.join(GENRES)})")
    genres = a.genres or list(GENRES)

    if not a.check:
        tok = token()
        for g in genres:
            print(f"{g}: {repo_id(g)} 받는 중", flush=True)
            download(g, tok)

    bad = 0
    for g in genres:
        problems = check(g)
        n = (
            len(read_documents(OUT / g / "documents.csv"))
            if (OUT / g / "documents.csv").exists()
            else 0
        )
        print(
            f"{g}: 문서 {n}개, "
            + ("sha256 모두 같음" if not problems else f"문제 {len(problems)}개")
        )
        for p in problems:
            print(f"   - {p}")
        bad += len(problems)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
