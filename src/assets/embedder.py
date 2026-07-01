"""向量嵌入 — MaaS API / 本地 ML / hash 降级"""

from __future__ import annotations

import hashlib
import logging
from typing import Any

logger = logging.getLogger(__name__)


class Embedder:
    """embedding 入口：优先 MaaS API，其次本地 ML，最后 hash 向量。"""

    def __init__(self, vector_size: int = 512, backend: str = "auto") -> None:
        self.vector_size = vector_size
        self.backend = backend
        self._text_model: Any = None
        self._clip_model: Any = None
        self._clip_preprocess: Any = None
        self._maas: Any = None
        self._mode = "hash"

    def load(self) -> None:
        if self.backend == "hash":
            self._mode = "hash"
            return
        if self._mode != "hash":
            return

        if self.backend in ("auto", "api") and self._try_load_maas():
            self._mode = "api"
        elif self.backend in ("auto", "ml"):
            if self._try_load_text_model():
                self._mode = "ml"
            if self._try_load_clip():
                self._mode = "ml" if self._clip_model else self._mode

        if self._mode == "hash":
            logger.info("Embedder running in hash fallback mode (vector_size=%s)", self.vector_size)

    def _try_load_maas(self) -> bool:
        try:
            from src.core.config import settings
            from src.core.maas_client import MaasClient

            if settings.embedding_backend not in ("auto", "api"):
                return False
            client = MaasClient()
            if not client.enabled:
                return False
            self._maas = client
            logger.info(
                "Embedder using MaaS API (text=%s, vision=%s)",
                settings.embedding_text_model,
                settings.embedding_vision_model,
            )
            return True
        except Exception as e:
            logger.debug("MaaS embedder unavailable: %s", e)
            return False

    def _try_load_text_model(self) -> bool:
        try:
            from sentence_transformers import SentenceTransformer

            from src.core.config import settings

            model_name = settings.embedding_text_model
            self._text_model = SentenceTransformer(model_name)
            logger.info("Loaded local text embedding model: %s", model_name)
            return True
        except Exception as e:
            logger.debug("Local text embedding unavailable: %s", e)
            return False

    def _try_load_clip(self) -> bool:
        try:
            import open_clip
            import torch
            from PIL import Image

            from src.core.config import settings

            model_name, pretrained = settings.embedding_clip_model.split("/", 1)
            self._clip_model, _, self._clip_preprocess = open_clip.create_model_and_transforms(
                model_name, pretrained=pretrained
            )
            self._clip_model.eval()
            self._clip_device = "cuda" if torch.cuda.is_available() else "cpu"
            self._clip_model.to(self._clip_device)
            self._clip_image_cls = Image
            logger.info("Loaded CLIP model: %s/%s", model_name, pretrained)
            return True
        except Exception as e:
            logger.debug("CLIP model unavailable: %s", e)
            return False

    def embed_text(self, text: str) -> list[float]:
        self.load()
        if self._maas is not None:
            try:
                return self._fit_vector(self._maas.embed_text(text))
            except Exception as e:
                logger.warning("MaaS text embed failed: %s", e)
        if self._text_model is not None:
            vec = self._text_model.encode(text, normalize_embeddings=True)
            return self._fit_vector(vec.tolist())
        return self._hash_to_vector(text)

    def embed_image_path(self, path: str) -> list[float]:
        self.load()
        if self._maas is not None:
            try:
                return self._fit_vector(self._maas.embed_image_path(path))
            except Exception as e:
                logger.warning("MaaS image embed failed: %s", e)
        if self._clip_model is not None and self._clip_preprocess is not None:
            try:
                import torch

                img = self._clip_image_cls.open(path).convert("RGB")
                tensor = self._clip_preprocess(img).unsqueeze(0).to(self._clip_device)
                with torch.no_grad():
                    features = self._clip_model.encode_image(tensor)
                    features = features / features.norm(dim=-1, keepdim=True)
                return self._fit_vector(features[0].cpu().tolist())
            except Exception as e:
                logger.debug("CLIP embed failed for %s: %s", path, e)
        return self._hash_to_vector(path)

    def _fit_vector(self, vec: list[float]) -> list[float]:
        if len(vec) == self.vector_size:
            return vec
        if len(vec) > self.vector_size:
            return vec[: self.vector_size]
        return vec + [0.0] * (self.vector_size - len(vec))

    def _hash_to_vector(self, seed: str) -> list[float]:
        digest = hashlib.sha256(seed.encode()).digest()
        out: list[float] = []
        while len(out) < self.vector_size:
            for i in range(0, len(digest), 4):
                chunk = digest[i : i + 4]
                if len(chunk) < 4:
                    break
                val = int.from_bytes(chunk, "big") / 2**32
                out.append(val * 2 - 1)
                if len(out) >= self.vector_size:
                    break
            digest = hashlib.sha256(digest).digest()
        return out[: self.vector_size]

    @staticmethod
    def cosine_similarity(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na = sum(x * x for x in a) ** 0.5
        nb = sum(y * y for y in b) ** 0.5
        if na == 0 or nb == 0:
            return 0.0
        return dot / (na * nb)
