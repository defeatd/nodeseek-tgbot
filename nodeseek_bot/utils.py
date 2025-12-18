from __future__ import annotations

import hashlib
import re
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode
from datetime import datetime, timezone


_UTM_PREFIXES = ("utm_",)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def canonicalize_url(url: str) -> str:
    url = url.strip()
    parsed = urlparse(url)
    query = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True) if not k.startswith(_UTM_PREFIXES)]
    cleaned = parsed._replace(fragment="", query=urlencode(query))
    return urlunparse(cleaned)


def collapse_ws(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1] + "…"


# Cookie redaction patterns for various formats
_COOKIE_HEADER_PATTERN = re.compile(r'(Cookie:\s*)[^\r\n]+', re.IGNORECASE)
_COOKIE_DICT_PATTERN = re.compile(r"(['\"]Cookie['\"]:\s*['\"])[^'\"]+(['\"])", re.IGNORECASE)
_COOKIE_VALUE_PATTERN = re.compile(r'(\w+=[^;,\s]+)', re.IGNORECASE)


def redact_cookies(text: str) -> str:
    """Redact Cookie values from log output.
    
    Supports multiple Cookie formats:
    - HTTP header format: "Cookie: name=value; name2=value2"
    - Dict/JSON format: "'Cookie': 'name=value'"
    - Raw cookie values in strings
    
    Returns the text with cookie values replaced by [REDACTED].
    """
    if not text:
        return text
    
    # Redact "Cookie: ..." header format
    text = _COOKIE_HEADER_PATTERN.sub(r'\1[REDACTED]', text)
    
    # Redact "'Cookie': '...'" or '"Cookie": "..."' dict format
    text = _COOKIE_DICT_PATTERN.sub(r'\1[REDACTED]\2', text)
    
    return text


def redact_cookie_value(cookie_value: str) -> str:
    """Redact a raw cookie value string.
    
    Takes a cookie value like "session=abc123; token=xyz789" and returns
    "session=[REDACTED]; token=[REDACTED]".
    """
    if not cookie_value:
        return cookie_value
    
    def redact_match(m: re.Match) -> str:
        kv = m.group(1)
        if '=' in kv:
            key = kv.split('=', 1)[0]
            return f"{key}=[REDACTED]"
        return kv
    
    return _COOKIE_VALUE_PATTERN.sub(redact_match, cookie_value)
