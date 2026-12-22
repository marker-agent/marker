"""임베딩 모델 (뜻 검색용). 기본은 dragonkue/BGE-m3-ko (Apache-2.0).

12/13 하윤 결정: KURE-v1과 점수가 같아서(차이 1~3문항, 흔들림 안), 봇 v3가 쓰는 KURE-v1과 **다른 모델**을 골랐어요.
검증하는 쪽이 봇과 같은 모델을 쓰면 봇이 못 찾는 근거를 MARKER도 같이 못 찾을 수 있어서예요.

sentence-transformers(+ torch)가 무거워서 선택 설치예요: `uv sync --extra embed`
GPU가 없으면 CPU로 돌아가는데 느려요 (시험 문서 2,286쪽 기준 GPU 약 2분, 노트북 CPU 1~2시간).
그래서 문서 조각 벡터는 cache_dir에 저장해 두고 다시 씁니다.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

DEFAULT_MODEL = "dragonkue/BGE-m3-ko"


class SentenceEmbedder:
    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        device: str | None = None,
        max_len: int = 512,
        batch: int = 16,
        cache_dir: str | Path | None = None,
    ):
        self.model_id, self.device, self.max_len, self.batch = (
            model,
            device,
            max_len,
            batch,
        )
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self._model = None

    def load_model(self):
        """미리 준비하거나 첫 encode에서 불러온 모델을 재사용한다."""
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as e:
                raise ImportError(
                    "임베딩은 선택 설치예요: 레포 맨 위에서 `uv sync --extra embed`"
                ) from e
            self._model = SentenceTransformer(self.model_id, device=self.device)
            self._model.max_seq_length = self.max_len
        return self._model

    def encode(self, texts: list[str]) -> np.ndarray:
        """정규화된 벡터 (len(texts), 차원). 여러 개를 한 번에 넣으면 cache_dir에 저장해 다시 씀."""
        f = None
        if self.cache_dir and len(texts) > 1:
            h = hashlib.md5(
                json.dumps(
                    [self.model_id, self.max_len, texts], ensure_ascii=False
                ).encode()
            ).hexdigest()[:12]
            f = self.cache_dir / f"{self.model_id.replace('/', '__')}-{h}.npy"
            if f.exists():
                return np.load(f)
        v = self.load_model().encode(
            texts,
            batch_size=self.batch,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        v = np.asarray(v, dtype=np.float32)
        if f is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            np.save(f, v)
        return v
