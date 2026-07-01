"""设计成图 API"""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import require_api_key
from src.core.config import settings
from src.core.schemas import (
    DesignGenerateRequest,
    DesignTaskDetail,
    DesignTaskResponse,
    PosterGenerateRequest,
    TaskStatus,
)
from src.db.session import get_session
from src.design.tasks import DesignTaskService
from src.queue.backend import get_task_queue

router = APIRouter(prefix="/design", tags=["design"])


async def _run_design_task(task_id: str) -> None:
    from src.db.session import SessionLocal

    async with SessionLocal() as session:
        service = DesignTaskService(session)
        await service.run_task(task_id)


@router.post("/generate", response_model=DesignTaskResponse)
async def generate_design(
    body: DesignGenerateRequest,
    background_tasks: BackgroundTasks,
    tenant_id: str = Depends(require_api_key),
    session: AsyncSession = Depends(get_session),
) -> DesignTaskResponse:
    service = DesignTaskService(session)
    task = await service.create_task(tenant_id, body)

    queue = get_task_queue()
    if settings.queue_backend == "redis":
        queue.enqueue(task.id)
    else:
        background_tasks.add_task(_run_design_task, task.id)

    return DesignTaskResponse(task_id=task.id, status=TaskStatus.PENDING)


@router.post("/poster", response_model=DesignTaskResponse)
async def generate_poster(
    body: PosterGenerateRequest,
    background_tasks: BackgroundTasks,
    tenant_id: str = Depends(require_api_key),
    session: AsyncSession = Depends(get_session),
) -> DesignTaskResponse:
    """一句话生成海报/广告/宣传页（艺术培训机构场景）。"""
    service = DesignTaskService(session)
    task = await service.create_poster_task(tenant_id, body)

    queue = get_task_queue()
    if settings.queue_backend == "redis":
        queue.enqueue(task.id)
    else:
        background_tasks.add_task(_run_design_task, task.id)

    return DesignTaskResponse(task_id=task.id, status=TaskStatus.PENDING)


@router.get("/{task_id}", response_model=DesignTaskDetail)
async def get_design_task(
    task_id: str,
    _tenant_id: str = Depends(require_api_key),
    session: AsyncSession = Depends(get_session),
) -> DesignTaskDetail:
    service = DesignTaskService(session)
    task = await service.get_task(task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return await service.to_detail(task)
