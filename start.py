#!/usr/bin/env python3
"""本地开发启动入口"""

import uvicorn

from src.core.config import settings

if __name__ == "__main__":
    uvicorn.run(
        "src.main:app",
        host=settings.server_host,
        port=settings.server_port,
        reload=settings.app_debug,
    )
