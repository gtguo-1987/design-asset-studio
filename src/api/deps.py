"""API 依赖 — 鉴权等"""

from __future__ import annotations

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.db.models import Tenant
from src.db.session import get_session

_DEMO_API_KEY = "demo-key-change-me"
_DEMO_TENANT_ID = "tenant-demo"


async def require_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    session: AsyncSession = Depends(get_session),
) -> str:
    if not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Missing {settings.api_key_header}",
        )

    result = await session.execute(select(Tenant).where(Tenant.api_key == x_api_key))
    tenant = result.scalar_one_or_none()
    if tenant:
        return tenant.id

    if x_api_key == _DEMO_API_KEY:
        return _DEMO_TENANT_ID

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid API key")
