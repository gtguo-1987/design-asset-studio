"""FastAPI 应用入口"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src.api.v1.router import api_router
from src.core.config import settings
from src.core.schemas import HealthResponse
from src.db.session import init_db

logging.basicConfig(
    level=logging.DEBUG if settings.app_debug else logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent.parent / "web" / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    logger.info("Design Asset Studio started on %s:%s", settings.server_host, settings.server_port)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="素材检索 + 设计图生成平台",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", app=settings.app_name)


@app.get("/files/{file_path:path}")
async def serve_output_file(file_path: str) -> FileResponse:
    """成品图 / 预览图静态访问。"""
    root = settings.design_output_dir.parent.resolve()
    full = (root / file_path).resolve()
    if not str(full).startswith(str(root.resolve())):
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Forbidden")
    if not full.exists():
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(full)


if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
