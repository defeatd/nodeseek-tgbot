"""Property-based tests for CrawlerService fallback logic.

**Feature: docker-playwright-improvements, Property 1: HTTP fallback to Playwright on login-required**
**Validates: Requirements 2.1**

**Feature: docker-playwright-improvements, Property 2: Cookie injection in Playwright**
**Validates: Requirements 2.2**
"""
from __future__ import annotations

import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st
from unittest.mock import AsyncMock, MagicMock
from dataclasses import dataclass

from nodeseek_bot.crawler.service import CrawlerService, FulltextDisabledState
from nodeseek_bot.crawler.errors import FetchError, ERROR_LOGIN_REQUIRED, ERROR_ANTIBOT, ERROR_TIMEOUT, ERROR_HTTP
from nodeseek_bot.storage.types import ContentResult, FetchAttempt


# ============================================================================
# Test fixtures and helpers
# ============================================================================

def make_content_result(text: str = "test content") -> ContentResult:
    """Create a minimal ContentResult for testing."""
    return ContentResult(
        content_text=text,
        content_html=f"<p>{text}</p>",
        content_hash="abc123",
        content_len=len(text),
        fetched_at="2024-01-01T00:00:00Z",
        source_confidence="FULLTEXT_HTTP",
        image_urls=[],
    )


def make_mock_http_fetcher(
    should_succeed: bool = True,
    error_type: str | None = None,
    result: ContentResult | None = None,
) -> AsyncMock:
    """Create a mock HTTP fetcher."""
    fetcher = AsyncMock()
    if should_succeed:
        fetcher.fetch.return_value = (
            result or make_content_result("http content"),
            {"http_status": 200, "duration_ms": 100},
        )
    else:
        fetcher.fetch.side_effect = FetchError(error_type or ERROR_HTTP, "test error")
    fetcher.aclose = AsyncMock()
    return fetcher


def make_mock_browser_fetcher(
    should_succeed: bool = True,
    error_type: str | None = None,
    result: ContentResult | None = None,
) -> AsyncMock:
    """Create a mock browser fetcher."""
    fetcher = AsyncMock()
    if should_succeed:
        fetcher.fetch.return_value = (
            result or make_content_result("browser content"),
            {"http_status": 200, "duration_ms": 500},
        )
    else:
        fetcher.fetch.side_effect = FetchError(error_type or ERROR_HTTP, "test error")
    fetcher.aclose = AsyncMock()
    return fetcher


# ============================================================================
# Property 1: HTTP fallback to Playwright on login-required
# ============================================================================

@settings(max_examples=100)
@given(
    url=st.sampled_from([
        "https://www.nodeseek.com/post/123",
        "https://www.nodeseek.com/post/456",
        "https://example.com/page",
    ]),
    rss_text=st.text(min_size=1, max_size=100),
)
@pytest.mark.asyncio
async def test_http_login_required_triggers_browser_fallback(url: str, rss_text: str):
    """
    **Feature: docker-playwright-improvements, Property 1: HTTP fallback to Playwright on login-required**
    **Validates: Requirements 2.1**
    
    Property: For any HTTP fetch that returns login-required, the CrawlerService
    SHALL attempt a Playwright fetch if ALLOW_BROWSER_FALLBACK is true.
    """
    # Setup: HTTP returns login-required, browser succeeds
    http_fetcher = make_mock_http_fetcher(should_succeed=False, error_type=ERROR_LOGIN_REQUIRED)
    browser_fetcher = make_mock_browser_fetcher(should_succeed=True)
    
    service = CrawlerService(
        http_fetcher=http_fetcher,
        browser_fetcher=browser_fetcher,
        stop_fulltext_on_antibot=True,
        login_backoff_seconds=300,
        allow_browser_fallback=True,  # Browser fallback enabled
    )
    
    result, attempts = await service.fetch_best_effort(url, rss_text)
    
    # Verify: HTTP was called
    http_fetcher.fetch.assert_called_once_with(url)
    
    # Verify: Browser fallback was triggered
    browser_fetcher.fetch.assert_called_once_with(url)
    
    # Verify: Result is from browser (successful)
    assert result.content_text == "browser content"
    
    # Verify: Both attempts are recorded
    assert len(attempts) == 2
    assert attempts[0].method == "HTTP"
    assert attempts[0].ok is False
    assert attempts[0].error_type == ERROR_LOGIN_REQUIRED
    assert attempts[1].method == "BROWSER"
    assert attempts[1].ok is True


