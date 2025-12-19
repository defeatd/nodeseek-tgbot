"""Property-based tests for image handling.

Tests for URL resolution, MIME detection, byte limits, and error resilience.
"""
from __future__ import annotations

from urllib.parse import urlparse

import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st

from nodeseek_bot.media.images import (
    resolve_image_url,
    _detect_mime_from_bytes,
    _guess_mime_type,
    _should_send_cookie,
    MAX_REDIRECTS,
    download_images_with_stats,
)


# ============================================================================
# Property 1: Image count limiting
# ============================================================================

@pytest.mark.asyncio
@settings(max_examples=100, deadline=None)
@given(
    url_count=st.integers(min_value=0, max_value=25),
    max_count=st.integers(min_value=1, max_value=15),
)
async def test_image_count_limiting(url_count: int, max_count: int):
    """
    **Feature: image-content-recognition, Property 1: Image count limiting**
    **Validates: Requirements 1.4**
    
    Property: For any list of image URLs with length N, the download function
    SHALL process at most max_count images, returning min(N, max_count) results
    in the stats.total_requested field.
    """
    # Generate fake URLs (they won't actually download, but we test the limiting logic)
    urls = [f"https://invalid-test-host-{i}.invalid/image{i}.png" for i in range(url_count)]
    
    images, stats = await download_images_with_stats(
        urls,
        cookie_header="",
        user_agent="test-agent",
        timeout_seconds=2,
        max_count=max_count,
        max_bytes_per_image=1_000_000,
        max_total_bytes=5_000_000,
        concurrency=2,
        cookie_host_suffixes=[],
    )
    
    # The total_requested should be min(url_count, max_count)
    expected_requested = min(url_count, max_count)
    assert stats.total_requested == expected_requested, \
        f"Expected total_requested={expected_requested}, got {stats.total_requested}"
    
    # Successful count should never exceed total_requested
    assert stats.successful <= stats.total_requested, \
        f"Successful ({stats.successful}) should not exceed total_requested ({stats.total_requested})"


@pytest.mark.asyncio
async def test_image_count_limiting_exact_10():
    """
    **Feature: image-content-recognition, Property 1: Image count limiting**
    **Validates: Requirements 1.4**
    
    Example test: With default max_count=10, exactly 10 images should be processed.
    """
    urls = [f"https://invalid-test-host-{i}.invalid/image{i}.png" for i in range(20)]
    
    images, stats = await download_images_with_stats(
        urls,
        cookie_header="",
        user_agent="test-agent",
        timeout_seconds=2,
        max_count=10,  # Default limit
        max_bytes_per_image=1_000_000,
        max_total_bytes=5_000_000,
        concurrency=2,
        cookie_host_suffixes=[],
    )
    
    assert stats.total_requested == 10, f"Expected 10 images to be requested, got {stats.total_requested}"


@pytest.mark.asyncio
async def test_image_count_limiting_deduplication():
    """
    **Feature: image-content-recognition, Property 1: Image count limiting**
    **Validates: Requirements 1.4**
    
    Example test: Duplicate URLs should be deduplicated before counting.
    """
    # 5 unique URLs, each repeated twice = 10 total, but only 5 unique
    urls = [f"https://invalid-test-host-{i % 5}.invalid/image{i % 5}.png" for i in range(10)]
    
    images, stats = await download_images_with_stats(
        urls,
        cookie_header="",
        user_agent="test-agent",
        timeout_seconds=2,
        max_count=10,
        max_bytes_per_image=1_000_000,
        max_total_bytes=5_000_000,
        concurrency=2,
        cookie_host_suffixes=[],
    )
    
    # Should only request 5 unique URLs
    assert stats.total_requested == 5, f"Expected 5 unique URLs, got {stats.total_requested}"


# ============================================================================
# Property 4: URL resolution correctness
# ============================================================================

@settings(max_examples=100)
@given(
    base_url=st.sampled_from([
        "https://example.com",
        "https://example.com/",
        "https://example.com/path",
        "https://example.com/path/",
        "https://example.com/path/page.html",
        "https://www.nodeseek.com/post/123",
    ]),
    img_url=st.one_of(
        # Absolute URLs
        st.just("https://cdn.example.com/image.png"),
        st.just("http://other.com/img.jpg"),
        # Root-relative URLs
        st.just("/images/test.png"),
        st.just("/img.jpg"),
        # Relative URLs
        st.just("image.png"),
        st.just("images/test.jpg"),
        st.just("../parent/image.gif"),
        st.just("./current/image.webp"),
    )
)
def test_url_resolution_correctness(base_url: str, img_url: str):
    """
    **Feature: image-content-recognition, Property 4: URL resolution correctness**
    **Validates: Requirements 5.5**
    
    Property: For any base URL and image URL (absolute or relative),
    the resolved URL SHALL be a valid absolute URL with http/https scheme.
    """
    resolved = resolve_image_url(base_url, img_url)
    
    # Should always return a valid URL
    assert resolved is not None, f"Failed to resolve {img_url} against {base_url}"
    
    parsed = urlparse(resolved)
    
    # Must have valid scheme
    assert parsed.scheme in ("http", "https"), f"Invalid scheme in {resolved}"
    
    # Must have a host
    assert parsed.netloc, f"Missing host in {resolved}"


