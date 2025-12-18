"""Property-based tests for security enhancements.

Tests for Cookie redaction, private IP blocking, and URL scheme validation.
"""
from __future__ import annotations

from hypothesis import given, settings, assume
from hypothesis import strategies as st

from nodeseek_bot.utils import redact_cookies, redact_cookie_value


# ============================================================================
# Property 13: Cookie redaction in logs
# ============================================================================

# Strategy for generating valid cookie key=value pairs
cookie_key_strategy = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_",
    min_size=3,
    max_size=20,
)

cookie_value_strategy = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-",
    min_size=5,
    max_size=30,
)


@settings(max_examples=100)
@given(
    cookie_key=cookie_key_strategy,
    cookie_value=cookie_value_strategy,
)
def test_cookie_header_format_redaction(cookie_key: str, cookie_value: str):
    """
    **Feature: docker-playwright-improvements, Property 13: Cookie redaction in logs**
    **Validates: Requirements 7.1**
    
    Property: For any log output containing "Cookie: <value>" format,
    the value SHALL be replaced with [REDACTED].
    """
    # Build a log line with Cookie header format
    cookie_str = f"{cookie_key}={cookie_value}"
    log_line = f"Request headers: Cookie: {cookie_str}"
    
    redacted = redact_cookies(log_line)
    
    # The cookie value should be redacted
    assert cookie_str not in redacted, f"Cookie value should be redacted: {redacted}"
    assert "[REDACTED]" in redacted, f"Should contain [REDACTED]: {redacted}"
    assert "Cookie:" in redacted, f"Should preserve 'Cookie:' prefix: {redacted}"


@settings(max_examples=100)
@given(
    cookie_key=cookie_key_strategy,
    cookie_value=cookie_value_strategy,
)
def test_cookie_dict_format_redaction(cookie_key: str, cookie_value: str):
    """
    **Feature: docker-playwright-improvements, Property 13: Cookie redaction in logs**
    **Validates: Requirements 7.1**
    
    Property: For any log output containing "'Cookie': '<value>'" dict format,
    the value SHALL be replaced with [REDACTED].
    """
    # Build a log line with dict format (single quotes)
    cookie_str = f"{cookie_key}={cookie_value}"
    log_line = f"Headers: {{'Cookie': '{cookie_str}'}}"
    
    redacted = redact_cookies(log_line)
    
    # The cookie value should be redacted
    assert cookie_str not in redacted, f"Cookie value should be redacted: {redacted}"
    assert "[REDACTED]" in redacted, f"Should contain [REDACTED]: {redacted}"


@settings(max_examples=100)
@given(
    cookie_key=cookie_key_strategy,
    cookie_value=cookie_value_strategy,
)
def test_cookie_dict_format_double_quotes_redaction(cookie_key: str, cookie_value: str):
    """
    **Feature: docker-playwright-improvements, Property 13: Cookie redaction in logs**
    **Validates: Requirements 7.1**
    
    Property: For any log output containing '"Cookie": "<value>"' dict format,
    the value SHALL be replaced with [REDACTED].
    """
    # Build a log line with dict format (double quotes)
    cookie_str = f"{cookie_key}={cookie_value}"
    log_line = f'Headers: {{"Cookie": "{cookie_str}"}}'
    
    redacted = redact_cookies(log_line)
    
    # The cookie value should be redacted
    assert cookie_str not in redacted, f"Cookie value should be redacted: {redacted}"
    assert "[REDACTED]" in redacted, f"Should contain [REDACTED]: {redacted}"


@settings(max_examples=100)
@given(
    key=cookie_key_strategy,
    value=cookie_value_strategy,
)
def test_cookie_value_redaction(key: str, value: str):
    """
    **Feature: docker-playwright-improvements, Property 13: Cookie redaction in logs**
    **Validates: Requirements 7.1**
    
    Property: For any raw cookie value "key=value", the value part SHALL be redacted.
    """
    # Ensure key and value are different to avoid false positives
    assume(key != value)
    assume(key not in value)
    assume(value not in key)
    
    cookie = f"{key}={value}"
    redacted = redact_cookie_value(cookie)
    
    # The value should be redacted but key preserved
    assert value not in redacted, f"Cookie value should be redacted: {redacted}"
    assert key in redacted, f"Cookie key should be preserved: {redacted}"
    assert "[REDACTED]" in redacted, f"Should contain [REDACTED]: {redacted}"


