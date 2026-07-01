"""独立 Worker — Redis 队列消费 / DB 轮询兜底"""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select

from src.core.config import settings
from src.core.schemas import TaskStatus
from src.db.models import DesignTask
from src.db.session import SessionLocal, init_db
from src.design.tasks import DesignTaskService
from src.queue.backend import get_task_queue

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)


async def run_task_by_id(task_id: str) -> None:
    async with SessionLocal() as session:
        service = DesignTaskService(session)
        await service.run_task(task_id)


async def poll_pending_tasks() -> None:
    async with SessionLocal() as session:
        result = await session.execute(
            select(DesignTask).where(DesignTask.status == TaskStatus.PENDING.value).limit(5)
        )
        tasks = result.scalars().all()
        for task in tasks:
            logger.info("Processing pending task %s", task.id)
            service = DesignTaskService(session)
            await service.run_task(task.id)


async def redis_loop() -> None:
    queue = get_task_queue()
    logger.info("Design worker started (redis mode)")
    while True:
        try:
            task_id = queue.dequeue_blocking(timeout=5)
            if task_id:
                logger.info("Processing redis task %s", task_id)
                await run_task_by_id(task_id)
        except Exception:
            logger.exception("Worker loop error")
        await asyncio.sleep(0.1)


async def poll_loop() -> None:
    logger.info("Design worker started (poll mode)")
    while True:
        try:
            await poll_pending_tasks()
        except Exception:
            logger.exception("Worker loop error")
        await asyncio.sleep(2)


async def main_loop() -> None:
    await init_db()
    if settings.queue_backend == "redis":
        await redis_loop()
    else:
        await poll_loop()


if __name__ == "__main__":
    asyncio.run(main_loop())
