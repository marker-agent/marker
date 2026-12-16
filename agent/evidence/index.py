"""근거 검색: 문서 쪽들 중에서 검색어의 근거가 있을 쪽을 찾기.

근거 검색 실험(12/13, 하윤 결정)으로 고른 조합
  - 찾는 단위: 쪽 하나 (`chunk_id` = "<문서 id>-p<쪽>")
  - 키워드: 글자 2개씩 쪼개기(char2) + BM25Okapi
    (Kiwi 품사 고르기는 "6월" · "15시간"의 단위를 버려서 날짜 · 숫자 검색에서 짐)
  - 뜻 검색(임베딩): 쪽을 500자 조각(겹침 50)으로 잘라 벡터로 비교, 쪽 점수 = 그 쪽 조각 중 가장 높은 점수
    (로컬 임베딩 모델은 512토큰까지만 읽어서 쪽 전체를 넣으면 뒷부분을 못 봄)
  - 섞기: 두 점수를 각각 0~1로 맞춘 뒤 0.5 : 0.5로 더함
  결과(팀 튜닝 시험지 144문항, 전체/최저 장르): 질문만으로 정답 쪽 5위 안 .924/.833,
  봇이 덧붙인 말의 근거 5위 안 .846/.727 (BM25만 쓰면 .847/.750, .821/.714)

임베딩 모델은 밖에서 넣어요 (`embedder.encode(texts) -> 정규화된 벡터 배열`). 없으면 BM25만 써요.
"""

from __future__ import annotations

import re

import numpy as np
from rank_bm25 import BM25Okapi

from evidence.split import split_text

WEIGHT = 0.5
PIECE_SIZE, PIECE_OVERLAP = 500, 50


def char2(s: str) -> list[str]:
    """띄어쓰기로 나눈 뒤 기호를 빼고, 한 단어를 글자 2개씩 겹쳐 자름. "6월부터" → 6월 · 월부 · 부터"""
    out = []
    for w in s.split():
        w = re.sub(r"[^\w]", "", w)
        if w:
            out += [w[i : i + 2] for i in range(max(len(w) - 1, 1))]
    return out


def chunk_id(page: dict) -> str:
    return f"{page['doc_id']}-p{page['page']}"


def _norm01(s: np.ndarray) -> np.ndarray:
    f = np.isfinite(s)
    out = np.full_like(s, -np.inf)
    if f.any():
        lo, hi = s[f].min(), s[f].max()
        out[f] = (s[f] - lo) / (hi - lo) if hi > lo else 0.0
    return out


class EvidenceIndex:
    """쪽 목록(reader.read_pdf 결과)으로 색인을 만들고 search()로 찾음."""

    def __init__(self, pages: list[dict], embedder=None, weight: float = WEIGHT):
        self.pages = [p for p in pages if p["text"].strip()]
        if not self.pages:
            raise ValueError(
                "글자가 있는 쪽이 하나도 없어요 (스캔 문서면 OCR이 먼저 필요해요)"
            )
        self.weight = weight
        self.bm25 = BM25Okapi([char2(p["text"]) for p in self.pages])
        self.embedder = embedder
        if embedder is not None:
            pieces, owner = [], []
            for i, p in enumerate(self.pages):
                for t in split_text(p["text"], PIECE_SIZE, PIECE_OVERLAP):
                    if t.strip():
                        pieces.append(t)
                        owner.append(i)
            self.piece_owner = np.array(owner)
            self.piece_vecs = np.asarray(embedder.encode(pieces), dtype=np.float32)

    def bm25_scores(self, query: str) -> np.ndarray:
        return np.asarray(self.bm25.get_scores(char2(query)), dtype=np.float64)

    def dense_scores(self, query: str) -> np.ndarray:
        q = np.asarray(self.embedder.encode([query]), dtype=np.float32)[0]
        s = np.full(len(self.pages), -np.inf)
        np.maximum.at(s, self.piece_owner, self.piece_vecs @ q)
        return s

    def scores(self, query: str) -> np.ndarray:
        b = self.bm25_scores(query)
        if self.embedder is None:
            return b
        return self.weight * _norm01(self.dense_scores(query)) + (
            1 - self.weight
        ) * _norm01(b)

    def search(self, query: str, k: int = 5) -> list[dict]:
        """[{chunk_id, doc_id, source, page, text, score}] — 점수가 높은 순, 최대 k개."""
        s = self.scores(query)
        top = [int(i) for i in np.argsort(-s)[:k] if np.isfinite(s[i])]
        return [
            {
                "chunk_id": chunk_id(self.pages[i]),
                **{f: self.pages[i][f] for f in ("doc_id", "source", "page", "text")},
                "score": round(float(s[i]), 4),
            }
            for i in top
        ]
