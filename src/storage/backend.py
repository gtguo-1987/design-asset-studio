"""成品图存储 — local / minio"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from functools import lru_cache
from pathlib import Path

from src.core.config import settings

logger = logging.getLogger(__name__)


class StorageBackend(ABC):
    @abstractmethod
    def get_urls(self, local_path: Path) -> tuple[str, str]:
        """返回 (preview_url, download_url)。"""


class LocalStorageBackend(StorageBackend):
    def get_urls(self, local_path: Path) -> tuple[str, str]:
        rel = local_path.relative_to(settings.design_output_dir.parent)
        url = f"/files/{rel.as_posix()}"
        return url, url


class MinioStorageBackend(StorageBackend):
    def __init__(self) -> None:
        from minio import Minio

        self.client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
        self._ensure_bucket()

    def _ensure_bucket(self) -> None:
        if not self.client.bucket_exists(settings.minio_bucket):
            self.client.make_bucket(settings.minio_bucket)

    def get_urls(self, local_path: Path) -> tuple[str, str]:
        object_name = local_path.relative_to(settings.design_output_dir.parent).as_posix()
        try:
            self.client.fput_object(
                settings.minio_bucket,
                object_name,
                str(local_path),
                content_type="image/png",
            )
        except Exception as e:
            logger.warning("MinIO upload failed, fallback to local URL: %s", e)
            return LocalStorageBackend().get_urls(local_path)

        from datetime import timedelta

        preview = self.client.presigned_get_object(
            settings.minio_bucket, object_name, expires=timedelta(hours=24)
        )
        download = self.client.presigned_get_object(
            settings.minio_bucket, object_name, expires=timedelta(hours=72)
        )
        return preview, download


@lru_cache
def get_storage_backend() -> StorageBackend:
    if settings.storage_backend == "minio":
        try:
            return MinioStorageBackend()
        except Exception as e:
            logger.warning("MinIO backend unavailable: %s", e)
    return LocalStorageBackend()
