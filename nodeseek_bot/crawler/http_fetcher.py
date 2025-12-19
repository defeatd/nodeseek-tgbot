from __future__ import annotations

import logging
import time

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential_jitter, retry_if_exception_type

from nodeseek_bot.crawler.common import process_html, build_content_result
from nodeseek_bot.crawler.errors import (
    FetchError,
    ERROR_ANTIBOT,
    ERROR_HTTP,
    ERROR_LOGIN_REQUIRED,
    ERROR_TIMEOUT,
    ERROR_UNKNOWN,
)
from nodeseek_bot.ratelimit import MinIntervalLimiter
from nodeseek_bot.storage.db import CONF_FULLTEXT_HTTP
from nodeseek_bot.utils import redact_cookies


logger = logging.getLogger(__name__)


def _redact_detail(detail: str) -> str:
    """Redact sensitive information from error details."""
    detail = detail.strip()
    # Redact any cookie values that might be in the error message
    detail = redact_cookies(detail)
    if len(detail) > 240:
        detail = detail[:240] + "…"
    return detail


class HttpPostFetcher:
    def __init__(
        self,
        limiter: MinIntervalLimiter,
        cookie_header: str,
        timeout_seconds: int,
        max_retries: int,
        user_agent: str,
    ) -> None:
        self._limiter = limiter
        self._cookie_header = cookie_header
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._user_agent = user_agent

        self._client = httpx.AsyncClient(
            follow_redirects=True,
            timeout=httpx.Timeout(timeout_seconds),
            headers={
                "User-Agent": user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                "Accept-Encoding": "gzip, deflate, br",
                "Cache-Control": "no-cache",
                "Pragma": "no-cache",
                "Sec-Ch-Ua": '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
                "Sec-Ch-Ua-Mobile": "?0",
                "Sec-Ch-Ua-Platform": '"Windows"',
                "Sec-Fetch-Dest": "document",
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Site": "none",
                "Sec-Fetch-User": "?1",
                "Upgrade-Insecure-Requests": "1",
                "Cookie": cookie_header,
            },
            http2=True,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    @retry(
        retry=retry_if_exception_type((httpx.TransportError, httpx.ReadTimeout)),
        stop=stop_after_attempt(3),
        wait=wait_exponential_jitter(initial=1, max=10),
        reraise=True,
    )
    async def _get(self, url: str) -> httpx.Response:
        return await self._client.get(url)

    async def fetch(self, url: str) -> tuple[ContentResult, dict]:
        await self._limiter.acquire()
        started = time.perf_counter()
        method_meta: dict = {"method": "HTTP", "http_status": None}

        try:
            resp = await self._get(url)
            method_meta["http_status"] = resp.status_code
        except httpx.ReadTimeout as e:
            raise FetchError(ERROR_TIMEOUT, _redact_detail(str(e))) from e
        except httpx.TransportError as e:
            raise FetchError(ERROR_HTTP, _redact_detail(str(e))) from e
        except Exception as e:  # pragma: no cover
            raise FetchError(ERROR_UNKNOWN, _redact_detail(str(e))) from e

        if resp.status_code == 429:
            raise FetchError(ERROR_HTTP, "429 too many requests")
        if resp.status_code >= 500:
            raise FetchError(ERROR_HTTP, f"{resp.status_code} server error")
        if resp.status_code >= 400:
            raise FetchError(ERROR_HTTP, f"{resp.status_code} client error")

        html = resp.text

        # Use shared HTML processing logic
        processed = process_html(html, base_url=url)

        if processed.is_antibot:
            raise FetchError(ERROR_ANTIBOT, "antibot/challenge detected")

        if processed.is_login_required:
            raise FetchError(ERROR_LOGIN_REQUIRED, "login required")

        duration_ms = int((time.perf_counter() - started) * 1000)
        method_meta["duration_ms"] = duration_ms

        result = build_content_result(processed, source_confidence=CONF_FULLTEXT_HTTP)
        return result, method_meta
