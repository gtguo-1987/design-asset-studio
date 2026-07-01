"""一句话海报需求解析 — 规则 + 可选 MaaS LLM"""

from __future__ import annotations

import json
import logging
import re

from src.core.schemas import PosterFormat, PosterGenerateRequest, PosterMeta, PosterType
from src.design.poster_templates import (
    ART_STYLE_KEYWORDS,
    FORMAT_SIZES,
    TYPE_BADGES,
    build_style_prompt,
)

logger = logging.getLogger(__name__)

POSTER_TYPE_RULES: list[tuple[PosterType, list[str]]] = [
    (PosterType.ENROLLMENT, ["招生", "报名", "入学", "开班", "纳新"]),
    (PosterType.COURSE, ["课程", "体验课", "试听课", "集训", "特训"]),
    (PosterType.EVENT, ["展览", "画展", "活动", "比赛", "汇演", "考级", "演出"]),
    (PosterType.PROMOTION, ["优惠", "折扣", "限时", "特价", "早鸟", "暑期", "寒假", "团购"]),
    (PosterType.BRAND, ["品牌", "介绍", "宣传页", "关于我们"]),
]

PHONE_RE = re.compile(r"1[3-9]\d{9}")
WECHAT_RE = re.compile(r"(?:微信|wx|WeChat)[:：\s]*([A-Za-z0-9_-]{4,20})", re.I)
PRICE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*元")
DATE_RE = re.compile(
    r"(\d{1,2}\s*月\s*\d{1,2}\s*日|\d{4}[-/年]\d{1,2}[-/月]\d{1,2}日?)"
)


class PosterParser:
    def parse(self, request: PosterGenerateRequest) -> tuple[PosterMeta, str]:
        """返回 (poster_meta, size)。"""
        from src.core.config import settings

        prompt = request.prompt.strip()
        use_llm = settings.poster_parse_mode == "llm" or (
            settings.poster_parse_mode == "auto" and bool(settings.llm_api_key)
        )
        llm_result = self._try_llm_parse(prompt) if use_llm else None
        if llm_result:
            meta = self._meta_from_dict(llm_result, prompt, request)
        else:
            meta = self._rule_parse(prompt, request)

        size = request.size or FORMAT_SIZES[request.format]
        return meta, size

    def to_design_fields(self, meta: PosterMeta, size: str) -> dict:
        from src.core.schemas import DesignGenerateRequest, LicenseType

        return DesignGenerateRequest(
            title=meta.title,
            subtitle=meta.subtitle,
            size=size,
            style_prompt=meta.style_prompt,
            theme_id="auto",
            license=LicenseType.COMMERCIAL,
            poster=meta,
        ).model_dump()

    def _try_llm_parse(self, prompt: str) -> dict | None:
        try:
            from src.core.config import settings
            from src.core.maas_client import MaasClient

            if not settings.llm_api_key or settings.poster_parse_mode == "rule":
                return None
            client = MaasClient()
            if not client.enabled:
                return None
            return client.parse_poster_prompt(prompt)
        except Exception as e:
            logger.debug("LLM poster parse fallback to rules: %s", e)
            return None

    def _rule_parse(self, prompt: str, request: PosterGenerateRequest) -> PosterMeta:
        poster_type = request.poster_type or self._detect_type(prompt)
        art_kw = [ART_STYLE_KEYWORDS[k] for k in ART_STYLE_KEYWORDS if k in prompt]
        phone = PHONE_RE.search(prompt)
        wechat = WECHAT_RE.search(prompt)
        contact = phone.group() if phone else (f"微信 {wechat.group(1)}" if wechat else None)

        price = PRICE_RE.search(prompt)
        date = DATE_RE.search(prompt)
        highlights: list[str] = []
        if price:
            highlights.append(f"{price.group()}特惠")
        if date:
            highlights.append(date.group().replace(" ", ""))

        title, subtitle = self._extract_title_subtitle(prompt, poster_type)
        badge = TYPE_BADGES.get(poster_type, "艺术培训")
        cta = "立即咨询" if poster_type == PosterType.ENROLLMENT else "了解详情"
        if "免费" in prompt:
            cta = "免费预约"
        if "体验" in prompt:
            cta = "预约体验"

        institution = request.institution
        style_prompt = build_style_prompt(poster_type, art_kw, prompt[:60])

        return PosterMeta(
            poster_type=poster_type,
            format=request.format,
            badge=badge,
            title=title,
            subtitle=subtitle,
            contact=contact,
            cta=cta,
            institution=institution,
            highlights=highlights[:4],
            style_prompt=style_prompt,
            original_prompt=prompt,
        )

    def _meta_from_dict(self, data: dict, prompt: str, request: PosterGenerateRequest) -> PosterMeta:
        poster_type_str = data.get("poster_type", "enrollment")
        try:
            poster_type = PosterType(poster_type_str)
        except ValueError:
            poster_type = PosterType.ENROLLMENT

        art_kw = [ART_STYLE_KEYWORDS[k] for k in ART_STYLE_KEYWORDS if k in prompt]
        style_prompt = data.get("style_prompt") or build_style_prompt(poster_type, art_kw, prompt[:60])

        return PosterMeta(
            poster_type=poster_type,
            format=request.format,
            badge=data.get("badge") or TYPE_BADGES.get(poster_type, "艺术培训"),
            title=data.get("title") or "艺术培训宣传",
            subtitle=data.get("subtitle"),
            contact=data.get("contact"),
            cta=data.get("cta") or "立即咨询",
            institution=data.get("institution") or request.institution,
            highlights=data.get("highlights") or [],
            style_prompt=style_prompt,
            original_prompt=prompt,
        )

    def _detect_type(self, prompt: str) -> PosterType:
        for ptype, keywords in POSTER_TYPE_RULES:
            if any(kw in prompt for kw in keywords):
                return ptype
        if "广告" in prompt:
            return PosterType.PROMOTION
        if "宣传" in prompt:
            return PosterType.BRAND
        return PosterType.ENROLLMENT

    def _extract_title_subtitle(self, prompt: str, poster_type: PosterType) -> tuple[str, str | None]:
        text = prompt
        text = PHONE_RE.sub("", text)
        text = WECHAT_RE.sub("", text)
        text = re.sub(r"[，,。；;！!？?]", "，", text)
        parts = [p.strip() for p in text.split("，") if p.strip()]

        if not parts:
            return "艺术培训宣传", None

        title = parts[0]
        if len(title) > 18:
            title = title[:18]

        subtitle_parts = []
        for part in parts[1:3]:
            if len(part) <= 24 and not PRICE_RE.fullmatch(part):
                subtitle_parts.append(part)
        subtitle = " · ".join(subtitle_parts) if subtitle_parts else None

        if poster_type == PosterType.ENROLLMENT and "招生" not in title:
            title = title if "班" in title or "营" in title else f"{title}招生"

        return title, subtitle
