"""Shared HTML processing logic for HTTP and Browser fetchers.

This module provides common functionality to eliminate code duplication
between http_fetcher.py and browser_fetcher.py.
"""
from __future__ import annotations

from dataclasses import dataclass

from nodeseek_bot.crawler.parser import (
    detect_antibot,
    detect_login_required,
    extract_image_urls_from_html,
    extract_main_text,
)
from nodeseek_bot.storage.types import ContentResult
from nodeseek_bot.utils import collapse_ws, now_utc, sha256_hex


@dataclass
class ProcessedContent:
    """Result of processing raw HTML content."""
    text: str
    html: str
    image_urls: list[str]
    is_antibot: bool
    is_login_required: bool


def process_html(html: str, base_url: str) -> ProcessedContent:
    """Shared HTML processing logic for both HTTP and Browser fetchers.
    
    Args:
        html: Raw HTML content from the page.
        base_url: Base URL for resolving relative image URLs.
        
    Returns:
        ProcessedContent with extracted text, images, and detection flags.
    """
    is_antibot = detect_antibot(html)
    is_login_required = detect_login_required(html)
    
    text = collapse_ws(extract_main_text(html))
    image_urls = extract_image_urls_from_html(html, base_url=base_url)
    
    return ProcessedContent(
        text=text,
        html=html,
        image_urls=image_urls,
        is_antibot=is_antibot,
        is_login_required=is_login_required,
    )


def build_content_result(
    processed: ProcessedContent,
    source_confidence: str,
) -> ContentResult:
    """Build ContentResult from processed HTML.
    
    Args:
        processed: ProcessedContent from process_html().
        source_confidence: Confidence level string (e.g., CONF_FULLTEXT_HTTP).
        
    Returns:
        ContentResult ready for storage.
    """
    return ContentResult(
        content_text=processed.text,
        content_html=processed.html,
        content_hash=sha256_hex(processed.text) if processed.text else None,
        content_len=len(processed.text),
        fetched_at=now_utc(),
        source_confidence=source_confidence,
        image_urls=processed.image_urls,
    )
