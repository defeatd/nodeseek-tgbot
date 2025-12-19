from __future__ import annotations

import asyncio
import base64
import ipaddress
import logging
import mimetypes
import socket
from dataclasses import dataclass
from urllib.parse import urlparse, urljoin

import httpx

from nodeseek_bot.storage.types import ImageDownloadStats


logger = logging.getLogger(__name__)

# Maximum number of HTTP redirects to follow
MAX_REDIRECTS = 5


_DISALLOWED_HOSTS = {
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "::1",
}


@dataclass(frozen=True)
class ImageData:
    url: str
    mime_type: str
    data_url: str
    size_bytes: int


def _is_ip_literal(hostname: str | None) -> bool:
    if not hostname:
        return False
    try:
        ipaddress.ip_address(hostname)
        return True
    except Exception:
        return False


def _is_private_ip(ip_str: str | None) -> bool:
    if not ip_str:
        return False
    try:
        ip = ipaddress.ip_address(ip_str)
    except Exception:
        return False

    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _should_send_cookie(hostname: str | None, host_suffixes: list[str]) -> bool:
    if not hostname:
        return False
    host = hostname.strip(".").lower()
    if not host:
        return False

    for suffix in host_suffixes:
        s = (suffix or "").strip(".").lower()
        if not s:
            continue
        if host == s or host.endswith("." + s):
            return True
    return False


# MIME magic byte signatures for common image formats
_MIME_SIGNATURES: list[tuple[bytes, str]] = [
    (b'\xff\xd8\xff', 'image/jpeg'),
    (b'\x89PNG\r\n\x1a\n', 'image/png'),
    (b'GIF87a', 'image/gif'),
    (b'GIF89a', 'image/gif'),
    # WebP: starts with RIFF....WEBP
    (b'RIFF', 'image/webp'),
]


def _detect_mime_from_bytes(content: bytes) -> str | None:
    """Detect MIME type from file magic bytes.
    
    Supports JPEG, PNG, GIF, and WebP formats.
    Returns None if format cannot be detected.
    """
    if not content:
        return None
    
    for sig, mime in _MIME_SIGNATURES:
        if content.startswith(sig):
            # Special handling for WebP: must also contain 'WEBP' at offset 8
            if mime == 'image/webp':
                if len(content) >= 12 and content[8:12] == b'WEBP':
                    return mime
                continue
            return mime
    return None


def _guess_mime_type(url: str, content_type: str | None, content: bytes | None = None) -> str:
    """Enhanced MIME type detection with fallback to magic bytes.
    
    Detection order:
    1. Content-Type header (if valid image type)
    2. URL extension
    3. Magic bytes detection (if content provided)
    4. Fallback to application/octet-stream
    """
    # 1. Try Content-Type header
    ct = (content_type or "").split(";")[0].strip().lower()
    if ct.startswith("image/"):
        return ct

    # 2. Try URL extension
    guess, _ = mimetypes.guess_type(url)
    if guess and guess.startswith("image/"):
        return guess

    # 3. Try magic bytes detection
    if content:
        detected = _detect_mime_from_bytes(content)
        if detected:
            return detected

    # 4. Fallback
    return "application/octet-stream"


def _to_data_url(mime_type: str, content: bytes) -> str:
    b64 = base64.b64encode(content).decode("ascii")
    return f"data:{mime_type};base64,{b64}"


def resolve_image_url(base_url: str, img_url: str) -> str | None:
    """Resolve an image URL against a base URL.
    
    Handles both absolute and relative URLs correctly.
    Returns None if the result is not a valid http/https URL.
    """
    if not img_url:
        return None
    
    img_url = img_url.strip()
    if not img_url:
        return None
    
    # Use urljoin to handle relative URLs
    resolved = urljoin(base_url, img_url)
    
    # Validate the result
    parsed = urlparse(resolved)
    if parsed.scheme not in ("http", "https"):
        return None
    if not parsed.netloc:
        return None
    
    return resolved


