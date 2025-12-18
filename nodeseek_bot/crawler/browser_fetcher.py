from __future__ import annotations

import logging
import time
from urllib.parse import urlparse

from nodeseek_bot.crawler.common import process_html, build_content_result
from nodeseek_bot.crawler.errors import FetchError, ERROR_ANTIBOT, ERROR_LOGIN_REQUIRED, ERROR_TIMEOUT, ERROR_UNKNOWN, ERROR_HTTP
from nodeseek_bot.ratelimit import MinIntervalLimiter
from nodeseek_bot.storage.db import CONF_FULLTEXT_BROWSER
from nodeseek_bot.utils import redact_cookies


logger = logging.getLogger(__name__)


# Allowed URL schemes for browser navigation
_ALLOWED_SCHEMES = {"http", "https"}


def validate_url_scheme(url: str) -> bool:
    """Validate that URL has an allowed scheme (http or https).
    
    Returns True if the URL scheme is valid, False otherwise.
    """
    if not url:
        return False
    try:
        parsed = urlparse(url)
        return parsed.scheme.lower() in _ALLOWED_SCHEMES
    except Exception:
        return False


def _redact_detail(detail: str) -> str:
    """Redact sensitive information from error details."""
    detail = detail.strip()
    # Redact any cookie values that might be in the error message
    detail = redact_cookies(detail)
    if len(detail) > 240:
        detail = detail[:240] + "…"
    return detail


class PlaywrightPostFetcher:
    def __init__(
        self,
        limiter: MinIntervalLimiter,
        cookie_header: str,
        headless: bool,
        nav_timeout_seconds: int,
    ) -> None:
        self._limiter = limiter
        self._cookie_header = cookie_header
        self._headless = headless
        self._nav_timeout_ms = int(nav_timeout_seconds * 1000)
        self._playwright = None
        self._browser = None

    async def aclose(self) -> None:
        if self._browser is not None:
            await self._browser.close()
            self._browser = None
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None

    async def _ensure_browser(self) -> None:
        if self._browser is not None:
            return
        try:
            from playwright.async_api import async_playwright
        except Exception as e:
            raise RuntimeError(
                "Playwright not installed. Install with requirements-playwright.txt and run playwright install."
            ) from e

        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(headless=self._headless)

    async def fetch(self, url: str) -> tuple[ContentResult, dict]:
        # Validate URL scheme before proceeding
        if not validate_url_scheme(url):
            raise FetchError(ERROR_HTTP, f"Invalid URL scheme: only http and https are allowed")
        
        await self._limiter.acquire()
        await self._ensure_browser()

        started = time.perf_counter()
        method_meta: dict = {"method": "BROWSER", "http_status": None}

        page = await self._browser.new_page()
        
        # Inject Cookie header for authenticated access
        # This is set as extra HTTP headers which will be sent with all requests
        if self._cookie_header:
            await page.set_extra_http_headers({"Cookie": self._cookie_header})
            logger.debug("Cookie header injected for browser fetch")

        try:
            await page.goto(url, timeout=self._nav_timeout_ms, wait_until="domcontentloaded")
            html = await page.content()
        except Exception as e:
            await page.close()
            detail = _redact_detail(str(e))
            if "Timeout" in detail or "timeout" in detail:
                raise FetchError(ERROR_TIMEOUT, detail) from e
            raise FetchError(ERROR_UNKNOWN, detail) from e

        await page.close()

        # Use shared HTML processing logic
        processed = process_html(html, base_url=url)

        if processed.is_antibot:
            raise FetchError(ERROR_ANTIBOT, "antibot/challenge detected")
        if processed.is_login_required:
            raise FetchError(ERROR_LOGIN_REQUIRED, "login required")

        result = build_content_result(processed, source_confidence=CONF_FULLTEXT_BROWSER)

        method_meta["duration_ms"] = int((time.perf_counter() - started) * 1000)
        return result, method_meta
