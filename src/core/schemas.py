"""Pydantic 请求/响应模型"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class AssetType(str, Enum):
    IMAGE = "image"
    FONT = "font"
    THEME = "theme"


class LicenseType(str, Enum):
    COMMERCIAL = "commercial"
    INTERNAL = "internal"
    UNKNOWN = "unknown"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


# ─── Assets ────────────────────────────────────────────


class AssetSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, description="检索描述，如「赛博朋克竖版背景」")
    asset_type: AssetType = AssetType.IMAGE
    top_k: int = Field(default=5, ge=1, le=20)
    min_score: Optional[float] = Field(default=None, ge=0, le=1)
    license_filter: Optional[LicenseType] = None


class AssetRecord(BaseModel):
    id: str
    asset_type: AssetType
    path: str
    tags: list[str] = Field(default_factory=list)
    license: LicenseType = LicenseType.UNKNOWN
    metadata: dict[str, Any] = Field(default_factory=dict)
    thumbnail: Optional[str] = None
    score: Optional[float] = None


class AssetSearchResponse(BaseModel):
    items: list[AssetRecord]
    total: int


# ─── Design ────────────────────────────────────────────


class PosterType(str, Enum):
    ENROLLMENT = "enrollment"
    COURSE = "course"
    EVENT = "event"
    PROMOTION = "promotion"
    BRAND = "brand"


class PosterFormat(str, Enum):
    POSTER = "poster"
    AD = "ad"
    PROMO = "promo"


class PosterMeta(BaseModel):
    poster_type: PosterType = PosterType.ENROLLMENT
    format: PosterFormat = PosterFormat.POSTER
    badge: Optional[str] = None
    title: str = ""
    subtitle: Optional[str] = None
    contact: Optional[str] = None
    cta: Optional[str] = None
    institution: Optional[str] = None
    highlights: list[str] = Field(default_factory=list)
    style_prompt: str = ""
    original_prompt: Optional[str] = None


class PosterGenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=4, description="一句话描述海报需求")
    format: PosterFormat = Field(default=PosterFormat.POSTER, description="poster/ad/promo")
    size: Optional[str] = Field(default=None, description="留空则按 format 自动选择尺寸")
    poster_type: Optional[PosterType] = Field(default=None, description="留空则自动识别")
    institution: Optional[str] = Field(default=None, description="机构名称")


class DesignGenerateRequest(BaseModel):
    title: str = Field(..., min_length=1, description="主标题")
    subtitle: Optional[str] = Field(default=None, description="副标题")
    size: str = Field(default="1080x1920", description="宽x高，如 1080x1920")
    style_prompt: str = Field(
        default="",
        description="风格描述，用于检索背景/主题/字体",
    )
    theme_id: str = Field(default="auto", description="auto 或指定 theme_id")
    license: LicenseType = Field(default=LicenseType.COMMERCIAL)
    reference_image_url: Optional[str] = Field(
        default=None,
        description="可选参考图 URL，用于以图搜素材",
    )
    poster: Optional[PosterMeta] = Field(default=None, description="艺术培训海报扩展信息")


class DesignTaskResponse(BaseModel):
    task_id: str
    status: TaskStatus


class DesignTaskDetail(BaseModel):
    task_id: str
    status: TaskStatus
    preview_url: Optional[str] = None
    download_url: Optional[str] = None
    used_assets: list[str] = Field(default_factory=list)
    error: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    poster: Optional[PosterMeta] = None


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str = "0.1.0"