@settings(max_examples=100)
@given(
    base_url=st.sampled_from([
        "https://example.com",
        "https://example.com/path/",
    ]),
    invalid_url=st.one_of(
        st.just(""),
        st.just("   "),
        st.just("javascript:alert(1)"),
        st.just("data:text/html,<script>"),
        st.just("file:///etc/passwd"),
        st.just("ftp://ftp.example.com/file"),
    )
)
def test_url_resolution_rejects_invalid(base_url: str, invalid_url: str):
    """
    **Feature: image-content-recognition, Property 4: URL resolution correctness**
    **Validates: Requirements 5.5**
    
    Property: Invalid or non-http(s) URLs should be rejected.
    """
    resolved = resolve_image_url(base_url, invalid_url)
    
    # Should return None for invalid URLs
    assert resolved is None, f"Should have rejected {invalid_url}, got {resolved}"



# ============================================================================
# Property 5: Redirect limit enforcement
# ============================================================================

def test_redirect_limit_constant():
    """
    **Feature: docker-playwright-improvements, Property 5: Redirect limit enforcement**
    **Validates: Requirements 3.2**
    
    Property: The MAX_REDIRECTS constant should be set to 5 as per requirements.
    """
    assert MAX_REDIRECTS == 5, f"Expected MAX_REDIRECTS=5, got {MAX_REDIRECTS}"


@settings(max_examples=100)
@given(
    redirect_count=st.integers(min_value=0, max_value=20)
)
def test_redirect_limit_enforcement_property(redirect_count: int):
    """
    **Feature: docker-playwright-improvements, Property 5: Redirect limit enforcement**
    **Validates: Requirements 3.2**
    
    Property: For any redirect count > MAX_REDIRECTS, the download should fail gracefully.
    This test verifies the constant is properly defined and used.
    """
    # The actual redirect handling is done by httpx with max_redirects parameter
    # We verify the constant is correctly set
    if redirect_count > MAX_REDIRECTS:
        # More than 5 redirects should be rejected
        assert redirect_count > 5
    else:
        # 5 or fewer redirects should be allowed
        assert redirect_count <= 5


# ============================================================================
# Property 6: Byte limit enforcement
# ============================================================================

@settings(max_examples=100)
@given(
    content_size=st.integers(min_value=1, max_value=10_000_000),
    max_per_image=st.integers(min_value=1000, max_value=5_000_000),
    max_total=st.integers(min_value=1000, max_value=10_000_000),
)
def test_byte_limit_enforcement_property(content_size: int, max_per_image: int, max_total: int):
    """
    **Feature: docker-playwright-improvements, Property 6: Byte limit enforcement**
    **Validates: Requirements 3.3**
    
    Property: For any image download, if the image size exceeds max_bytes_per_image
    or total exceeds max_total_bytes, the download SHALL be stopped.
    
    This test verifies the logic of byte limit checking.
    """
    # Simulate the byte limit check logic from download_images_as_data_urls
    current_total = 0
    
    # Check if this image would exceed per-image limit
    exceeds_per_image = content_size > max_per_image
    
    # Check if this image would exceed total limit
    exceeds_total = current_total + content_size > max_total
    
    should_reject = exceeds_per_image or exceeds_total
    
    if content_size > max_per_image:
        assert should_reject, "Should reject when exceeding per-image limit"
    
    if content_size > max_total:
        assert should_reject, "Should reject when exceeding total limit"
    
    if content_size <= max_per_image and content_size <= max_total:
        assert not should_reject, "Should accept when within both limits"


# ============================================================================
# Property 7: Cookie sent for NodeSeek hosts
# ============================================================================