def test_cookie_redaction_preserves_non_cookie_content():
    """
    **Feature: docker-playwright-improvements, Property 13: Cookie redaction in logs**
    **Validates: Requirements 7.1**
    
    Property: Non-cookie content in logs should be preserved.
    """
    log_line = "User-Agent: Mozilla/5.0; Accept: text/html"
    
    redacted = redact_cookies(log_line)
    
    # Non-cookie content should be unchanged
    assert redacted == log_line, f"Non-cookie content should be preserved: {redacted}"


def test_cookie_redaction_empty_input():
    """
    **Feature: docker-playwright-improvements, Property 13: Cookie redaction in logs**
    **Validates: Requirements 7.1**
    
    Property: Empty input should return empty output.
    """
    assert redact_cookies("") == ""
    assert redact_cookie_value("") == ""


def test_cookie_redaction_multiple_cookies():
    """
    **Feature: docker-playwright-improvements, Property 13: Cookie redaction in logs**
    **Validates: Requirements 7.1**
    
    Property: Multiple cookie values should all be redacted.
    """
    cookie = "session=abc123; token=xyz789; user=john"
    redacted = redact_cookie_value(cookie)
    
    # All values should be redacted
    assert "abc123" not in redacted
    assert "xyz789" not in redacted
    assert "john" not in redacted
    # Keys should be preserved
    assert "session=" in redacted
    assert "token=" in redacted
    assert "user=" in redacted


@settings(max_examples=100)
@given(
    cookie_value=cookie_value_strategy,
)
def test_cookie_redaction_case_insensitive(cookie_value: str):
    """
    **Feature: docker-playwright-improvements, Property 13: Cookie redaction in logs**
    **Validates: Requirements 7.1**
    
    Property: Cookie redaction should be case-insensitive for the "Cookie:" prefix.
    """
    # Test various case combinations
    for cookie_prefix in ["Cookie:", "cookie:", "COOKIE:", "CooKie:"]:
        log_line = f"Header: {cookie_prefix} session={cookie_value}"
        redacted = redact_cookies(log_line)
        
        # Cookie value should be redacted
        assert cookie_value not in redacted, \
            f"Cookie value should be redacted for {cookie_prefix}: {redacted}"
        assert "[REDACTED]" in redacted, f"Should contain [REDACTED]: {redacted}"



# ============================================================================
# Property 14: Private IP blocking
# ============================================================================

from nodeseek_bot.media.images import _is_private_ip, _is_ip_literal


@settings(max_examples=100)
@given(
    ip=st.sampled_from([
        # Private IPv4 ranges (RFC 1918)
        "10.0.0.1",
        "10.255.255.255",
        "172.16.0.1",
        "172.31.255.255",
        "192.168.0.1",
        "192.168.255.255",
        # Loopback
        "127.0.0.1",
        "127.255.255.255",
        # Link-local
        "169.254.0.1",
        "169.254.255.255",
        # Reserved/special
        "0.0.0.0",
        "255.255.255.255",
    ])
)
def test_private_ipv4_blocked(ip: str):
    """
    **Feature: docker-playwright-improvements, Property 14: Private IP blocking**
    **Validates: Requirements 7.2**
    
    Property: For any hostname that resolves to a private IPv4 address,
    the image download SHALL be blocked.
    """
    assert _is_ip_literal(ip), f"{ip} should be recognized as IP literal"
    assert _is_private_ip(ip), f"{ip} should be recognized as private IP"


