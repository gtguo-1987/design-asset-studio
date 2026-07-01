"""API v1 路由汇总"""

from fastapi import APIRouter

from src.api.v1 import assets, design

api_router = APIRouter(prefix="/v1")
api_router.include_router(assets.router)
api_router.include_router(design.router)
