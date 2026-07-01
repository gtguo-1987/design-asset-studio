"""素材检索 — 向量 + 过滤（骨架）"""

from __future__ import annotations

import logging
from typing import Optional

from src.assets.embedder import Embedder
from src.assets.store import AssetStore
from src.core.config import settings
from src.core.schemas import AssetRecord, AssetType, LicenseType

logger = logging.getLogger(__name__)


class AssetRetriever:
    def __init__(self) -> None:
        self.store = AssetStore()
        self.embedder = Embedder(
            vector_size=settings.qdrant_vector_size,
            backend=settings.embedding_backend,
        )

    def search(
        self,
        query: str,
        asset_type: AssetType = AssetType.IMAGE,
        top_k: Optional[int] = None,
        min_score: Optional[float] = None,
        license_filter: Optional[LicenseType] = None,
    ) -> list[AssetRecord]:
        top_k = top_k or settings.retrieval_top_k
        min_score = min_score if min_score is not None else settings.min_score
        license_filter = license_filter or LicenseType(settings.default_license_filter)

        qdrant_hits = self._search_qdrant(query, asset_type, top_k, license_filter)
        if qdrant_hits:
            return [h for h in qdrant_hits if (h.score or 0) >= min_score][:top_k]

        return self._search_fallback_sqlite(query, asset_type, top_k, min_score, license_filter)

    def _search_qdrant(
        self,
        query: str,
        asset_type: AssetType,
        top_k: int,
        license_filter: LicenseType,
    ) -> list[AssetRecord]:
        try:
            from qdrant_client import QdrantClient
            from qdrant_client.models import FieldCondition, Filter, MatchValue

            client = QdrantClient(url=settings.qdrant_url)
            vector = self.embedder.embed_text(query)
            hits = client.search(
                collection_name=settings.qdrant_collection,
                query_vector=vector,
                limit=top_k * 2,
                query_filter=Filter(
                    must=[
                        FieldCondition(key="asset_type", match=MatchValue(value=asset_type.value)),
                        FieldCondition(key="license", match=MatchValue(value=license_filter.value)),
                    ]
                ),
            )
            all_assets = {a.id: a for a in self.store.list_assets()}
            results: list[AssetRecord] = []
            for hit in hits:
                asset_id = hit.payload.get("asset_id") if hit.payload else None
                if not asset_id or asset_id not in all_assets:
                    continue
                item = all_assets[asset_id]
                item.score = float(hit.score)
                results.append(item)
            results.sort(key=lambda x: x.score or 0, reverse=True)
            return results[:top_k]
        except Exception as e:
            logger.debug("Qdrant search fallback: %s", e)
            return []

    def _search_fallback_sqlite(
        self,
        query: str,
        asset_type: AssetType,
        top_k: int,
        min_score: float,
        license_filter: LicenseType,
    ) -> list[AssetRecord]:
        """无 Qdrant 时用 SQLite + 文本/hash 相似度兜底。"""
        items = self.store.list_assets(asset_type=asset_type, license_filter=license_filter)
        if not items and license_filter != LicenseType.UNKNOWN:
            items = self.store.list_assets(asset_type=asset_type)

        query_vec = self.embedder.embed_text(query)
        scored: list[AssetRecord] = []
        for item in items:
            seed = item.path + " " + " ".join(item.tags)
            if item.metadata.get("name"):
                seed += " " + str(item.metadata["name"])
            score = self.embedder.cosine_similarity(query_vec, self.embedder.embed_text(seed))
            score = self._boost_tag_match(query, item, score)
            if score >= min_score:
                item.score = score
                scored.append(item)

        scored.sort(key=lambda x: x.score or 0, reverse=True)
        return scored[:top_k]

    @staticmethod
    def _boost_tag_match(query: str, item: AssetRecord, score: float) -> float:
        """hash 向量模式下，标签/名称子串命中时提升分数。"""
        haystack = " ".join(item.tags)
        name = str(item.metadata.get("name", ""))
        haystack = f"{haystack} {name} {item.path}"
        if any(token and token in haystack for token in query.replace("，", " ").split()):
            return max(score, 0.9)
        if query in haystack or haystack in query:
            return max(score, 0.85)
        return score
