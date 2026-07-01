"""素材入库 — 扫描目录、打标、写索引"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from src.assets.embedder import Embedder
from src.assets.store import AssetStore
from src.core.config import settings

logger = logging.getLogger(__name__)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
FONT_EXTS = {".ttf", ".otf", ".woff", ".woff2"}


class AssetIndexer:
    def __init__(self) -> None:
        self.store = AssetStore()
        self.embedder = Embedder(
            vector_size=settings.qdrant_vector_size,
            backend=settings.embedding_backend,
        )
        self.root = Path(settings.assets_library_root)

    def index_all(self, incremental: bool = False) -> dict[str, int]:
        stats = {"image": 0, "font": 0, "theme": 0, "skipped": 0, "unchanged": 0}
        self.store.ensure_qdrant_collection()

        if not self.root.exists():
            logger.warning("Assets library root not found: %s", self.root)
            return stats

        for path in self.root.rglob("*"):
            if path.is_dir() or path.name.startswith("."):
                continue
            if path.suffix.lower() in IMAGE_EXTS and "themes" not in path.parts and "generated" not in path.parts:
                if self._index_image(path, incremental):
                    stats["image"] += 1
                else:
                    stats["unchanged"] += 1
            elif path.suffix.lower() in FONT_EXTS:
                if self._index_font(path, incremental):
                    stats["font"] += 1
                else:
                    stats["unchanged"] += 1
            elif path.name == "theme.json":
                if self._index_theme(path.parent, incremental):
                    stats["theme"] += 1
                else:
                    stats["unchanged"] += 1
            else:
                stats["skipped"] += 1

        logger.info("Index complete: %s", stats)
        return stats

    def index_path(self, path: Path) -> dict[str, Any] | None:
        """索引单个文件或主题目录，供 upload API 调用。"""
        self.store.ensure_qdrant_collection()
        path = path.resolve()
        if not str(path).startswith(str(self.root.resolve())):
            path = self.root / path.name

        if path.suffix.lower() in IMAGE_EXTS:
            self._index_image(path, incremental=False)
            return {"type": "image", "path": str(path.relative_to(self.root)).replace("\\", "/")}
        if path.suffix.lower() in FONT_EXTS:
            self._index_font(path, incremental=False)
            return {"type": "font", "path": str(path.relative_to(self.root)).replace("\\", "/")}
        if path.is_dir() and (path / "theme.json").exists():
            self._index_theme(path, incremental=False)
            return {"type": "theme", "path": str(path.relative_to(self.root)).replace("\\", "/")}
        return None

    def _asset_id(self, path: Path) -> str:
        rel = str(path.relative_to(self.root))
        return hashlib.md5(rel.encode()).hexdigest()[:12]

    def _should_skip(self, asset_id: str, path: Path, incremental: bool) -> bool:
        if not incremental:
            return False
        current = self.store.file_hash(path)
        stored = self.store.get_content_hash(asset_id)
        return stored == current

    def _index_image(self, path: Path, incremental: bool) -> bool:
        asset_id = f"img_{self._asset_id(path)}"
        if self._should_skip(asset_id, path, incremental):
            return False

        rel = str(path.relative_to(self.root))
        content_hash = self.store.file_hash(path)
        record: dict[str, Any] = {
            "id": asset_id,
            "asset_type": "image",
            "path": rel.replace("\\", "/"),
            "tags": [],
            "license": "unknown",
            "metadata": {"filename": path.name},
            "thumbnail": rel.replace("\\", "/"),
            "qdrant_point_id": asset_id,
            "content_hash": content_hash,
        }
        self.store.upsert_asset(record)
        self._upsert_qdrant(record, self.embedder.embed_image_path(str(path)))
        return True

    def _index_font(self, path: Path, incremental: bool) -> bool:
        asset_id = f"font_{self._asset_id(path)}"
        if self._should_skip(asset_id, path, incremental):
            return False

        rel = str(path.relative_to(self.root))
        license_guess = "commercial" if "commercial" in path.parts else "internal"
        content_hash = self.store.file_hash(path)
        record = {
            "id": asset_id,
            "asset_type": "font",
            "path": rel.replace("\\", "/"),
            "tags": [path.stem],
            "license": license_guess,
            "metadata": {"family": path.stem, "format": path.suffix.lstrip(".")},
            "thumbnail": None,
            "qdrant_point_id": asset_id,
            "content_hash": content_hash,
        }
        self.store.upsert_asset(record)
        text = f"字体 {path.stem} {license_guess}"
        self._upsert_qdrant(record, self.embedder.embed_text(text))
        return True

    def _index_theme(self, theme_dir: Path, incremental: bool) -> bool:
        theme_json = theme_dir / "theme.json"
        if not theme_json.exists():
            return False

        data = json.loads(theme_json.read_text(encoding="utf-8"))
        asset_id = data.get("theme_id", f"theme_{self._asset_id(theme_dir)}")
        if self._should_skip(asset_id, theme_json, incremental):
            return False

        rel = str(theme_dir.relative_to(self.root))
        preview = theme_dir / "preview.png"
        content_hash = self.store.file_hash(theme_json)
        record = {
            "id": asset_id,
            "asset_type": "theme",
            "path": rel.replace("\\", "/"),
            "tags": data.get("tags", []),
            "license": data.get("license", "commercial"),
            "metadata": data,
            "thumbnail": str(preview.relative_to(self.root)).replace("\\", "/") if preview.exists() else None,
            "qdrant_point_id": asset_id,
            "content_hash": content_hash,
        }
        self.store.upsert_asset(record)
        desc = f"{data.get('name', '')} {' '.join(data.get('tags', []))}"
        vec = (
            self.embedder.embed_image_path(str(preview))
            if preview.exists()
            else self.embedder.embed_text(desc)
        )
        self._upsert_qdrant(record, vec)
        return True

    def _upsert_qdrant(self, record: dict[str, Any], vector: list[float]) -> None:
        try:
            from qdrant_client import QdrantClient
            from qdrant_client.models import PointStruct

            client = QdrantClient(url=settings.qdrant_url)
            client.upsert(
                collection_name=settings.qdrant_collection,
                points=[
                    PointStruct(
                        id=record["qdrant_point_id"],
                        vector=vector,
                        payload={
                            "asset_id": record["id"],
                            "asset_type": record["asset_type"],
                            "path": record["path"],
                            "license": record.get("license", "unknown"),
                        },
                    )
                ],
            )
        except Exception as e:
            logger.debug("Qdrant upsert skipped: %s", e)