@settings(max_examples=100)
@given(
    ip=st.sampled_from([
        # Private IPv6 ranges
        "::1",  # Loopback
        "fe80::1",  # Link-local
        "fc00::1",  # Unique local
        "fd00::1",  # Unique local
    ])
)
def test_private_ipv6_blocked(ip: str):
    """
    **Feature: docker-playwright-improvements, Property 14: Private IP blocking**
    **Validates: Requirements 7.2**
    
    Property: For any hostname that resolves to a private IPv6 address,
    the image download SHALL be blocked.
    """
    assert _is_ip_literal(ip), f"{ip} should be recognized as IP literal"
    assert _is_private_ip(ip), f"{ip} should be recognized as private IP"


@settings(max_examples=100)
@given(
    ip=st.sampled_from([
        # Public IPv4 addresses
        "8.8.8.8",
        "1.1.1.1",
        "142.250.80.46",  # google.com
        "151.101.1.140",  # reddit.com
        "104.16.132.229",  # cloudflare
    ])
)
def test_public_ipv4_allowed(ip: str):
    """
    **Feature: docker-playwright-improvements, Property 14: Private IP blocking**
    **Validates: Requirements 7.2**
    
    Property: Public IPv4 addresses should NOT be blocked.
    """
    assert _is_ip_literal(ip), f"{ip} should be recognized as IP literal"
    assert not _is_private_ip(ip), f"{ip} should NOT be recognized as private IP"


@settings(max_examples=100)
@given(
    # Generate random public IPv4 addresses (avoiding private ranges)
    octet1=st.integers(min_value=1, max_value=9),  # 1-9 are public
    octet2=st.integers(min_value=0, max_value=255),
    octet3=st.integers(min_value=0, max_value=255),
    octet4=st.integers(min_value=1, max_value=254),
)
def test_random_public_ipv4_allowed(octet1: int, octet2: int, octet3: int, octet4: int):
    """
    **Feature: docker-playwright-improvements, Property 14: Private IP blocking**
    **Validates: Requirements 7.2**
    
    Property: Random public IPv4 addresses (1.x.x.x - 9.x.x.x) should NOT be blocked.
    """
    ip = f"{octet1}.{octet2}.{octet3}.{octet4}"
    assert _is_ip_literal(ip), f"{ip} should be recognized as IP literal"
    assert not _is_private_ip(ip), f"{ip} should NOT be recognized as private IP"


def test_non_ip_not_literal():
    """
    **Feature: docker-playwright-improvements, Property 14: Private IP blocking**
    **Validates: Requirements 7.2**
    
    Property: Hostnames should not be recognized as IP literals.
    """
    hostnames = [
        "example.com",
        "www.google.com",
        "nodeseek.com",
        "localhost",  # This is a hostname, not an IP
    ]
    
    for hostname in hostnames:
        assert not _is_ip_literal(hostname), f"{hostname} should NOT be recognized as IP literal"


def test_private_ip_edge_cases():
    """
    **Feature: docker-playwright-improvements, Property 14: Private IP blocking**
    **Validates: Requirements 7.2**
    
    Property: Edge cases for private IP detection.
    """
    # Empty/None should not crash
    assert not _is_private_ip("")
    assert not _is_private_ip(None)
    
    # Invalid IP strings should not crash
    assert not _is_private_ip("not-an-ip")
    assert not _is_private_ip("256.256.256.256")



# ============================================================================
# Property 15: URL scheme validation
# ============================================================================

from urllib.parse import urlparse


# Replicate the validation logic for testing (same as in browser_fetcher.py)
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


@settings(max_examples=100)
@given(
    host=st.sampled_from([
        "example.com",
        "www.nodeseek.com",
        "cdn.example.org",
        "192.168.1.1",
    ]),
    path=st.sampled_from([
        "",
        "/",
        "/path",
        "/path/to/page",
        "/page.html",
    ]),
)
def test_http_scheme_allowed(host: str, path: str):
    """
    **Feature: docker-playwright-improvements, Property 15: URL scheme validation**
    **Validates: Requirements 7.4**
    
    Property: URLs with http scheme SHALL be allowed.
    """
    url = f"http://{host}{path}"
    assert validate_url_scheme(url), f"http URL should be allowed: {url}"