def _resolve_to_ips(hostname: str) -> list[str]:
    """Resolve hostname to IPs (best-effort).

    We use this to prevent obvious SSRF to private networks for hostname-based URLs.
    """
    try:
        infos = socket.getaddrinfo(hostname, None)
    except Exception:
        return []

    ips: list[str] = []
    for family, _, _, _, sockaddr in infos:
        if family == socket.AF_INET:
            ip = sockaddr[0]
        elif family == socket.AF_INET6:
            ip = sockaddr[0]
        else:
            continue
        if ip and ip not in ips:
            ips.append(ip)
    return ips


async def download_images_as_data_urls(
    urls: list[str],
    *,
    cookie_header: str,
    user_agent: str,
    timeout_seconds: int,
    max_count: int,
    max_bytes_per_image: int,
    max_total_bytes: int,
    concurrency: int,
    cookie_host_suffixes: list[str],
) -> list[ImageData]:
    """Download images and convert to data URLs (base64).

    Security / stability:
    - Only http/https.
    - Blocks localhost and IP-literal private/reserved ranges.
    - Blocks hostname that resolves to private/reserved IPs (best-effort, via DNS).
    - Enforces per-image and total byte limits.
    - Sends Cookie only to whitelisted host suffixes.
    """
    images, _ = await download_images_with_stats(
        urls,
        cookie_header=cookie_header,
        user_agent=user_agent,
        timeout_seconds=timeout_seconds,
        max_count=max_count,
        max_bytes_per_image=max_bytes_per_image,
        max_total_bytes=max_total_bytes,
        concurrency=concurrency,
        cookie_host_suffixes=cookie_host_suffixes,
    )
    return images