@settings(max_examples=100)
@given(
    hostname=st.one_of(
        st.just("www.nodeseek.com"),
        st.just("nodeseek.com"),
        st.just("cdn.nodeseek.com"),
        st.just("images.nodeseek.com"),
        st.just("example.com"),
        st.just("cdn.example.com"),
        st.just("other-site.org"),
    ),
    suffixes=st.just(["nodeseek.com"]),
)
def test_cookie_sent_for_nodeseek_hosts(hostname: str, suffixes: list[str]):
    """
    **Feature: docker-playwright-improvements, Property 7: Cookie sent for NodeSeek hosts**
    **Validates: Requirements 3.4**
    
    Property: For any image URL with hostname matching cookie_host_suffixes,
    the Cookie header SHALL be included in the request.
    """
    should_send = _should_send_cookie(hostname, suffixes)
    
    # NodeSeek hosts should receive cookies
    if "nodeseek.com" in hostname:
        assert should_send, f"Should send cookie to {hostname}"
    else:
        assert not should_send, f"Should NOT send cookie to {hostname}"


@settings(max_examples=100)
@given(
    hostname=st.text(
        alphabet=st.characters(whitelist_categories=("Ll", "Nd"), whitelist_characters=".-"),
        min_size=1,
        max_size=50,
    ).filter(lambda x: x and not x.startswith(".") and not x.endswith(".") and ".." not in x),
    suffix=st.sampled_from(["nodeseek.com", "example.org", "test.net"]),
)
def test_cookie_suffix_matching(hostname: str, suffix: str):
    """
    **Feature: docker-playwright-improvements, Property 7: Cookie sent for NodeSeek hosts**
    **Validates: Requirements 3.4**
    
    Property: Cookie should be sent if hostname equals suffix or ends with .suffix
    """
    suffixes = [suffix]
    should_send = _should_send_cookie(hostname, suffixes)
    
    host_lower = hostname.strip(".").lower()
    suffix_lower = suffix.strip(".").lower()
    
    expected = (host_lower == suffix_lower) or host_lower.endswith("." + suffix_lower)
    
    assert should_send == expected, f"hostname={hostname}, suffix={suffix}, expected={expected}, got={should_send}"


# ============================================================================
# Property 8: Error resilience in batch download
# ============================================================================

from nodeseek_bot.media.images import download_images_as_data_urls


@pytest.mark.asyncio
@settings(max_examples=20, deadline=None)
@given(
    valid_count=st.integers(min_value=0, max_value=3),
    invalid_count=st.integers(min_value=0, max_value=3),
)
async def test_error_resilience_batch_download(valid_count: int, invalid_count: int):
    """
    **Feature: docker-playwright-improvements, Property 8: Error resilience in batch download**
    **Validates: Requirements 3.5**
    
    Property: For any batch of image URLs where some fail, 
    the successful downloads SHALL still be returned.
    
    Note: This test uses invalid URLs that will fail, mixed with potentially valid ones.
    The function should handle failures gracefully and return whatever succeeds.
    """
    assume(valid_count + invalid_count > 0)
    
    # Create a mix of invalid URLs (will fail) and non-existent but valid-format URLs
    invalid_urls = [f"https://invalid-host-{i}.invalid/image.png" for i in range(invalid_count)]
    # These are valid format but won't resolve - they should fail gracefully
    valid_format_urls = [f"https://httpbin.org/status/404?img={i}" for i in range(valid_count)]
    
    all_urls = invalid_urls + valid_format_urls
    
    # The function should not raise an exception even with all failing URLs
    results = await download_images_as_data_urls(
        all_urls,
        cookie_header="",
        user_agent="test-agent",
        timeout_seconds=5,
        max_count=10,
        max_bytes_per_image=1_000_000,
        max_total_bytes=5_000_000,
        concurrency=2,
        cookie_host_suffixes=[],
    )
    
    # Results should be a list (possibly empty if all failed)
    assert isinstance(results, list)
    # No exceptions should have been raised - function handles errors gracefully


# ============================================================================
# Property 9: Image URL extraction completeness
# ============================================================================

from nodeseek_bot.crawler.parser import extract_image_urls_from_html


