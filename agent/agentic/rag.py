"""Modular RAG (탐색용): Agent가 "무엇을 더 물을지" 찾을 때 쓰는 근거 검색 모듈들.

| 모듈 | 함수 | 하는 일 |
| --- | --- | --- |
| Hybrid Retrieval | hybrid() | BM25(글자 2개) + BGE-m3-ko (임베딩이 있을 때) — evidence.index 그대로 |
| Query Rewriting | rewrite() | 찾고 싶은 것을 문서 말투 검색어 2~3개로 (LLM) |
| Iterative Retrieval | iterative() | 원래 검색어 + 바꾼 검색어마다 찾아 합침 |
| Adaptive Retrieval | adaptive() | 먼저 hybrid만, 충분하지 않다고 판단될 때만 iterative |
| Recursive Retrieval | follow_references() | 근거에 "제N조 · 제N호 · 별표 N" 같은 참조가 있으면 그 조항이 있는 쪽을 찾아 따라감 |

채점 근거(Harness)는 일부러 넓게 넣지 않는다: korag 실험에서 채점 근거를 늘리면 비용 3배 · 재현율 하락 (12/14).
이 모듈들은 "어디를 더 찔러 볼지" 찾는 데 쓴다.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from functools import cached_property

from evidence.embed import SentenceEmbedder
from evidence.index import EvidenceIndex, chunk_id
from evidence.synonyms import expand
from prompts import load

from agentic.llm import S, ask_json, schema

PROMPTS = {"agent.rewrite": "v1.0"}
REWRITE_SYSTEM = load("agent.rewrite", PROMPTS["agent.rewrite"])
REWRITE_FMT = schema("rewrite", {"queries": {"type": "array", "items": S}})

# 다른 조항을 가리키는 말: 제3조 · 제3조의2 · 제2항 · 제4호 · 별표 9 · 별표9의2
REF_RE = re.compile(
    r"(제\s*\d+\s*조(?:\s*의\s*\d+)?(?:\s*제\s*\d+\s*항)?(?:\s*제\s*\d+\s*호)?|별표\s*\d+(?:\s*의\s*\d+)?)"
)


def _norm_ref(r: str) -> str:
    return re.sub(r"\s+", "", r)


class Library:
    """문서 쪽 목록 + 색인. 쪽은 evidence.reader.read_pdf 결과 모양 ({doc_id, source, page, text, ...})."""

    def __init__(
        self, pages: list[dict], embedder=None, chat=None, synonyms=None, reranker=None
    ):
        self.pages = [dict(p) for p in pages if p.get("text", "").strip()]
        # 동의어 확장 (evidence.synonyms). 기본 꺼짐: 켜면 채점 근거가 바뀌므로 차등 비교 뒤에 (12/21)
        self.synonyms = synonyms
        self.embedder = embedder
        self.by_id = {chunk_id(p): p for p in self.pages}
        self.chat = chat  # Query Rewriting에만 씀. 없으면 rewrite는 빈 목록
        # 리랭커 (agentic.rerank). 있으면 혼합 검색 top-20을 다시 정렬해 k개 (12/21 실험 75→97/144)
        self.reranker = reranker

    @cached_property
    def index(self) -> EvidenceIndex:
        """문서 확인 중에는 모델을 불러오지 않고 실행 시 한 번 색인한다."""
        if isinstance(self.embedder, SentenceEmbedder):
            # 문서 벡터가 캐시에 있어도 질문과 봇 답을 인코딩할 모델이 필요하다.
            self.embedder.load_model()
        return EvidenceIndex(self.pages, embedder=self.embedder)

    def get(self, cid: str) -> dict | None:
        p = self.by_id.get(cid)
        return {"chunk_id": cid, **p} if p else None

    def add_text(self, doc_id: str, page: int, text: str, source: str = "") -> str:
        """호스트(사용자 Agent)가 읽어 준 그림 쪽 글을 덧붙임 (MCP submit_page_text). 색인을 다시 만든다."""
        for p in self.pages:
            if p["doc_id"] == doc_id and p["page"] == page:
                p["text"] = (
                    p["text"].rstrip() + "\n\n[호스트가 읽은 그림 쪽 글]\n" + text
                )
                break
        else:
            self.pages.append(
                {
                    "doc_id": doc_id,
                    "source": source or doc_id,
                    "page": page,
                    "text": "[호스트가 읽은 그림 쪽 글]\n" + text,
                }
            )
        self.__dict__.pop("index", None)
        self.by_id = {chunk_id(p): p for p in self.pages}
        return f"{doc_id}-p{page}"

    # ── Hybrid ──
    def hybrid(self, query: str, k: int = 5) -> list[dict]:
        if not (query or "").strip():
            return []
        q = expand(query, self.synonyms)
        if self.reranker is None:
            return self.index.search(q, k)
        return self.reranker.rerank(query, self.index.search(q, max(20, k)), k)

    # ── Query Rewriting ──
    def rewrite(self, need: str) -> list[str]:
        if self.chat is None:
            return []
        got = ask_json(self.chat, REWRITE_SYSTEM, f"<need>{need}</need>", REWRITE_FMT)
        return [q for q in got.get("queries", []) if q.strip()][:3]

    # ── Iterative ──
    def iterative(self, need: str, k: int = 5) -> list[dict]:
        seen, out = set(), []
        for q in [need, *self.rewrite(need)]:
            for h in self.hybrid(q, k):
                if h["chunk_id"] not in seen:
                    seen.add(h["chunk_id"])
                    out.append(h)
        return out

    # ── Adaptive ──
    def adaptive(
        self, need: str, enough: Callable[[list[dict]], bool], k: int = 5
    ) -> tuple[list[dict], bool]:
        """(쪽 목록, 넓혔나). enough(쪽들)가 False일 때만 Query Rewriting + Iterative로 넓힌다."""
        first = self.hybrid(need, k)
        if enough(first):
            return first, False
        more = self.iterative(need, k)
        have = {h["chunk_id"] for h in first}
        return first + [h for h in more if h["chunk_id"] not in have], True

    # ── Recursive ──
    def references(self, text: str) -> list[str]:
        """글 안의 다른 조항 참조 (중복 없이, 나온 순서)."""
        out = []
        for m in REF_RE.finditer(text or ""):
            r = _norm_ref(m.group(1))
            if r not in out:
                out.append(r)
        return out

    def follow_references(
        self, page: dict, k_per_ref: int = 2, max_refs: int = 4
    ) -> list[dict]:
        """그 쪽이 가리키는 조항이 '정의되어 있는' 쪽을 같은 문서에서 찾는다 (자기 쪽은 뺌).
        정의된 쪽 = 참조 글이 줄 앞에 오거나 '( 〔 [ :' 앞에 오는 쪽을 먼저, 없으면 그 글이 들어 있는 쪽."""
        here = page.get("chunk_id") or chunk_id(page)
        doc = page.get("doc_id")
        found, seen = [], {here}
        for ref in self.references(page.get("text", ""))[:max_refs]:
            pat = re.compile(r"\s*".join(map(re.escape, ref)))
            head = re.compile(r"(^|\n)\s*[<\[〔(]?\s*" + pat.pattern)
            cands = [
                p
                for p in self.pages
                if p.get("doc_id") == doc
                and chunk_id(p) not in seen
                and pat.search(p["text"])
            ]
            cands.sort(key=lambda p: (not head.search(p["text"]), p["page"]))
            for p in cands[:k_per_ref]:
                seen.add(chunk_id(p))
                found.append(
                    {
                        "chunk_id": chunk_id(p),
                        **{f: p[f] for f in ("doc_id", "source", "page", "text")},
                        "ref": ref,
                    }
                )
        return found
