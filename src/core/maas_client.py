"""阿里云 MaaS API 客户端 — embedding / 万相生图"""

from __future__ import annotations

import base64
import logging
import time
from pathlib import Path
from typing import Any

import httpx

from src.core.config import settings

logger = logging.getLogger(__name__)


def maas_api_root(base_url: str) -> str:
    url = base_url.rstrip("/")
    if url.endswith("/compatible-mode/v1"):
        return url[: -len("/compatible-mode/v1")]
    return url


class MaasClient:
    """统一调用 MaaS 兼容接口与 DashScope 原生接口。"""

    def __init__(self) -> None:
        self.api_key = settings.effective_api_key
        self.base_url = settings.llm_base_url.rstrip("/")
        self.root = maas_api_root(self.base_url)
        self.timeout = httpx.Timeout(120.0, connect=30.0)

    @property
    def enabled(self) -> bool:
        return bool(self.api_key and self.base_url)

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        if extra:
            headers.update(extra)
        return headers

    def embed_text(self, text: str) -> list[float]:
        payload: dict[str, Any] = {
            "model": settings.embedding_text_model,
            "input": text,
            "encoding_format": "float",
            "dimensions": settings.embedding_dimensions,
        }
        url = f"{self.base_url}/embeddings"
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, headers=self._headers(), json=payload)
            resp.raise_for_status()
            data = resp.json()
        return self._parse_openai_embedding(data)

    def embed_image_path(self, path: str) -> list[float]:
        image_path = Path(path)
        suffix = image_path.suffix.lstrip(".").lower() or "png"
        if suffix == "jpg":
            suffix = "jpeg"
        raw = base64.b64encode(image_path.read_bytes()).decode("utf-8")
        image_data = f"data:image/{suffix};base64,{raw}"

        payload: dict[str, Any] = {
            "model": settings.embedding_vision_model,
            "input": {"contents": [{"image": image_data}]},
            "parameters": {"dimension": settings.embedding_dimensions},
        }
        url = f"{self.root}/api/v1/services/embeddings/multimodal-embedding/multimodal-embedding"
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, headers=self._headers(), json=payload)
            resp.raise_for_status()
            data = resp.json()

        embeddings = data.get("output", {}).get("embeddings", [])
        for item in embeddings:
            if item.get("type") in ("image", "vl") and item.get("embedding"):
                return item["embedding"]
        if embeddings and embeddings[0].get("embedding"):
            return embeddings[0]["embedding"]
        raise ValueError("Multimodal embedding response missing vector")

    def generate_image(self, prompt: str, width: int, height: int) -> bytes:
        """万相文生图（异步任务 + 轮询）。"""
        size = self._wanx_size(width, height)
        create_url = settings.generation_api_url or (
            f"{self.root}/api/v1/services/aigc/text2image/image-synthesis"
        )
        payload = {
            "model": settings.image_generation_model,
            "input": {"prompt": prompt},
            "parameters": {"size": size, "n": 1},
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                create_url,
                headers=self._headers({"X-DashScope-Async": "enable"}),
                json=payload,
            )
            resp.raise_for_status()
            task_id = resp.json()["output"]["task_id"]
            image_url = self._poll_task(client, task_id)
            img_resp = client.get(image_url)
            img_resp.raise_for_status()
            return img_resp.content

    def _poll_task(self, client: httpx.Client, task_id: str, max_wait: int = 180) -> str:
        task_url = f"{self.root}/api/v1/tasks/{task_id}"
        deadline = time.time() + max_wait
        while time.time() < deadline:
            resp = client.get(task_url, headers=self._headers())
            resp.raise_for_status()
            output = resp.json().get("output", {})
            status = output.get("task_status")
            if status == "SUCCEEDED":
                results = output.get("results") or []
                if not results:
                    raise ValueError("Wanx task succeeded but no results")
                url = results[0].get("url")
                if not url:
                    raise ValueError("Wanx result missing image url")
                return url
            if status == "FAILED":
                raise RuntimeError(output.get("message") or "Wanx task failed")
            time.sleep(2)
        raise TimeoutError(f"Wanx task {task_id} timed out")

    def parse_poster_prompt(self, prompt: str) -> dict[str, Any] | None:
        """用 LLM 从一句话解析海报结构化字段。"""
        system = (
            "你是艺术培训机构海报设计助手。根据用户一句话，输出 JSON，字段："
            "title(主标题,≤18字), subtitle(副标题,可选), badge(角标如火热招生), "
            "contact(电话或微信), cta(行动按钮文案), institution(机构名,可选), "
            "poster_type(enrollment/course/event/promotion/brand), "
            "highlights(亮点数组,≤4项), style_prompt(用于生图的风格描述)。"
            "只输出 JSON，不要 markdown。"
        )
        payload = {
            "model": settings.poster_chat_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.3,
        }
        url = f"{self.base_url}/chat/completions"
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, headers=self._headers(), json=payload)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
        return self._extract_json(content)

    @staticmethod
    def _extract_json(text: str) -> dict[str, Any]:
        import json
        import re

        text = text.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        return json.loads(text)

    @staticmethod
    def _wanx_size(width: int, height: int) -> str:
        """万相 size 参数：宽*高；不支持的分辨率取最接近竖版/横版预设。"""
        allowed = {
            (1024, 1024): "1024*1024",
            (720, 1280): "720*1280",
            (768, 1152): "768*1152",
            (1280, 720): "1280*720",
        }
        if (width, height) in allowed:
            return allowed[(width, height)]
        if height > width:
            return "720*1280"
        if width > height:
            return "1280*720"
        return "1024*1024"

    @staticmethod
    def _parse_openai_embedding(data: dict[str, Any]) -> list[float]:
        items = data.get("data") or []
        if not items:
            raise ValueError("Embedding API returned empty data")
        return items[0]["embedding"]
