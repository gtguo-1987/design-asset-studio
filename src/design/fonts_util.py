"""系统中文字体解析 — 避免 Pillow 回退到不支持中文的默认字体"""

from __future__ import annotations

import logging
import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def _collect_system_font_paths() -> list[Path]:
    paths: list[Path] = []

    if sys.platform == "win32":
        fonts_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        for name in (
            "msyh.ttc",
            "msyhbd.ttc",
            "msyhl.ttc",
            "simhei.ttf",
            "simsun.ttc",
            "simkai.ttf",
            "STZHONGS.TTF",
        ):
            candidate = fonts_dir / name
            if candidate.exists():
                paths.append(candidate)

    elif sys.platform == "darwin":
        for base in (
            Path("/System/Library/Fonts"),
            Path("/Library/Fonts"),
        ):
            for name in ("PingFang.ttc", "STHeiti Light.ttc", "Arial Unicode.ttf", "Hiragino Sans GB.ttc"):
                candidate = base / name
                if candidate.exists():
                    paths.append(candidate)

    else:
        for base in (
            Path("/usr/share/fonts"),
            Path("/usr/local/share/fonts"),
            Path.home() / ".fonts",
        ):
            if not base.exists():
                continue
            for pattern in ("**/NotoSansCJK*.ttc", "**/wqy-microhei.ttc", "**/DroidSansFallback*.ttf"):
                paths.extend(base.glob(pattern))

    return paths


@lru_cache
def resolve_cjk_font_path() -> Path | None:
    for path in _collect_system_font_paths():
        if _verify_cjk_font(path):
            logger.debug("Using CJK font: %s", path)
            return path
    logger.warning("No CJK font found on system")
    return None


def _verify_cjk_font(path: Path) -> bool:
    try:
        from PIL import ImageFont

        for index in (0, 1, 2):
            try:
                font = ImageFont.truetype(str(path), size=32, index=index)
            except OSError:
                continue
            bbox = font.getbbox("测")
            if bbox and (bbox[2] - bbox[0]) > 4:
                return True
        return False
    except Exception:
        return False


def load_cjk_font(size: int, ImageFont: Any, bold: bool = False) -> Any:
    """加载支持中文的字体；找不到时抛出异常，禁止静默回退到 load_default。"""
    asset_root = Path(__file__).resolve().parents[2] / "assets_library" / "fonts"
    if asset_root.exists():
        for font_file in asset_root.rglob("*"):
            if font_file.suffix.lower() in {".ttf", ".otf", ".ttc"}:
                try:
                    return ImageFont.truetype(str(font_file), size=size)
                except OSError:
                    continue

    path = resolve_cjk_font_path()
    if not path:
        raise RuntimeError(
            "未找到中文字体。请在 Windows 上确认存在 msyh.ttc，或将字体文件放入 assets_library/fonts/"
        )

    suffix = path.suffix.lower()
    if suffix == ".ttc":
        indices = (1, 0, 2) if bold else (0, 1, 2)
        for index in indices:
            try:
                return ImageFont.truetype(str(path), size=size, index=index)
            except OSError:
                continue
        raise RuntimeError(f"无法加载字体: {path}")

    return ImageFont.truetype(str(path), size=size)
