"""Qdrant + 本地元数据存储"""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from pathlib import Path
from typing import Any, Optional

from src.core.config import settings
from src.core.schemas import AssetRecord, AssetType, LicenseType

logger = logging.getLogger(__name__)


class AssetStore:
    """素材元数据 SQLite + Qdrant 向量索引。"""

    def __init__(self) -> None:
        self.db_path = Path("data") / "assets_meta.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_sqlite()

    def _init_sqlite(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS assets (
                    id TEXT PRIMARY KEY,
                    asset_type TEXT NOT NULL,
                    path TEXT NOT NULL UNIQUE,
                    tags TEXT DEFAULT '[]',
                    license TEXT DEFAULT 'unknown',
                    metadata TEXT DEFAULT '{}',
                    thumbnail TEXT,
                    qdrant_point_id TEXT,
                    content_hash TEXT
                )
                """
            )
            cols = {row[1] for row in conn.execute("PRAGMA table_info(assets)").fetchall()}
            if "content_hash" not in cols:
                conn.execute("ALTER TABLE assets ADD COLUMN content_hash TEXT")
            conn.commit()

    def upsert_asset(self, record: dict[str, Any]) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO assets (id, asset_type, path, tags, license, metadata, thumbnail, qdrant_point_id, content_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    asset_type=excluded.asset_type,
                    path=excluded.path,
                    tags=excluded.tags,
                    license=excluded.license,
                    metadata=excluded.metadata,
                    thumbnail=excluded.thumbnail,
                    qdrant_point_id=excluded.qdrant_point_id,
                    content_hash=excluded.content_hash
                """,
                (
                    record["id"],
                    record["asset_type"],
                    record["path"],
                    json.dumps(record.get("tags", []), ensure_ascii=False),
                    record.get("license", "unknown"),
                    json.dumps(record.get("metadata", {}), ensure_ascii=False),
                    record.get("thumbnail"),
                    record.get("qdrant_point_id"),
                    record.get("content_hash"),
                ),
            )
            conn.commit()

    def get_content_hash(self, asset_id: str) -> str | None:
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT content_hash FROM assets WHERE id = ?", (asset_id,)
            ).fetchone()
        return row[0] if row else None

    @staticmethod
    def file_hash(path: Path) -> str:
        h = hashlib.md5()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()

    def list_assets(
        self,
        asset_type: Optional[AssetType] = None,
        license_filter: Optional[LicenseType] = None,
    ) -> list[AssetRecord]:
        query = "SELECT id, asset_type, path, tags, license, metadata, thumbnail FROM assets WHERE 1=1"
        params: list[Any] = []
        if asset_type:
            query += " AND asset_type = ?"
            params.append(asset_type.value)
        if license_filter:
            query += " AND license = ?"
            params.append(license_filter.value)

        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(query, params).fetchall()

        items: list[AssetRecord] = []
        for row in rows:
            items.append(
                AssetRecord(
                    id=row[0],
                    asset_type=AssetType(row[1]),
                    path=row[2],
                    tags=json.loads(row[3] or "[]"),
                    license=LicenseType(row[4]),
                    metadata=json.loads(row[5] or "{}"),
                    thumbnail=row[6],
                )
            )
        return items

    def ensure_qdrant_collection(self) -> None:
        try:
            from qdrant_client import QdrantClient
            from qdrant_client.models import Distance, VectorParams

            client = QdrantClient(url=settings.qdrant_url)
            collections = {c.name for c in client.get_collections().collections}
            if settings.qdrant_collection not in collections:
                client.create_collection(
                    collection_name=settings.qdrant_collection,
                    vectors_config=VectorParams(
                        size=settings.qdrant_vector_size,
                        distance=Distance.COSINE,
                    ),
                )
                logger.info("Created Qdrant collection: %s", settings.qdrant_collection)
        except Exception as e:
            logger.warning("Qdrant unavailable (continues with SQLite only): %s", e)
