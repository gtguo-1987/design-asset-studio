"""艺术培训机构 — 海报/广告/宣传页模板预设"""

from __future__ import annotations

from src.core.schemas import PosterFormat, PosterType

FORMAT_SIZES: dict[PosterFormat, str] = {
    PosterFormat.POSTER: "1080x1920",
    PosterFormat.AD: "1080x1080",
    PosterFormat.PROMO: "1920x1080",
}

TYPE_BADGES: dict[PosterType, str] = {
    PosterType.ENROLLMENT: "火热招生",
    PosterType.COURSE: "精品课程",
    PosterType.EVENT: "精彩活动",
    PosterType.PROMOTION: "限时优惠",
    PosterType.BRAND: "品牌宣传",
}

TYPE_STYLE_HINTS: dict[PosterType, str] = {
    PosterType.ENROLLMENT: "艺术培训招生海报，温暖专业，吸引家长与学生",
    PosterType.COURSE: "艺术课程推广，清晰展示课程亮点",
    PosterType.EVENT: "艺术活动展览宣传，富有艺术气息",
    PosterType.PROMOTION: "培训机构促销广告，醒目有冲击力",
    PosterType.BRAND: "艺术培训机构品牌宣传，高端大气",
}

ART_STYLE_KEYWORDS: dict[str, str] = {
    "水彩": "水彩画风格，柔和清新",
    "水粉": "水粉画风格，色彩饱满",
    "素描": "素描风格，简约黑白灰",
    "速写": "速写风格，生动活泼",
    "书法": "书法风格，传统文化韵味",
    "国画": "国画水墨风格，典雅东方美学",
    "油画": "油画风格，厚重艺术感",
    "少儿": "少儿美术，童趣明亮",
    "儿童": "儿童艺术，活泼可爱",
    "幼儿": "幼儿美术，温馨亲子",
    "创意": "创意美术，多彩想象力",
    "陶艺": "陶艺手工，质朴温暖",
    "动漫": "动漫插画风格，年轻潮流",
    "考级": "美术考级，专业严谨",
}

QUICK_PROMPTS: list[dict[str, str]] = [
    {
        "label": "春季招生",
        "prompt": "春季少儿美术班招生海报，水彩风格，999元10课时体验，电话13800001111",
    },
    {
        "label": "暑假班",
        "prompt": "暑假创意美术集训营宣传，7月15日开班，早鸟价8折，微信咨询ArtStudio",
    },
    {
        "label": "体验课",
        "prompt": "9.9元美术体验课广告，适合4-12岁儿童，素描与色彩启蒙",
    },
    {
        "label": "画展活动",
        "prompt": "学员年度书画展览活动宣传页，6月1日开幕，免费参观",
    },
]


def build_style_prompt(poster_type: PosterType, art_keywords: list[str], extra: str = "") -> str:
    parts = [TYPE_STYLE_HINTS[poster_type], *art_keywords, extra, "艺术培训机构海报背景"]
    return "，".join(p for p in parts if p)


def build_background_prompt(style_prompt: str, original_prompt: str = "") -> str:
    """万相 / 本地兜底专用的背景生图描述（禁止出现文字）。"""
    hint = style_prompt or original_prompt or "艺术培训"
    return (
        f"艺术培训机构宣传海报背景，{hint}，"
        "水彩或手绘插画风格，温暖明亮色调，柔和光晕，"
        "画面干净有留白，适合叠加标题，无文字无字母无水印，高清摄影或插画质感"
    )


# 本地兜底用暖色系 palette，避免 hash 随机出大面积纯绿
ART_BG_PALETTES: list[tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]] = [
    ((255, 248, 240), (255, 225, 200), (255, 190, 150)),
    ((255, 250, 245), (255, 235, 210), (255, 200, 160)),
    ((248, 242, 255), (230, 215, 255), (210, 190, 240)),
    ((245, 250, 255), (220, 235, 255), (190, 210, 245)),
]
