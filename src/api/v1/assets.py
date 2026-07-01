"""素材 API"""

from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, Form, UploadFile

from src.api.deps import require_api_key
from src.assets.indexer import AssetIndexer, FONT_EXTS, IMAGE_EXTS
from src.assets.retriever import AssetRetriever
from src.core.config import settings
from src.core.schemas import AssetSearchRequest, AssetSearchResponse, AssetType

router = APIRouter(prefix="/assets", tags=["assets"])


def _save_upload(file: UploadFile, asset_type: AssetType, tenant_id: str) -> Path:
    root = Path(settings.assets_library_root)
    filename = Path(file.filename or "upload.bin").name

    if asset_type == AssetType.IMAGE:
        dest_dir = root / "images"
    elif asset_type == AssetType.FONT:
        dest_dir = root / "fonts" / "commercial"
    else:
        raise ValueError("theme upload requires theme.json in a directory — use image/font for now")

    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / filename
    with dest.open("wb") as out:
        shutil.copyfileobj(file.file, out)
    return dest


@router.post("/search", response_model=AssetSearchResponse)
async def search_assets(
    body: AssetSearchRequest,
    _tenant_id: str = Depends(require_api_key),
) -> AssetSearchResponse:
    retriever = AssetRetriever()
    items = retriever.search(
        query=body.query,
        asset_type=body.asset_type,
        top_k=body.top_k,
        min_score=body.min_score,
        license_filter=body.license_filter,
    )
    return AssetSearchResponse(items=items, total=len(items))


@router.post("/upload")
async def upload_asset(
    file: UploadFile,
    asset_type: AssetType = Form(default=AssetType.IMAGE),
    tenant_id: str = Depends(require_api_key),
) -> dict:
    """上传素材并触发索引。"""
    suffix = Path(file.filename or "").suffix.lower()
    if asset_type == AssetType.IMAGE and suffix not in IMAGE_EXTS:
        return {"status": "error", "message": f"Unsupported image format: {suffix}"}
    if asset_type == AssetType.FONT and suffix not in FONT_EXTS:
        return {"status": "error", "message": f"Unsupported font format: {suffix}"}

    saved = _save_upload(file, asset_type, tenant_id)
    indexer = AssetIndexer()
    indexed = indexer.index_path(saved)

    return {
        "status": "indexed",
        "filename": file.filename,
        "tenant_id": tenant_id,
        "saved_path": str(saved.relative_to(settings.assets_library_root)).replace("\\", "/"),
        "indexed": indexed,
    }
