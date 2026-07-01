"""任务队列 — memory / redis"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from functools import lru_cache

from src.core.config import settings

logger = logging.getLogger(__name__)

QUEUE_KEY = "design:tasks"


class TaskQueue(ABC):
    @abstractmethod
    def enqueue(self, task_id: str) -> None: ...

    @abstractmethod
    def dequeue_blocking(self, timeout: int = 5) -> str | None: ...


class MemoryTaskQueue(TaskQueue):
    """由 FastAPI BackgroundTasks 处理，此处仅作占位。"""

    def enqueue(self, task_id: str) -> None:
        logger.debug("Memory queue: task %s handled by BackgroundTasks", task_id)

    def dequeue_blocking(self, timeout: int = 5) -> str | None:
        return None


class RedisTaskQueue(TaskQueue):
    def __init__(self) -> None:
        import redis

        self.client = redis.from_url(settings.redis_url, decode_responses=True)

    def enqueue(self, task_id: str) -> None:
        self.client.lpush(QUEUE_KEY, task_id)

    def dequeue_blocking(self, timeout: int = 5) -> str | None:
        result = self.client.brpop(QUEUE_KEY, timeout=timeout)
        if result:
            return result[1]
        return None


@lru_cache
def get_task_queue() -> TaskQueue:
    if settings.queue_backend == "redis":
        try:
            return RedisTaskQueue()
        except Exception as e:
            logger.warning("Redis queue unavailable, using memory: %s", e)
    return MemoryTaskQueue()