@settings(max_examples=100)
@given(
    url=st.sampled_from([
        "https://www.nodeseek.com/post/123",
        "https://example.com/page",
    ]),
    rss_text=st.text(min_size=1, max_size=100),
)
@pytest.mark.asyncio
async def test_http_antibot_triggers_browser_fallback(url: str, rss_text: str):
    """
    **Feature: docker-playwright-improvements, Property 1: HTTP fallback to Playwright on login-required**
    **Validates: Requirements 2.1**
    
    Property: For any HTTP fetch that returns antibot, the CrawlerService
    SHALL attempt a Playwright fetch if ALLOW_BROWSER_FALLBACK is true.
    """
    # Setup: HTTP returns antibot, browser succeeds
    http_fetcher = make_mock_http_fetcher(should_succeed=False, error_type=ERROR_ANTIBOT)
    browser_fetcher = make_mock_browser_fetcher(should_succeed=True)
    
    service = CrawlerService(
        http_fetcher=http_fetcher,
        browser_fetcher=browser_fetcher,
        stop_fulltext_on_antibot=True,
        login_backoff_seconds=300,
        allow_browser_fallback=True,
    )
    
    result, attempts = await service.fetch_best_effort(url, rss_text)
    
    # Verify: Browser fallback was triggered
    browser_fetcher.fetch.assert_called_once_with(url)
    
    # Verify: Result is from browser
    assert result.content_text == "browser content"


@settings(max_examples=100)
@given(
    url=st.sampled_from([
        "https://www.nodeseek.com/post/123",
        "https://example.com/page",
    ]),
    rss_text=st.text(min_size=1, max_size=100),
)
@pytest.mark.asyncio
async def test_no_browser_fallback_when_disabled(url: str, rss_text: str):
    """
    **Feature: docker-playwright-improvements, Property 1: HTTP fallback to Playwright on login-required**
    **Validates: Requirements 2.1**
    
    Property: When ALLOW_BROWSER_FALLBACK is false, browser fallback SHALL NOT be attempted.
    """
    # Setup: HTTP returns login-required, browser fallback disabled
    http_fetcher = make_mock_http_fetcher(should_succeed=False, error_type=ERROR_LOGIN_REQUIRED)
    browser_fetcher = make_mock_browser_fetcher(should_succeed=True)
    
    service = CrawlerService(
        http_fetcher=http_fetcher,
        browser_fetcher=browser_fetcher,
        stop_fulltext_on_antibot=True,
        login_backoff_seconds=300,
        allow_browser_fallback=False,  # Browser fallback disabled
    )
    
    result, attempts = await service.fetch_best_effort(url, rss_text)
    
    # Verify: Browser was NOT called
    browser_fetcher.fetch.assert_not_called()
    
    # Verify: Result is RSS fallback
    assert result.content_text == rss_text
    
    # Verify: Only HTTP attempt recorded
    assert len(attempts) == 1
    assert attempts[0].method == "HTTP"


@settings(max_examples=100)
@given(
    url=st.sampled_from([
        "https://www.nodeseek.com/post/123",
        "https://example.com/page",
    ]),
    rss_text=st.text(min_size=1, max_size=100),
)
@pytest.mark.asyncio
async def test_browser_login_required_triggers_backoff(url: str, rss_text: str):
    """
    **Feature: docker-playwright-improvements, Property 1: HTTP fallback to Playwright on login-required**
    **Validates: Requirements 2.1**
    
    Property: When both HTTP and browser return login-required, fulltext SHALL be
    disabled for the backoff period.
    """
    # Setup: Both HTTP and browser return login-required
    http_fetcher = make_mock_http_fetcher(should_succeed=False, error_type=ERROR_LOGIN_REQUIRED)
    browser_fetcher = make_mock_browser_fetcher(should_succeed=False, error_type=ERROR_LOGIN_REQUIRED)
    
    service = CrawlerService(
        http_fetcher=http_fetcher,
        browser_fetcher=browser_fetcher,
        stop_fulltext_on_antibot=True,
        login_backoff_seconds=300,
        allow_browser_fallback=True,
    )
    
    result, attempts = await service.fetch_best_effort(url, rss_text)
    
    # Verify: Both fetchers were called
    http_fetcher.fetch.assert_called_once()
    browser_fetcher.fetch.assert_called_once()
    
    # Verify: Fulltext is now disabled
    assert service.fulltext_disabled() is True
    
    # Verify: Result is RSS fallback
    assert result.content_text == rss_text


# ============================================================================
# Unit tests for FulltextDisabledState
# ============================================================================

def test_fulltext_disabled_state_initial():
    """Test initial state is enabled."""
    state = FulltextDisabledState()
    assert state.is_disabled() is False


def test_fulltext_disabled_state_disable_forever():
    """Test disable_forever works."""
    state = FulltextDisabledState()
    state.disable_forever()
    assert state.is_disabled() is True


def test_fulltext_disabled_state_enable():
    """Test enable works after disable."""
    state = FulltextDisabledState()
    state.disable_forever()
    state.enable()
    assert state.is_disabled() is False


# ============================================================================
# Property 2: Cookie injection in Playwright
# ============================================================================

@settings(max_examples=100)
@given(
    cookie_value=st.text(
        alphabet=st.characters(whitelist_categories=("L", "N"), blacklist_characters="\r\n"),
        min_size=1,
        max_size=50,
    ).map(lambda s: f"session={s}"),
)
def test_playwright_fetcher_stores_cookie(cookie_value: str):
    """
    **Feature: docker-playwright-improvements, Property 2: Cookie injection in Playwright**
    **Validates: Requirements 2.2**
    
    Property: For any valid Cookie string, the PlaywrightPostFetcher SHALL store
    the Cookie header for injection into page requests.
    """
    from nodeseek_bot.crawler.browser_fetcher import PlaywrightPostFetcher
    from nodeseek_bot.ratelimit import MinIntervalLimiter
    
    limiter = MinIntervalLimiter(min_interval_seconds=0, jitter_seconds=0)
    
    fetcher = PlaywrightPostFetcher(
        limiter=limiter,
        cookie_header=cookie_value,
        headless=True,
        nav_timeout_seconds=30,
    )
    
    # Verify: Cookie header is stored
    assert fetcher._cookie_header == cookie_value