async def download_images_with_stats(
    urls: list[str],
    *,
    cookie_header: str,
    user_agent: str,
    timeout_seconds: int,
    max_count: int,
    max_bytes_per_image: int,
    max_total_bytes: int,
    concurrency: int,
    cookie_host_suffixes: list[str],
) -> tuple[list[ImageData], ImageDownloadStats]:
    """Download images and convert to data URLs (base64), with statistics.

    Returns a tuple of (images, stats) where stats contains download statistics.

    Security / stability:
    - Only http/https.
    - Blocks localhost and IP-literal private/reserved ranges.
    - Blocks hostname that resolves to private/reserved IPs (best-effort, via DNS).
    - Enforces per-image and total byte limits.
    - Sends Cookie only to whitelisted host suffixes.
    """

    cleaned: list[str] = []
    seen: set[str] = set()
    for u in urls or []:
        u = (u or "").strip()
        if not u:
            continue
        if u in seen:
            continue
        seen.add(u)
        cleaned.append(u)
        if len(cleaned) >= int(max_count):
            break

    total_requested = len(cleaned)
    if not cleaned:
        logger.debug("image download: no valid URLs provided")
        return [], ImageDownloadStats(
            total_requested=0,
            successful=0,
            failed_urls=[],
            failed_reasons=[],
        )

    timeout = httpx.Timeout(timeout_seconds)
    limits = httpx.Limits(max_connections=max(1, int(concurrency)), max_keepalive_connections=10)

    sem = asyncio.Semaphore(max(1, int(concurrency)))
    total_bytes = 0
    out: list[ImageData] = []
    failed_urls: list[str] = []
    failed_reasons: list[str] = []

    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=True,
        max_redirects=MAX_REDIRECTS,
        limits=limits,
    ) as client:
        async def fetch_one(url: str) -> None:
            nonlocal total_bytes

            parsed = urlparse(url)
            scheme = (parsed.scheme or "").lower()
            if scheme not in {"http", "https"}:
                failed_urls.append(url)
                failed_reasons.append("invalid scheme (not http/https)")
                logger.debug("image download skipped: invalid scheme url=%s", url)
                return

            hostname = (parsed.hostname or "").lower()
            if not hostname:
                failed_urls.append(url)
                failed_reasons.append("no hostname")
                logger.debug("image URL has no hostname url=%s", url)
                return
            if hostname in _DISALLOWED_HOSTS:
                failed_urls.append(url)
                failed_reasons.append(f"disallowed host: {hostname}")
                logger.warning("image download blocked: disallowed host url=%s host=%s", url, hostname)
                return

            if _is_ip_literal(hostname):
                if _is_private_ip(hostname):
                    failed_urls.append(url)
                    failed_reasons.append("private IP literal")
                    logger.warning("image download blocked: private IP literal url=%s", url)
                    return
            else:
                # Best-effort DNS defense
                for ip in _resolve_to_ips(hostname):
                    if _is_private_ip(ip):
                        failed_urls.append(url)
                        failed_reasons.append(f"hostname resolves to private IP: {ip}")
                        logger.warning("image download blocked: hostname resolves to private IP url=%s ip=%s", url, ip)
                        return

            headers = {"User-Agent": user_agent}
            if cookie_header and _should_send_cookie(hostname, cookie_host_suffixes):
                headers["Cookie"] = cookie_header

            async with sem:
                try:
                    resp = await client.get(url, headers=headers)
                    if resp.status_code >= 400:
                        failed_urls.append(url)
                        failed_reasons.append(f"HTTP {resp.status_code}")
                        logger.debug("image download failed url=%s status=%d", url, resp.status_code)
                        return

                    content_type_header = resp.headers.get("Content-Type")

                    # Stream to enforce byte limits.
                    buf = bytearray()
                    async for chunk in resp.aiter_bytes():
                        if not chunk:
                            continue

                        if len(buf) + len(chunk) > int(max_bytes_per_image):
                            failed_urls.append(url)
                            failed_reasons.append(f"exceeds per-image limit ({max_bytes_per_image} bytes)")
                            logger.debug("image exceeds per-image byte limit url=%s limit=%d", url, max_bytes_per_image)
                            return
                        if total_bytes + len(buf) + len(chunk) > int(max_total_bytes):
                            failed_urls.append(url)
                            failed_reasons.append(f"would exceed total limit ({max_total_bytes} bytes)")
                            logger.debug("image download would exceed total byte limit url=%s limit=%d", url, max_total_bytes)
                            return

                        buf.extend(chunk)

                    content = bytes(buf)
                    if not content:
                        failed_urls.append(url)
                        failed_reasons.append("empty content")
                        logger.debug("image download returned empty content url=%s", url)
                        return

                    # Detect MIME type with magic bytes fallback
                    mime_type = _guess_mime_type(url, content_type_header, content)

                    # Update total after successful download
                    total_bytes += len(content)

                    out.append(
                        ImageData(
                            url=url,
                            mime_type=mime_type,
                            data_url=_to_data_url(mime_type, content),
                            size_bytes=len(content),
                        )
                    )
                    logger.debug("image downloaded successfully url=%s size=%d mime=%s", url, len(content), mime_type)
                except httpx.TooManyRedirects:
                    failed_urls.append(url)
                    failed_reasons.append(f"too many redirects (max {MAX_REDIRECTS})")
                    logger.debug("image download exceeded redirect limit url=%s max_redirects=%d", url, MAX_REDIRECTS)
                    return
                except httpx.TimeoutException:
                    failed_urls.append(url)
                    failed_reasons.append("timeout")
                    logger.debug("image download timed out url=%s", url)
                    return
                except Exception as e:
                    failed_urls.append(url)
                    failed_reasons.append(str(e))
                    logger.debug("image download failed url=%s err=%s", url, e)
                    return

        await asyncio.gather(*(fetch_one(u) for u in cleaned))

    stats = ImageDownloadStats(
        total_requested=total_requested,
        successful=len(out),
        failed_urls=failed_urls,
        failed_reasons=failed_reasons,
    )

    # Log summary
    if stats.successful > 0:
        logger.info(
            "image download complete: %d/%d successful, %d failed",
            stats.successful, stats.total_requested, len(stats.failed_urls)
        )
    elif stats.total_requested > 0:
        logger.warning(
            "image download complete: all %d images failed",
            stats.total_requested
        )

    return out, stats