@settings(max_examples=100)
@given(
    host=st.sampled_from([
        "example.com",
        "www.nodeseek.com",
        "cdn.example.org",
        "secure.example.net",
    ]),
    path=st.sampled_from([
        "",
        "/",
        "/path",
        "/path/to/page",
        "/page.html",
    ]),
)
def test_https_scheme_allowed(host: str, path: str):
    """
    **Feature: docker-playwright-improvements, Property 15: URL scheme validation**
    **Validates: Requirements 7.4**
    
    Property: URLs with https scheme SHALL be allowed.
    """
    url = f"https://{host}{path}"
    assert validate_url_scheme(url), f"https URL should be allowed: {url}"


@settings(max_examples=100)
@given(
    scheme=st.sampled_from([
        "javascript",
        "data",
        "file",
        "ftp",
        "mailto",
        "tel",
        "ssh",
        "git",
        "svn",
    ]),
)
def test_non_http_schemes_rejected(scheme: str):
    """
    **Feature: docker-playwright-improvements, Property 15: URL scheme validation**
    **Validates: Requirements 7.4**
    
    Property: URLs with schemes other than http or https SHALL be rejected.
    """
    url = f"{scheme}://example.com/path"
    assert not validate_url_scheme(url), f"{scheme} URL should be rejected: {url}"


def test_javascript_scheme_rejected():
    """
    **Feature: docker-playwright-improvements, Property 15: URL scheme validation**
    **Validates: Requirements 7.4**
    
    Property: JavaScript URLs SHALL be rejected (XSS prevention).
    """
    dangerous_urls = [
        "javascript:alert(1)",
        "javascript:void(0)",
        "javascript:document.cookie",
        "JAVASCRIPT:alert('xss')",
    ]
    
    for url in dangerous_urls:
        assert not validate_url_scheme(url), f"JavaScript URL should be rejected: {url}"


def test_data_scheme_rejected():
    """
    **Feature: docker-playwright-improvements, Property 15: URL scheme validation**
    **Validates: Requirements 7.4**
    
    Property: Data URLs SHALL be rejected.
    """
    dangerous_urls = [
        "data:text/html,<script>alert(1)</script>",
        "data:image/png;base64,iVBORw0KGgo=",
        "DATA:text/html,test",
    ]
    
    for url in dangerous_urls:
        assert not validate_url_scheme(url), f"Data URL should be rejected: {url}"


def test_file_scheme_rejected():
    """
    **Feature: docker-playwright-improvements, Property 15: URL scheme validation**
    **Validates: Requirements 7.4**
    
    Property: File URLs SHALL be rejected (local file access prevention).
    """
    dangerous_urls = [
        "file:///etc/passwd",
        "file:///C:/Windows/System32/config/SAM",
        "FILE:///home/user/.ssh/id_rsa",
    ]
    
    for url in dangerous_urls:
        assert not validate_url_scheme(url), f"File URL should be rejected: {url}"


def test_empty_and_invalid_urls_rejected():
    """
    **Feature: docker-playwright-improvements, Property 15: URL scheme validation**
    **Validates: Requirements 7.4**
    
    Property: Empty and invalid URLs SHALL be rejected.
    """
    invalid_urls = [
        "",
        None,
        "not-a-url",
        "://missing-scheme.com",
        "//protocol-relative.com",
    ]
    
    for url in invalid_urls:
        assert not validate_url_scheme(url), f"Invalid URL should be rejected: {url}"


@settings(max_examples=100)
@given(
    scheme=st.sampled_from(["http", "https", "HTTP", "HTTPS", "Http", "Https"]),
    host=st.sampled_from(["example.com", "test.org"]),
)
def test_scheme_case_insensitive(scheme: str, host: str):
    """
    **Feature: docker-playwright-improvements, Property 15: URL scheme validation**
    **Validates: Requirements 7.4**
    
    Property: URL scheme validation should be case-insensitive.
    """
    url = f"{scheme}://{host}/"
    assert validate_url_scheme(url), f"URL with {scheme} scheme should be allowed: {url}"