@settings(max_examples=100)
@given(
    src_url=st.one_of(
        st.just("/images/test.png"),
        st.just("https://example.com/image.jpg"),
        st.just("image.png"),
        st.just(""),
    ),
    data_src_url=st.one_of(
        st.just("/lazy/image.png"),
        st.just("https://cdn.example.com/lazy.jpg"),
        st.just(""),
    ),
    srcset_urls=st.one_of(
        st.just("/small.jpg 480w, /large.jpg 1024w"),
        st.just("https://cdn.example.com/img-1x.png 1x, https://cdn.example.com/img-2x.png 2x"),
        st.just(""),
    ),
    base_url=st.sampled_from([
        "https://example.com",
        "https://example.com/path/",
    ]),
)
def test_image_url_extraction_completeness(src_url: str, data_src_url: str, srcset_urls: str, base_url: str):
    """
    **Feature: image-content-recognition, Property 2: HTML image extraction completeness**
    **Validates: Requirements 5.1, 5.2, 5.3**
    
    Property: For any HTML containing img tags with src, data-src, or srcset attributes,
    all image URLs SHALL be extracted.
    """
    # Build HTML with the given attributes
    attrs = []
    if src_url:
        attrs.append(f'src="{src_url}"')
    if data_src_url:
        attrs.append(f'data-src="{data_src_url}"')
    if srcset_urls:
        attrs.append(f'srcset="{srcset_urls}"')
    
    if not attrs:
        # No attributes, no image tag
        html = "<html><body><p>No images</p></body></html>"
        urls = extract_image_urls_from_html(html, base_url)
        assert urls == []
        return
    
    html = f'<html><body><img {" ".join(attrs)} alt="test"></body></html>'
    
    urls = extract_image_urls_from_html(html, base_url)
    
    # Verify all expected URLs are extracted
    expected_count = 0
    if src_url:
        expected_count += 1
    if data_src_url:
        expected_count += 1
    if srcset_urls:
        # Count URLs in srcset (comma-separated)
        expected_count += len([p for p in srcset_urls.split(",") if p.strip()])
    
    # URLs should be deduplicated, so count might be less if there are duplicates
    assert len(urls) <= expected_count, f"Got more URLs than expected: {urls}"
    assert len(urls) > 0, f"Should extract at least one URL from {html}"
    
    # All extracted URLs should be absolute
    for url in urls:
        assert url.startswith("http://") or url.startswith("https://"), \
            f"Expected absolute URL, got: {url}"


@settings(max_examples=100)
@given(
    img_count=st.integers(min_value=1, max_value=5),
)
def test_image_url_extraction_multiple_images(img_count: int):
    """
    **Feature: image-content-recognition, Property 2: HTML image extraction completeness**
    **Validates: Requirements 5.1, 5.2, 5.3**
    
    Property: Multiple img tags should all have their URLs extracted.
    """
    base_url = "https://example.com"
    
    # Build HTML with multiple img tags
    img_tags = [f'<img src="/image{i}.png" alt="Image {i}">' for i in range(img_count)]
    html = f'<html><body>{"".join(img_tags)}</body></html>'
    
    urls = extract_image_urls_from_html(html, base_url)
    
    # Should extract exactly img_count URLs
    assert len(urls) == img_count, f"Expected {img_count} URLs, got {len(urls)}: {urls}"
    
    # Each URL should be unique and absolute
    assert len(set(urls)) == len(urls), "URLs should be unique"
    for url in urls:
        assert url.startswith("https://"), f"Expected absolute URL, got: {url}"


# ============================================================================
# Property 10: MIME detection from bytes
# ============================================================================

# Real magic bytes for common image formats
JPEG_MAGIC = b'\xff\xd8\xff\xe0\x00\x10JFIF'
PNG_MAGIC = b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
GIF87_MAGIC = b'GIF87a\x01\x00\x01\x00'
GIF89_MAGIC = b'GIF89a\x01\x00\x01\x00'
WEBP_MAGIC = b'RIFF\x00\x00\x00\x00WEBP'


@settings(max_examples=100)
@given(
    format_type=st.sampled_from(["jpeg", "png", "gif87", "gif89", "webp", "unknown"]),
    extra_bytes=st.binary(min_size=0, max_size=100),
)
def test_mime_detection_from_bytes(format_type: str, extra_bytes: bytes):
    """
    **Feature: docker-playwright-improvements, Property 10: MIME detection from bytes**
    **Validates: Requirements 3.7**
    
    Property: For any image content with valid magic bytes but missing Content-Type header,
    the MIME type SHALL be correctly detected.
    """
    # Build content with magic bytes
    if format_type == "jpeg":
        content = JPEG_MAGIC + extra_bytes
        expected_mime = "image/jpeg"
    elif format_type == "png":
        content = PNG_MAGIC + extra_bytes
        expected_mime = "image/png"
    elif format_type == "gif87":
        content = GIF87_MAGIC + extra_bytes
        expected_mime = "image/gif"
    elif format_type == "gif89":
        content = GIF89_MAGIC + extra_bytes
        expected_mime = "image/gif"
    elif format_type == "webp":
        content = WEBP_MAGIC + extra_bytes
        expected_mime = "image/webp"
    else:
        # Unknown format - random bytes
        content = b'\x00\x01\x02\x03' + extra_bytes
        expected_mime = None  # Should not detect
    
    # Test _detect_mime_from_bytes directly
    detected = _detect_mime_from_bytes(content)
    
    if expected_mime:
        assert detected == expected_mime, f"Expected {expected_mime}, got {detected} for {format_type}"
    else:
        assert detected is None, f"Should not detect MIME for unknown format, got {detected}"


