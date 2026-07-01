"""检索未命中时的背景生图兜底 — 万相 API / 艺术风纹理"""

from __future__ import annotations

import hashlib
import logging
import random
from pathlib import Path

from src.core.config import settings
from src.design.poster_templates import ART_BG_PALETTES, build_background_prompt

logger = logging.getLogger(__name__)


class BackgroundGenerator:
    """优先调用 MaaS 万相生图，否则本地艺术风纹理背景。"""

    def generate(
        self,
        prompt: str,
        size: str,
        task_id: str,
        *,
        poster_mode: bool = False,
    ) -> Path:
        w, h = (int(x) for x in size.split("x"))
        out_dir = settings.assets_library_root / "generated"
        out_dir.mkdir(parents=True, exist_ok=True)
        wanx_prompt = build_background_prompt(prompt, prompt) if poster_mode else prompt
        digest = hashlib.md5(f"v2:{task_id}:{wanx_prompt}".encode()).hexdigest()[:10]
        output_path = out_dir / f"bg_{digest}_{w}x{h}.png"

        if output_path.exists():
            return output_path

        if settings.llm_api_key or settings.generation_api_key:
            try:
                self._generate_via_maas(wanx_prompt, w, h, output_path)
                return output_path
            except Exception as e:
                logger.warning("Wanx generation failed: %s — using local art texture", e)

        self._generate_art_texture(wanx_prompt, w, h, output_path)
        return output_path

    def _generate_via_maas(self, prompt: str, width: int, height: int, output_path: Path) -> None:
        from src.core.maas_client import MaasClient

        client = MaasClient()
        if not client.enabled:
            raise ValueError("MaaS client not configured")

        content = client.generate_image(prompt, width, height)
        output_path.write_bytes(content)
        self._resize_if_needed(output_path, width, height)
        logger.info("Generated Wanx background: %s", output_path)

    def _resize_if_needed(self, path: Path, width: int, height: int) -> None:
        try:
            from PIL import Image
        except ImportError:
            return
        with Image.open(path) as img:
            if img.size == (width, height):
                return
            img = img.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)
            img.save(path, format="PNG")

    def _generate_art_texture(self, prompt: str, width: int, height: int, output_path: Path) -> None:
        """本地兜底：暖色渐变 + 水彩光斑，避免纯绿块。"""
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            output_path.write_bytes(
                bytes.fromhex(
                    "89504e470d0a1a0a0000000d494844520000000100000001080600"
                    "00001f15c4890000000a49444154789c630001000005000100"
                    "0d0a2db40000000049454e44ae426082"
                )
            )
            return

        seed = int(hashlib.md5(prompt.encode()).hexdigest()[:8], 16)
        rng = random.Random(seed)
        top, mid, bottom = ART_BG_PALETTES[seed % len(ART_BG_PALETTES)]

        base = Image.new("RGB", (width, height))
        pixels = base.load()
        for y in range(height):
            ratio = y / max(height - 1, 1)
            if ratio < 0.55:
                t = ratio / 0.55
                color = tuple(int(top[i] * (1 - t) + mid[i] * t) for i in range(3))
            else:
                t = (ratio - 0.55) / 0.45
                color = tuple(int(mid[i] * (1 - t) + bottom[i] * t) for i in range(3))
            for x in range(width):
                pixels[x, y] = color

        layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        for _ in range(8):
            cx = rng.randint(-width // 4, width)
            cy = rng.randint(-height // 4, height)
            rx = rng.randint(width // 5, width // 2)
            ry = rng.randint(height // 6, height // 3)
            color = (
                rng.randint(255, 255),
                rng.randint(210, 245),
                rng.randint(180, 230),
                rng.randint(25, 55),
            )
            draw.ellipse([(cx - rx, cy - ry), (cx + rx, cy + ry)], fill=color)

        composed = Image.alpha_composite(base.convert("RGBA"), layer).convert("RGB")
        composed.save(output_path, format="PNG")
        logger.info("Generated local art texture background: %s", output_path)
