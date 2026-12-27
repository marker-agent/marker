"""리랭커: 혼합 검색(BM25 + BGE-m3-ko) 후보를 CrossEncoder로 다시 정렬.

12/21 실험 (data/m3/rerank/RESULT.md): 혼합 top-20 → 리랭크로 정답 쪽 1위가 144개 중 75 → 97.
BAAI/bge-reranker-v2-m3 와 Dongjin-kr/ko-reranker 는 비김. 쪽을 500자 조각으로 나눠
쪽 점수 = 조각 점수 중 최대. GPU가 있어야 빠름 (CPU는 한 쌍에 약 4초).

    lib = Library(pages, embedder, reranker=CrossReranker())
"""

from __future__ import annotations

DEFAULT_MODEL = "BAAI/bge-reranker-v2-m3"
PIECE = 500


def pieces(text: str, size: int = PIECE) -> list[str]:
    """쪽 글을 size자 조각으로. 빈 쪽은 빈 목록."""
    t = (text or "").strip()
    return [t[i : i + size] for i in range(0, len(t), size)] if t else []


class CrossReranker:
    """score_pairs만 바꿔 끼우면 테스트에서 모델 없이 돌 수 있음."""

    def __init__(
        self, model: str = DEFAULT_MODEL, device: str | None = None, score_pairs=None
    ):
        self.model_name, self.device = model, device
        self._score = score_pairs
        self.calls = 0

    def _load(self):
        import torch
        from sentence_transformers import CrossEncoder

        dev = self.device or ("cuda" if torch.cuda.is_available() else "cpu")
        kw = {"torch_dtype": torch.float16} if dev == "cuda" else {}
        ce = CrossEncoder(self.model_name, device=dev, max_length=512, model_kwargs=kw)
        self.device = dev
        return lambda pairs: [
            float(s) for s in ce.predict(pairs, batch_size=32, show_progress_bar=False)
        ]

    def rerank(self, query: str, hits: list[dict], k: int) -> list[dict]:
        """hits(검색 결과, text 칸 필요)를 다시 정렬해 k개. 원래 점수는 hybridScore로 남김."""
        if not hits:
            return []
        if self._score is None:
            self._score = self._load()
        pairs, owner = [], []
        for i, h in enumerate(hits):
            for s in pieces(h.get("text", "")) or [""]:
                pairs.append((query, s))
                owner.append(i)
        scores = self._score(pairs)
        self.calls += 1
        best = [float("-inf")] * len(hits)
        for i, s in zip(owner, scores):
            best[i] = max(best[i], s)
        order = sorted(range(len(hits)), key=lambda i: -best[i])[:k]
        return [
            {**hits[i], "hybridScore": hits[i].get("score"), "score": round(best[i], 4)}
            for i in order
        ]