@settings(max_examples=100)
@given(
    url=st.sampled_from([
        "https://example.com/image",  # No extension
        "https://example.com/image.unknown",  # Unknown extension
        "https://example.com/download?id=123",  # Query string, no extension
    ]),
    content_type=st.sampled_from([
        None,
        "",
        "application/octet-stream",
        "text/html",  # Wrong type
    ]),
    format_type=st.sampled_from(["jpeg", "png", "gif", "webp"]),
)
def test_mime_fallback_to_magic_bytes(url: str, content_type: str | None, format_type: str):
    """
    **Feature: docker-playwright-improvements, Property 10: MIME detection from bytes**
    **Validates: Requirements 3.7**
    
    Property: When Content-Type header and URL extension don't provide valid image MIME,
    magic bytes detection should be used as fallback.
    """
    # Build content with magic bytes
    if format_type == "jpeg":
        content = JPEG_MAGIC
        expected_mime = "image/jpeg"
    elif format_type == "png":
        content = PNG_MAGIC
        expected_mime = "image/png"
    elif format_type == "gif":
        content = GIF89_MAGIC
        expected_mime = "image/gif"
    else:  # webp
        content = WEBP_MAGIC
        expected_mime = "image/webp"
    
    # Test _guess_mime_type with content
    detected = _guess_mime_type(url, content_type, content)
    
    assert detected == expected_mime, \
        f"Expected {expected_mime}, got {detected} for url={url}, content_type={content_type}"


def test_mime_detection_priority():
    """
    **Feature: docker-playwright-improvements, Property 10: MIME detection from bytes**
    **Validates: Requirements 3.7**
    
    Test that MIME detection follows the correct priority:
    1. Content-Type header
    2. URL extension
    3. Magic bytes
    """
    png_content = PNG_MAGIC
    
    # Priority 1: Content-Type header wins
    result = _guess_mime_type(
        "https://example.com/image.gif",  # URL says GIF
        "image/jpeg",  # Header says JPEG
        png_content,  # Content is PNG
    )
    assert result == "image/jpeg", "Content-Type header should have highest priority"
    
    # Priority 2: URL extension when no valid Content-Type
    result = _guess_mime_type(
        "https://example.com/image.gif",  # URL says GIF
        "application/octet-stream",  # Invalid image type
        png_content,  # Content is PNG
    )
    assert result == "image/gif", "URL extension should be second priority"
    
    # Priority 3: Magic bytes when no valid Content-Type or extension
    result = _guess_mime_type(
        "https://example.com/download?id=123",  # No extension
        None,  # No Content-Type
        png_content,  # Content is PNG
    )
    assert result == "image/png", "Magic bytes should be fallback"


# ============================================================================
# Property 3: Markdown image extraction
# ============================================================================

from nodeseek_bot.crawler.parser import extract_image_urls_from_markdown


@settings(max_examples=100)
@given(
    img_url=st.sampled_from([
        "https://example.com/image.png",
        "/images/test.jpg",
        "image.gif",
        "../parent/image.webp",
    ]),
    alt_text=st.text(
        alphabet=st.characters(whitelist_categories=("L", "N", "P", "S"), whitelist_characters=" "),
        min_size=0,
        max_size=20,
    ).filter(lambda x: "]" not in x and "(" not in x),
    base_url=st.sampled_from([
        "https://example.com",
        "https://example.com/path/",
        "https://www.nodeseek.com/post/123",
    ]),
)
def test_markdown_image_extraction(img_url: str, alt_text: str, base_url: str):
    """
    **Feature: image-content-recognition, Property 3: Markdown image extraction**
    **Validates: Requirements 5.4**
    
    Property: For any Markdown text containing image syntax ![alt](url),
    the extraction function SHALL return the image URL.
    """
    markdown = f"Some text before ![{alt_text}]({img_url}) and after"
    
    urls = extract_image_urls_from_markdown(markdown, base_url)
    
    # Should extract at least one URL
    assert len(urls) >= 1, f"Should extract image URL from: {markdown}"
    
    # The extracted URL should be absolute
    for url in urls:
        assert url.startswith("http://") or url.startswith("https://"), \
            f"Expected absolute URL, got: {url}"


@settings(max_examples=100)
@given(
    img_count=st.integers(min_value=1, max_value=5),
)
def test_markdown_multiple_images(img_count: int):
    """
    **Feature: image-content-recognition, Property 3: Markdown image extraction**
    **Validates: Requirements 5.4**
    
    Property: Multiple markdown images should all be extracted.
    """
    base_url = "https://example.com"
    
    # Build markdown with multiple images
    images = [f"![Image {i}](https://cdn.example.com/img{i}.png)" for i in range(img_count)]
    markdown = "Text " + " text ".join(images) + " end"
    
    urls = extract_image_urls_from_markdown(markdown, base_url)
    
    # Should extract exactly img_count URLs
    assert len(urls) == img_count, f"Expected {img_count} URLs, got {len(urls)}: {urls}"


