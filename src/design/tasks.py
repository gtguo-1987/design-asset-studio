"""设计任务编排 — 检索 → 合成 → 生图兜底"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.assets.indexer import AssetIndexer
from src.assets.retriever import AssetRetriever
from src.core.config import settings
from src.core.schemas import (
    AssetRecord,
    AssetType,
    DesignGenerateRequest,
    DesignTaskDetail,
    LicenseType,
    PosterGenerateRequest,
    PosterMeta,
    TaskStatus,
)
from src.db.models import DesignTask
from src.design.composer import DesignComposer
from src.design.fallback import BackgroundGenerator
from src.design.poster_parser import PosterParser

logger = logging.getLogger(__name__)


class DesignTaskService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.retriever = AssetRetriever()
        self.composer = DesignComposer()
        self.fallback = BackgroundGenerator()
        self.indexer = AssetIndexer()
        self.poster_parser = PosterParser()

    async def create_poster_task(
        self,
        tenant_id: str,
        request: PosterGenerateRequest,
    ) -> DesignTask:
        meta, size = self.poster_parser.parse(request)
        design_request = DesignGenerateRequest(
            title=meta.title,
            subtitle=meta.subtitle,
            size=size,
            style_prompt=meta.style_prompt,
            theme_id="auto",
            license=LicenseType.COMMERCIAL,
            poster=meta,
        )
        return await self.create_task(tenant_id, design_request)

    async def create_task(
        self,
        tenant_id: str,
        request: DesignGenerateRequest,
    ) -> DesignTask:
        task = DesignTask(
            id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            status=TaskStatus.PENDING.value,
            request_json=request.model_dump_json(),
        )
        self.session.add(task)
        await self.session.commit()
        await self.session.refresh(task)
        return task

    async def get_task(self, task_id: str) -> DesignTask | None:
        result = await self.session.execute(select(DesignTask).where(DesignTask.id == task_id))
        return result.scalar_one_or_none()

    async def to_detail(self, task: DesignTask) -> DesignTaskDetail:
        result_data = json.loads(task.result_json) if task.result_json else {}
        poster_data = result_data.get("poster")
        if not poster_data:
            try:
                req = DesignGenerateRequest.model_validate_json(task.request_json)
                if req.poster:
                    poster_data = req.poster.model_dump()
            except Exception:
                poster_data = None
        poster = PosterMeta.model_validate(poster_data) if poster_data else None
        return DesignTaskDetail(
            task_id=task.id,
            status=TaskStatus(task.status),
            preview_url=result_data.get("preview_url"),
            download_url=result_data.get("download_url"),
            used_assets=result_data.get("used_assets", []),
            error=task.error,
            created_at=task.created_at,
            updated_at=task.updated_at,
            poster=poster,
        )

    async def run_task(self, task_id: str) -> None:
        task = await self.get_task(task_id)
        if not task:
            return

        task.status = TaskStatus.RUNNING.value
        task.updated_at = datetime.now(timezone.utc)
        await self.session.commit()

        try:
            request = DesignGenerateRequest.model_validate_json(task.request_json)
            style_q = request.style_prompt or request.title
            if request.poster:
                style_q = f"{style_q} 艺术培训机构 {request.poster.poster_type.value}"

            background_hits = self.retriever.search(
                style_q,
                asset_type=AssetType.IMAGE,
                min_score=0.0,
                license_filter=request.license,
            )
            background = background_hits[0] if background_hits else None
            background_path: Path | None = None

            # 海报任务：始终用万相/艺术纹理生成专用背景，不复用旧素材
            if request.poster and settings.enable_generation_fallback:
                background = None
                bg_prompt = request.poster.style_prompt or style_q
                logger.info("Poster mode — generating dedicated background for task %s", task_id)
                background_path = self.fallback.generate(
                    bg_prompt,
                    request.size,
                    task_id,
                    poster_mode=True,
                )
                rel = background_path.relative_to(settings.assets_library_root)
                generated_record = {
                    "id": f"gen_{task_id[:8]}",
                    "asset_type": "image",
                    "path": rel.as_posix(),
                    "tags": ["generated", "poster", bg_prompt[:32]],
                    "license": request.license.value,
                    "metadata": {"source": "poster_fallback", "prompt": bg_prompt},
                    "thumbnail": rel.as_posix(),
                    "qdrant_point_id": f"gen_{task_id[:8]}",
                    "content_hash": self.indexer.store.file_hash(background_path),
                }
                self.indexer.store.upsert_asset(generated_record)
                background = AssetRecord(
                    id=generated_record["id"],
                    asset_type=AssetType.IMAGE,
                    path=generated_record["path"],
                    tags=generated_record["tags"],
                    license=request.license,
                    metadata=generated_record["metadata"],
                    thumbnail=generated_record["thumbnail"],
                )

            theme = self._resolve_theme(request, style_q)
            font_hits = self.retriever.search(
                f"{style_q} 标题字体",
                asset_type=AssetType.FONT,
                top_k=2,
                license_filter=request.license,
            )

            if not request.poster and not background and settings.enable_generation_fallback:
                logger.info("No background hit — generating fallback for task %s", task_id)
                background_path = self.fallback.generate(style_q, request.size, task_id)
                rel = background_path.relative_to(settings.assets_library_root)
                generated_record = {
                    "id": f"gen_{task_id[:8]}",
                    "asset_type": "image",
                    "path": rel.as_posix(),
                    "tags": ["generated", style_q[:32]],
                    "license": request.license.value,
                    "metadata": {"source": "fallback", "prompt": style_q},
                    "thumbnail": rel.as_posix(),
                    "qdrant_point_id": f"gen_{task_id[:8]}",
                    "content_hash": self.indexer.store.file_hash(background_path),
                }
                self.indexer.store.upsert_asset(generated_record)
                background = AssetRecord(
                    id=generated_record["id"],
                    asset_type=AssetType.IMAGE,
                    path=generated_record["path"],
                    tags=generated_record["tags"],
                    license=request.license,
                    metadata=generated_record["metadata"],
                    thumbnail=generated_record["thumbnail"],
                )

            result = self.composer.compose(
                request=request,
                background=background,
                theme=theme,
                fonts=font_hits,
                task_id=task_id,
                background_path=background_path,
            )

            task.status = TaskStatus.DONE.value
            task.result_json = json.dumps(result, ensure_ascii=False)
            task.error = None
        except Exception as e:
            logger.exception("Task failed: %s", task_id)
            task.status = TaskStatus.FAILED.value
            task.error = str(e)

        task.updated_at = datetime.now(timezone.utc)
        await self.session.commit()

    def _resolve_theme(self, request: DesignGenerateRequest, style_q: str) -> AssetRecord | None:
        if request.theme_id != "auto":
            themes = self.retriever.search(
                request.theme_id,
                asset_type=AssetType.THEME,
                top_k=1,
                min_score=0.0,
                license_filter=request.license,
            )
            return themes[0] if themes else None

        theme_hits = self.retriever.search(
            style_q,
            asset_type=AssetType.THEME,
            top_k=1,
            min_score=0.0,
            license_filter=request.license,
        )
        return theme_hits[0] if theme_hits else None
