"""初始化演示 tenant 与目录"""

from __future__ import annotations

import asyncio
import uuid

from sqlalchemy import select

from src.db.models import Tenant
from src.db.session import SessionLocal, init_db


async def main() -> None:
    await init_db()
    async with SessionLocal() as session:
        existing = await session.execute(select(Tenant).where(Tenant.api_key == "demo-key-change-me"))
        if existing.scalar_one_or_none():
            print("Demo tenant already exists (api_key=demo-key-change-me)")
            return
        session.add(
            Tenant(
                id=str(uuid.uuid4()),
                name="demo",
                api_key="demo-key-change-me",
                library_prefix="",
            )
        )
        await session.commit()
        print("Created demo tenant — api_key=demo-key-change-me")


if __name__ == "__main__":
    asyncio.run(main())