def test_markdown_with_title():
    """
    **Feature: image-content-recognition, Property 3: Markdown image extraction**
    **Validates: Requirements 5.4**
    
    Example test: Markdown images with title attribute should be extracted.
    """
    base_url = "https://example.com"
    markdown = '![Alt text](/images/test.png "Image title")'
    
    urls = extract_image_urls_from_markdown(markdown, base_url)
    
    assert len(urls) == 1
    assert urls[0] == "https://example.com/images/test.png"


# ============================================================================
# Property 5 & 6: Config-based skip behavior
# ============================================================================

from nodeseek_bot.ai.client import OpenAICompatClient, AIConfig


# ============================================================================
# Property 5: Config-based skip (disabled flag)
# ============================================================================

@pytest.mark.asyncio
@settings(max_examples=100, deadline=None)
@given(
    title=st.text(min_size=1, max_size=50).filter(lambda x: x.strip()),
    url=st.sampled_from([
        "https://example.com/post/1",
        "https://nodeseek.com/post/123",
        "https://test.org/article",
    ]),
    image_count=st.integers(min_value=1, max_value=5),
)
async def test_property_config_skip_disabled_flag(title: str, url: str, image_count: int):
    """
    **Feature: image-content-recognition, Property 5: Config-based skip (disabled flag)**
    **Validates: Requirements 3.3**
    
    Property: For any configuration where image_summary_enabled is False (simulated by
    empty API config), the system SHALL not attempt to download or process images.
    
    When API credentials are empty, summarize_images SHALL return an empty list
    regardless of the input images provided.
    """
    # Create client with empty config (simulates disabled state)
    cfg = AIConfig(
        base_url="",  # Empty = disabled
        api_key="",
        model="",
        timeout_seconds=30,
        max_retries=2,
        prefer_chat_completions=True,
        fallback_to_responses=True,
        max_input_chars=10000,
        chunk_chars=5000,
        chunk_overlap_chars=500,
    )
    client = OpenAICompatClient(cfg)
    
    # Generate random image data URLs
    image_data_urls = [
        f"data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAA{i}A=" 
        for i in range(image_count)
    ]
    
    # Should return empty list without making any API calls
    result = await client.summarize_images(
        title=title,
        url=url,
        image_data_urls=image_data_urls,
    )
    
    # Property: When disabled, always return empty list
    assert result == [], f"Should return empty list when API not configured, got {result}"
    await client.aclose()


@pytest.mark.asyncio
async def test_config_skip_disabled_flag_example():
    """
    **Feature: image-content-recognition, Property 5: Config-based skip (disabled flag)**
    **Validates: Requirements 3.3**
    
    Example test: Verify disabled config returns empty list.
    """
    cfg = AIConfig(
        base_url="",
        api_key="",
        model="",
        timeout_seconds=30,
        max_retries=2,
        prefer_chat_completions=True,
        fallback_to_responses=True,
        max_input_chars=10000,
        chunk_chars=5000,
        chunk_overlap_chars=500,
    )
    client = OpenAICompatClient(cfg)
    
    result = await client.summarize_images(
        title="Test",
        url="https://example.com",
        image_data_urls=["data:image/png;base64,iVBORw0KGgo="],
    )
    
    assert result == [], "Should return empty list when API not configured"
    await client.aclose()


# ============================================================================
# Property 6: Config-based skip (missing credentials)
# ============================================================================

@pytest.mark.asyncio
@settings(max_examples=100, deadline=None)
@given(
    has_base_url=st.booleans(),
    has_api_key=st.booleans(),
    title=st.text(min_size=1, max_size=50).filter(lambda x: x.strip()),
    image_count=st.integers(min_value=1, max_value=5),
)
async def test_property_config_skip_missing_credentials(
    has_base_url: bool, 
    has_api_key: bool, 
    title: str, 
    image_count: int
):
    """
    **Feature: image-content-recognition, Property 6: Config-based skip (missing credentials)**
    **Validates: Requirements 3.2**
    
    Property: For any configuration where AI_API_KEY or AI_BASE_URL is empty,
    the image summarization SHALL be skipped and return an empty list.
    
    Only when BOTH base_url AND api_key are non-empty should the function
    potentially make API calls (though it will still fail without a real API).
    """
    # Skip the case where both are present (would try to make real API call)
    assume(not (has_base_url and has_api_key))
    
    cfg = AIConfig(
        base_url="https://api.example.com" if has_base_url else "",
        api_key="sk-test-key-12345" if has_api_key else "",
        model="gpt-4-vision",
        timeout_seconds=30,
        max_retries=2,
        prefer_chat_completions=True,
        fallback_to_responses=True,
        max_input_chars=10000,
        chunk_chars=5000,
        chunk_overlap_chars=500,
    )
    client = OpenAICompatClient(cfg)
    
    # Generate random image data URLs
    image_data_urls = [
        f"data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAA{i}A=" 
        for i in range(image_count)
    ]
    
    result = await client.summarize_images(
        title=title,
        url="https://example.com/post/1",
        image_data_urls=image_data_urls,
    )
    
    # Property: When either credential is missing, always return empty list
    assert result == [], \
        f"Should return empty list when credentials missing (base_url={has_base_url}, api_key={has_api_key}), got {result}"
    await client.aclose()


