from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Dict, Optional

import aiohttp
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from core.logger import get_logger
from core.settings import get_settings

log = get_logger(__name__)
settings = get_settings()


@dataclass(slots=True)
class PromptResult:
    prompt: str
    metadata: Dict[str, Any]


@dataclass(slots=True)
class GenerationResult:
    task_id: str
    status: str
    image_url: Optional[str] = None


class RouterAIClient:
    def __init__(self) -> None:
        self.base_url = settings.routerai_base_url
        self.api_key = settings.routerai_api_key.get_secret_value()
        self.timeout = aiohttp.ClientTimeout(total=settings.routerai_timeout_seconds)
        self.session: Optional[aiohttp.ClientSession] = None

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(timeout=self.timeout)
        return self.session

    async def close(self) -> None:
        if self.session and not self.session.closed:
            await self.session.close()

    async def _request(self, method: str, path: str, **kwargs) -> Any:
        headers = kwargs.pop("headers", {})
        headers["Authorization"] = f"Bearer {self.api_key}"
        session = await self._ensure_session()

        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(settings.routerai.retries),
            wait=wait_exponential(multiplier=settings.routerai.backoff_factor, min=settings.routerai.backoff_factor),
            retry=retry_if_exception_type(Exception),
            reraise=True,
        ):
            with attempt:
                try:
                    async with session.request(method, f"{self.base_url}{path}", headers=headers, **kwargs) as resp:
                        resp.raise_for_status()
                        return await resp.json()
                except Exception as exc:  # noqa: PERF203
                    log.warning(
                        "routerai_retry",
                        path=path,
                        method=method,
                        attempt=attempt.retry_state.attempt_number,
                        wait=attempt.retry_state.next_action.sleep if attempt.retry_state.next_action else None,
                        exc_info=exc,
                    )
                    raise

    async def build_prompt(self, idea: str) -> PromptResult:
        payload = {"model": "google/gemini-pro-1.5", "input": idea}
        data = await self._request("POST", "/gemini/prompt", json=payload)
        return PromptResult(prompt=data["prompt"], metadata=data.get("metadata", {}))

    async def start_flux_task(self, prompt: str, master_photo_url: str, strength: float = 0.75) -> GenerationResult:
        payload = {
            "model": "flux-1-dev",
            "prompt": prompt,
            "input_image": master_photo_url,
            "strength": strength,
        }
        data = await self._request("POST", "/flux/tasks", json=payload)
        return GenerationResult(task_id=data["task_id"], status=data["status"])

    async def poll_flux_task(self, task_id: str, *, interval: float = 2.0, timeout: float = 120.0) -> GenerationResult:
        elapsed = 0.0
        while elapsed < timeout:
            data = await self._request("GET", f"/flux/tasks/{task_id}")
            status = data["status"]
            if status in {"succeeded", "failed"}:
                return GenerationResult(task_id=task_id, status=status, image_url=data.get("image_url"))
            await asyncio.sleep(interval)
            elapsed += interval
        raise TimeoutError(f"Flux task {task_id} exceeded timeout")
