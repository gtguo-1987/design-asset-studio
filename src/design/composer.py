"""设计图合成 — 背景 + 主题色 + 字体排版（含艺术培训海报模板）"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from src.design.fonts_util import load_cjk_font
from src.core.config import settings
from src.core.schemas import AssetRecord, DesignGenerateRequest, PosterMeta
from src.storage.backend import get_storage_backend

logger = logging.getLogger(__name__)


def _hex_to_rgb(value: str, default: tuple[int, int, int] = (255, 255, 255)) -> tuple[int, int, int]:
    value = (value or "").strip().lstrip("#")
    if len(value) == 6:
        try:
            return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
        except ValueError:
            pass
    return default


class DesignComposer:
    """将检索到的素材合成为一张设计图。"""

    def compose(
        self,
        request: DesignGenerateRequest,
        background: AssetRecord | None,
        theme: AssetRecord | None,
        fonts: list[AssetRecord],
        task_id: str,
        background_path: Path | None = None,
    ) -> dict[str, Any]:
        output_dir = settings.design_output_dir / task_id
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"design.{request.size.replace('x', '_')}.png"

        self._render_design(output_path, request, background, theme, fonts, background_path)

        used_assets: list[str] = []
        if background:
            used_assets.append(background.id)
        if theme:
            used_assets.append(theme.id)
        used_assets.extend(f.id for f in fonts)

        storage = get_storage_backend()
        preview_url, download_url = storage.get_urls(output_path)

        return {
            "path": str(output_path),
            "preview_url": preview_url,
            "download_url": download_url,
            "used_assets": used_assets,
            **({"poster": request.poster.model_dump()} if request.poster else {}),
        }

    def _render_design(
        self,
        output_path: Path,
        request: DesignGenerateRequest,
        background: AssetRecord | None,
        theme: AssetRecord | None,
        fonts: list[AssetRecord],
        background_path: Path | None,
    ) -> None:
        try:
            from PIL import Image, ImageDraw, ImageFont, ImageOps
        except ImportError:
            self._write_minimal_png(output_path)
            return

        w, h = (int(x) for x in request.size.split("x"))
        theme_meta = theme.metadata if theme else {}
        colors = theme_meta.get("colors", {})

        bg_color = _hex_to_rgb(colors.get("background", "#121218"))
        primary = _hex_to_rgb(colors.get("primary", "#00e5cc"))
        secondary = _hex_to_rgb(colors.get("secondary", "#7c5cff"))
        text_color = _hex_to_rgb(colors.get("text", "#ffffff"))

        if request.poster and not theme:
            primary = (255, 107, 53)
            secondary = (255, 209, 102)

        img = self._load_background(w, h, background, background_path, bg_color, Image, ImageOps)

        if request.poster:
            self._render_poster_layout(
                img, request, request.poster, fonts, primary, secondary, text_color, ImageDraw, ImageFont
            )
        else:
            overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            overlay_draw = ImageDraw.Draw(overlay)
            overlay_draw.rectangle([(0, int(h * 0.55)), (w, h)], fill=(0, 0, 0, 140))
            overlay_draw.rectangle([(0, 0), (w, int(h * 0.18))], fill=(0, 0, 0, 80))
            img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
            draw = ImageDraw.Draw(img)

            title_font = self._load_font(fonts, role="heading", size=max(48, w // 14), ImageFont=ImageFont)
            subtitle_font = self._load_font(fonts, role="body", size=max(28, w // 24), ImageFont=ImageFont)
            watermark_font = self._load_font(fonts, role="body", size=max(18, w // 40), ImageFont=ImageFont)

            margin_x = max(40, w // 20)
            title_y = int(h * 0.62)
            self._draw_wrapped_text(
                draw, request.title, title_font, primary, margin_x, title_y, w - margin_x * 2, 8
            )

            if request.subtitle:
                subtitle_y = title_y + self._text_block_height(draw, request.title, title_font, w - margin_x * 2) + 24
                self._draw_wrapped_text(
                    draw, request.subtitle, subtitle_font, text_color, margin_x, subtitle_y, w - margin_x * 2, 6
                )

            accent_w = max(80, w // 8)
            draw.rectangle([(margin_x, title_y - 20), (margin_x + accent_w, title_y - 12)], fill=secondary)

            if request.style_prompt:
                draw.text((margin_x, h - max(60, h // 16)), request.style_prompt[:80], font=watermark_font, fill=(160, 160, 170))

            if theme and theme_meta.get("name"):
                draw.text((w - margin_x, h - max(60, h // 16)), theme_meta["name"], font=watermark_font, fill=secondary, anchor="ra")

        img.save(output_path, format="PNG")

    def _render_poster_layout(
        self,
        img: Any,
        request: DesignGenerateRequest,
        poster: PosterMeta,
        fonts: list[AssetRecord],
        primary: tuple[int, int, int],
        secondary: tuple[int, int, int],
        text_color: tuple[int, int, int],
        ImageDraw: Any,
        ImageFont: Any,
    ) -> None:
        w, h = img.size
        overlay = ImageDraw.Draw(img, "RGBA")
        overlay.rectangle([(0, 0), (w, h)], fill=(0, 0, 0, 60))
        overlay.rectangle([(0, int(h * 0.5)), (w, h)], fill=(0, 0, 0, 120))

        draw = ImageDraw.Draw(img)
        margin_x = max(48, w // 16)
        badge_font = self._load_font(fonts, "heading", max(22, w // 38), ImageFont)
        title_font = self._load_font(fonts, "heading", max(52, w // 12), ImageFont)
        subtitle_font = self._load_font(fonts, "body", max(30, w // 28), ImageFont)
        small_font = self._load_font(fonts, "body", max(20, w // 42), ImageFont)
        cta_font = self._load_font(fonts, "heading", max(24, w // 36), ImageFont)

        cursor_y = max(60, h // 14)
        if poster.badge:
            bbox = draw.textbbox((0, 0), poster.badge, font=badge_font)
            bw, bh = bbox[2] - bbox[0] + 32, bbox[3] - bbox[1] + 16
            draw.rounded_rectangle([(margin_x, cursor_y), (margin_x + bw, cursor_y + bh)], radius=8, fill=primary)
            draw.text((margin_x + 16, cursor_y + 6), poster.badge, font=badge_font, fill=(255, 255, 255))
            cursor_y += bh + 20

        if poster.institution:
            draw.text((margin_x, cursor_y), poster.institution, font=subtitle_font, fill=secondary)

        title_y = int(h * 0.52) if h > w else int(h * 0.38)
        if poster.highlights:
            chip_x = margin_x
            chip_y = title_y - 56
            for item in poster.highlights[:4]:
                bbox = draw.textbbox((0, 0), item, font=small_font)
                cw = bbox[2] - bbox[0] + 24
                draw.rounded_rectangle([(chip_x, chip_y), (chip_x + cw, chip_y + 34)], radius=16, outline=secondary, width=2)
                draw.text((chip_x + 12, chip_y + 6), item, font=small_font, fill=text_color)
                chip_x += cw + 12

        accent_w = max(80, w // 7)
        draw.rectangle([(margin_x, title_y - 16), (margin_x + accent_w, title_y - 8)], fill=secondary)
        self._draw_wrapped_text(draw, request.title, title_font, text_color, margin_x, title_y, w - margin_x * 2, 10)

        if request.subtitle:
            sub_y = title_y + self._text_block_height(draw, request.title, title_font, w - margin_x * 2) + 20
            self._draw_wrapped_text(draw, request.subtitle, subtitle_font, (230, 230, 235), margin_x, sub_y, w - margin_x * 2, 8)

        bar_h = max(72, h // 12)
        bar_y = h - bar_h
        draw.rectangle([(0, bar_y), (w, h)], fill=(10, 10, 14))
        if poster.contact:
            draw.text((margin_x, bar_y + bar_h // 2 - 10), poster.contact, font=small_font, fill=text_color)

        if poster.cta:
            bbox = draw.textbbox((0, 0), poster.cta, font=cta_font)
            btn_w = bbox[2] - bbox[0] + 48
            btn_h = max(44, bar_h - 20)
            btn_x = w - margin_x - btn_w
            btn_y = bar_y + (bar_h - btn_h) // 2
            draw.rounded_rectangle([(btn_x, btn_y), (btn_x + btn_w, btn_y + btn_h)], radius=10, fill=primary)
            draw.text((btn_x + 24, btn_y + (btn_h - (bbox[3] - bbox[1])) // 2), poster.cta, font=cta_font, fill=(255, 255, 255))

    def _load_background(
        self,
        w: int,
        h: int,
        background: AssetRecord | None,
        background_path: Path | None,
        bg_color: tuple[int, int, int],
        Image: Any,
        ImageOps: Any,
    ) -> Any:
        candidates: list[Path] = []
        if background_path and background_path.exists():
            candidates.append(background_path)
        if background:
            candidates.append(settings.assets_library_root / background.path.replace("/", "\\"))

        for path in candidates:
            if path.exists():
                try:
                    bg = Image.open(path).convert("RGB")
                    return ImageOps.fit(bg, (w, h), method=Image.Resampling.LANCZOS)
                except Exception as e:
                    logger.warning("Failed to load background %s: %s", path, e)

        return Image.new("RGB", (w, h), color=bg_color)

    def _load_font(
        self,
        fonts: list[AssetRecord],
        role: str,
        size: int,
        ImageFont: Any,
    ) -> Any:
        for font in fonts:
            path = settings.assets_library_root / font.path.replace("/", "\\")
            if path.exists():
                try:
                    loaded = ImageFont.truetype(str(path), size=size)
                    if self._font_renders_cjk(loaded, ImageFont):
                        return loaded
                except Exception as e:
                    logger.debug("Font load failed %s: %s", path, e)

        try:
            return load_cjk_font(size, ImageFont, bold=(role == "heading"))
        except RuntimeError as e:
            logger.error("%s", e)
            raise

    @staticmethod
    def _font_renders_cjk(font: Any, ImageFont: Any) -> bool:
        try:
            bbox = font.getbbox("艺")
            return bbox is not None and (bbox[2] - bbox[0]) > 4
        except Exception:
            return False

    def _wrap_lines(self, draw: Any, text: str, font: Any, max_width: int) -> list[str]:
        if not text:
            return []
        if re.search(r"[\u4e00-\u9fff]", text):
            return self._wrap_lines_cjk(draw, text, font, max_width)

        words = text.split()
        if not words:
            return [text]

        lines: list[str] = []
        current = words[0]
        for word in words[1:]:
            trial = f"{current} {word}"
            bbox = draw.textbbox((0, 0), trial, font=font)
            if bbox[2] - bbox[0] <= max_width:
                current = trial
            else:
                lines.append(current)
                current = word
        lines.append(current)
        return lines

    def _wrap_lines_cjk(self, draw: Any, text: str, font: Any, max_width: int) -> list[str]:
        lines: list[str] = []
        current = ""
        for ch in text:
            trial = current + ch
            bbox = draw.textbbox((0, 0), trial, font=font)
            if bbox[2] - bbox[0] <= max_width:
                current = trial
            else:
                if current:
                    lines.append(current)
                current = ch
        if current:
            lines.append(current)
        return lines

    def _text_block_height(self, draw: Any, text: str, font: Any, max_width: int) -> int:
        lines = self._wrap_lines(draw, text, font, max_width)
        if not lines:
            return 0
        bbox = draw.textbbox((0, 0), "Ay", font=font)
        line_h = bbox[3] - bbox[1]
        return len(lines) * (line_h + 8)

    def _draw_wrapped_text(
        self,
        draw: Any,
        text: str,
        font: Any,
        color: tuple[int, int, int],
        x: int,
        y: int,
        max_width: int,
        line_spacing: int,
    ) -> None:
        lines = self._wrap_lines(draw, text, font, max_width)
        cursor_y = y
        for line in lines:
            draw.text((x, cursor_y), line, font=font, fill=color)
            bbox = draw.textbbox((x, cursor_y), line, font=font)
            cursor_y += (bbox[3] - bbox[1]) + line_spacing

    def _write_minimal_png(self, path: Path) -> None:
        path.write_bytes(
            bytes.fromhex(
                "89504e470d0a1a0a0000000d494844520000000100000001080600"
                "00001f15c4890000000a49444154789c630001000005000100"
                "0d0a2db40000000049454e44ae426082"
            )
        )
        logger.warning("Pillow not installed — wrote minimal placeholder PNG")