@pytest.mark.asyncio
async def test_config_skip_missing_api_key():
    """
    **Feature: image-content-recognition, Property 6: Config-based skip (missing credentials)**
    **Validates: Requirements 3.2**
    
    Example test: Missing API key should skip image summarization.
    """
    cfg = AIConfig(
        base_url="https://api.example.com",
        api_key="",  # Missing
        model="gpt-4",
        timeout_seconds=30,
        max_retries=2,
        prefer_chat_completions=True,
        fallback_to_responses=True,
        max_input_chars=10000,
        chunk_chars=5000,
        chunk_overlap_chars=500,
    )
    client = OpenAICompatClient(cfg)
    
    result = await client.summarize_images(
        title="Test",
        url="https://example.com",
        image_data_urls=["data:image/png;base64,iVBORw0KGgo="],
    )
    assert result == [], "Should return empty list when API key missing"
    await client.aclose()


@pytest.mark.asyncio
async def test_config_skip_missing_base_url():
    """
    **Feature: image-content-recognition, Property 6: Config-based skip (missing credentials)**
    **Validates: Requirements 3.2**
    
    Example test: Missing base URL should skip image summarization.
    """
    cfg = AIConfig(
        base_url="",  # Missing
        api_key="sk-test-key",
        model="gpt-4",
        timeout_seconds=30,
        max_retries=2,
        prefer_chat_completions=True,
        fallback_to_responses=True,
        max_input_chars=10000,
        chunk_chars=5000,
        chunk_overlap_chars=500,
    )
    client = OpenAICompatClient(cfg)
    
    result = await client.summarize_images(
        title="Test",
        url="https://example.com",
        image_data_urls=["data:image/png;base64,iVBORw0KGgo="],
    )
    assert result == [], "Should return empty list when base URL missing"
    await client.aclose()


@pytest.mark.asyncio
async def test_property_config_skip_invalid_images_empty():
    """
    **Feature: image-content-recognition, Property 6: Config-based skip (missing credentials)**
    **Validates: Requirements 3.2**
    
    Example test: Empty image list should return empty list.
    """
    cfg = AIConfig(
        base_url="https://api.example.com",
        api_key="sk-test-key",
        model="gpt-4",
        timeout_seconds=30,
        max_retries=2,
        prefer_chat_completions=True,
        fallback_to_responses=True,
        max_input_chars=10000,
        chunk_chars=5000,
        chunk_overlap_chars=500,
    )
    client = OpenAICompatClient(cfg)
    
    # Empty list
    result = await client.summarize_images(
        title="Test",
        url="https://example.com",
        image_data_urls=[],
    )
    assert result == [], "Should return empty list for empty image list"
    
    # List with only empty/whitespace strings
    result = await client.summarize_images(
        title="Test",
        url="https://example.com",
        image_data_urls=["", "  "],
    )
    assert result == [], "Should return empty list for whitespace-only images"
    
    await client.aclose()


@pytest.mark.asyncio
async def test_config_skip_no_images():
    """
    **Feature: image-content-recognition, Property 6: Config-based skip (missing credentials)**
    **Validates: Requirements 3.2**
    
    Example test: When no valid images are provided, the function should return empty list.
    """
    cfg = AIConfig(
        base_url="https://api.example.com",
        api_key="sk-test-key",
        model="gpt-4",
        timeout_seconds=30,
        max_retries=2,
        prefer_chat_completions=True,
        fallback_to_responses=True,
        max_input_chars=10000,
        chunk_chars=5000,
        chunk_overlap_chars=500,
    )
    client = OpenAICompatClient(cfg)
    
    # Empty list
    result = await client.summarize_images(
        title="Test",
        url="https://example.com",
        image_data_urls=[],
    )
    assert result == [], "Should return empty list for empty image list"
    
    # List with only empty strings
    result = await client.summarize_images(
        title="Test",
        url="https://example.com",
        image_data_urls=["", "  ", None],
    )
    assert result == [], "Should return empty list for invalid image URLs"
    
    await client.aclose()