@settings(max_examples=100)
@given(
    url=st.sampled_from([
        "https://www.nodeseek.com/post/123",
        "https://example.com/page",
    ]),
)
def test_validate_url_scheme_accepts_valid_schemes(url: str):
    """
    **Feature: docker-playwright-improvements, Property 2: Cookie injection in Playwright**
    **Validates: Requirements 2.2**
    
    Property: For any URL with http or https scheme, validate_url_scheme SHALL return True.
    """
    from nodeseek_bot.crawler.browser_fetcher import validate_url_scheme
    
    assert validate_url_scheme(url) is True


@settings(max_examples=100)
@given(
    scheme=st.sampled_from(["file", "ftp", "javascript", "data"]),
    path=st.text(min_size=1, max_size=20, alphabet="abcdefghijklmnopqrstuvwxyz"),
)
def test_validate_url_scheme_rejects_invalid_schemes(scheme: str, path: str):
    """
    **Feature: docker-playwright-improvements, Property 2: Cookie injection in Playwright**
    **Validates: Requirements 2.2**
    
    Property: For any URL with non-http/https scheme, validate_url_scheme SHALL return False.
    """
    from nodeseek_bot.crawler.browser_fetcher import validate_url_scheme
    
    url = f"{scheme}://{path}"
    assert validate_url_scheme(url) is False


@pytest.mark.asyncio
async def test_playwright_fetcher_injects_cookie_header():
    """
    **Feature: docker-playwright-improvements, Property 2: Cookie injection in Playwright**
    **Validates: Requirements 2.2**
    
    Unit test: Verify that PlaywrightPostFetcher calls set_extra_http_headers with Cookie.
    This test mocks the Playwright browser to verify the Cookie injection behavior.
    """
    from unittest.mock import AsyncMock, MagicMock, patch
    from nodeseek_bot.crawler.browser_fetcher import PlaywrightPostFetcher
    from nodeseek_bot.ratelimit import MinIntervalLimiter
    
    cookie_value = "session=abc123; user=test"
    limiter = MinIntervalLimiter(min_interval_seconds=0, jitter_seconds=0)
    
    fetcher = PlaywrightPostFetcher(
        limiter=limiter,
        cookie_header=cookie_value,
        headless=True,
        nav_timeout_seconds=30,
    )
    
    # Create mock page
    mock_page = AsyncMock()
    mock_page.content.return_value = "<html><body><p>Test content</p></body></html>"
    
    # Create mock context that returns the mock page
    mock_context = AsyncMock()
    mock_context.new_page.return_value = mock_page
    
    # Create mock browser that returns the mock context
    mock_browser = AsyncMock()
    mock_browser.new_context.return_value = mock_context
    
    # Inject mock browser
    fetcher._browser = mock_browser
    
    # Call fetch
    try:
        await fetcher.fetch("https://example.com/test")
    except Exception:
        pass  # We don't care about the result, just the Cookie injection
    
    # Verify: set_extra_http_headers was called with Cookie
    mock_page.set_extra_http_headers.assert_called_once_with({"Cookie": cookie_value})


@pytest.mark.asyncio
async def test_playwright_fetcher_skips_empty_cookie():
    """
    **Feature: docker-playwright-improvements, Property 2: Cookie injection in Playwright**
    **Validates: Requirements 2.2**
    
    Unit test: Verify that PlaywrightPostFetcher does not inject empty Cookie header.
    """
    from unittest.mock import AsyncMock, MagicMock, patch
    from nodeseek_bot.crawler.browser_fetcher import PlaywrightPostFetcher
    from nodeseek_bot.ratelimit import MinIntervalLimiter
    
    limiter = MinIntervalLimiter(min_interval_seconds=0, jitter_seconds=0)
    
    fetcher = PlaywrightPostFetcher(
        limiter=limiter,
        cookie_header="",  # Empty cookie
        headless=True,
        nav_timeout_seconds=30,
    )
    
    # Create mock page
    mock_page = AsyncMock()
    mock_page.content.return_value = "<html><body><p>Test content</p></body></html>"
    
    # Create mock context that returns the mock page
    mock_context = AsyncMock()
    mock_context.new_page.return_value = mock_page
    
    # Create mock browser that returns the mock context
    mock_browser = AsyncMock()
    mock_browser.new_context.return_value = mock_context
    
    # Inject mock browser
    fetcher._browser = mock_browser
    
    # Call fetch
    try:
        await fetcher.fetch("https://example.com/test")
    except Exception:
        pass  # We don't care about the result
    
    # Verify: set_extra_http_headers was NOT called (empty cookie)
    mock_page.set_extra_http_headers.assert_not_called()