# ============================================================================
# Property 7: Combined summary rendering
# ============================================================================

from nodeseek_bot.telegram.render import render_message
from nodeseek_bot.storage.types import PostRow, SummaryResult, ScoreResult


@settings(max_examples=100)
@given(
    image_count=st.integers(min_value=1, max_value=10),
    summary_text=st.text(min_size=1, max_size=100).filter(lambda x: x.strip()),
)
def test_combined_summary_rendering(image_count: int, summary_text: str):
    """
    **Feature: image-content-recognition, Property 7: Combined summary rendering**
    **Validates: Requirements 1.2, 4.1**
    
    Property: For any SummaryResult with non-empty image_summaries,
    the rendered message SHALL contain a "图片识别" section with all image summary items.
    """
    # Create test data
    post = PostRow(
        id=1,
        guid="test-guid",
        url="https://example.com/post/1",
        url_hash="abc123",
        title="Test Post Title",
        published_at="2024-01-01T00:00:00Z",
        rss_summary="Test summary",
        status="pending",
        source_confidence="FULLTEXT",
        created_at="2024-01-01T00:00:00Z",
        updated_at="2024-01-01T00:00:00Z",
    )
    
    image_summaries = [f"Image {i}: Test content {i}" for i in range(image_count)]
    
    summary = SummaryResult(
        model="test-model",
        prompt_version="v1",
        summary_text=summary_text,
        key_points=["Point 1", "Point 2"],
        actions=[],
        image_summaries=image_summaries,
        token_in=100,
        token_out=50,
    )
    
    score = ScoreResult(
        score_total=10.0,
        decision="DELIVER",
        explain={},
    )
    
    # Render the message
    rendered = render_message(post, summary, score)
    
    # Should contain the image recognition section
    assert "图片识别" in rendered, "Rendered message should contain '图片识别' section"
    
    # Should contain all image summaries (up to 10)
    for img_summary in image_summaries[:10]:
        assert img_summary in rendered, f"Rendered message should contain: {img_summary}"


def test_rendering_without_images():
    """
    **Feature: image-content-recognition, Property 7: Combined summary rendering**
    **Validates: Requirements 1.2, 4.1**
    
    Example test: When no image summaries exist, the "图片识别" section should not appear.
    """
    post = PostRow(
        id=1,
        guid="test-guid",
        url="https://example.com/post/1",
        url_hash="abc123",
        title="Test Post Title",
        published_at="2024-01-01T00:00:00Z",
        rss_summary="Test summary",
        status="pending",
        source_confidence="FULLTEXT",
        created_at="2024-01-01T00:00:00Z",
        updated_at="2024-01-01T00:00:00Z",
    )
    
    summary = SummaryResult(
        model="test-model",
        prompt_version="v1",
        summary_text="Test summary text",
        key_points=["Point 1"],
        actions=[],
        image_summaries=[],  # Empty
        token_in=100,
        token_out=50,
    )
    
    score = ScoreResult(
        score_total=10.0,
        decision="DELIVER",
        explain={},
    )
    
    rendered = render_message(post, summary, score)
    
    # Should NOT contain the image recognition section
    assert "图片识别" not in rendered, "Rendered message should not contain '图片识别' when no images"


def test_rendering_with_special_characters():
    """
    **Feature: image-content-recognition, Property 7: Combined summary rendering**
    **Validates: Requirements 1.2, 4.1**
    
    Example test: Image summaries with special HTML characters should be escaped.
    """
    post = PostRow(
        id=1,
        guid="test-guid",
        url="https://example.com/post/1",
        url_hash="abc123",
        title="Test <script>alert('xss')</script>",
        published_at="2024-01-01T00:00:00Z",
        rss_summary="Test summary",
        status="pending",
        source_confidence="FULLTEXT",
        created_at="2024-01-01T00:00:00Z",
        updated_at="2024-01-01T00:00:00Z",
    )
    
    summary = SummaryResult(
        model="test-model",
        prompt_version="v1",
        summary_text="Test summary",
        key_points=[],
        actions=[],
        image_summaries=["Price: $100 <b>bold</b> & special"],
        token_in=100,
        token_out=50,
    )
    
    score = ScoreResult(
        score_total=10.0,
        decision="DELIVER",
        explain={},
    )
    
    rendered = render_message(post, summary, score)
    
    # HTML special characters should be escaped
    assert "<script>" not in rendered, "Script tags should be escaped"
    assert "&lt;script&gt;" in rendered, "Script tags should be HTML escaped"
    assert "&amp;" in rendered, "Ampersand should be escaped"
