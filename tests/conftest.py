"""Shared pytest fixtures for nodeseek-bot tests."""
from __future__ import annotations

import pytest


# ============================================================================
# RuleEngine fixtures
# ============================================================================

@pytest.fixture
def minimal_rules():
    """Minimal rules configuration for testing."""
    return {
        "score_threshold": 18,
        "explain_top_n": 6,
        "source_confidence": {
            "FULLTEXT_HTTP": 1.0,
            "FULLTEXT_BROWSER": 1.0,
            "RSS_ONLY": 0.7,
        },
        "weights": {
            "penalties": {
                "clickbait": -8,
                "emotional_or_quarrel": -10,
                "repeated_or_repost_hint": -6,
                "too_short": -8,
                "pure_help_no_context": -7,
                "rss_only_penalty": -4,
            },
            "bonuses": {
                "long_content": 3,
            },
            "category": {},
            "signals": {},
        },
        "keywords": {
            "whitelist": [],
            "blacklist": [],
            "topics": {},
            "trash": [],
        },
        "length_rules": {
            "min_effective_chars": 180,
            "very_short_chars": 80,
            "long_chars_bonus_threshold": 1200,
        },
        "signals": {},
        "block_title_regex": [],
    }


@pytest.fixture
def rules_with_keywords(minimal_rules):
    """Rules with whitelist and blacklist keywords."""
    rules = minimal_rules.copy()
    rules["keywords"] = {
        "whitelist": ["重要公告", "官方通知"],
        "blacklist": ["广告", "spam"],
        "topics": {
            "tech": ["Python", "Docker", "Kubernetes"],
            "finance": ["投资", "理财"],
        },
        "trash": ["求助", "帮忙"],
    }
    rules["weights"]["category"] = {
        "tech": 5,
        "finance": 3,
    }
    return rules


@pytest.fixture
def rules_with_penalty_patterns(minimal_rules):
    """Rules with custom penalty patterns."""
    rules = minimal_rules.copy()
    rules["penalty_patterns"] = {
        "clickbait": ["震惊", "必看", "速看"],
        "emotional_or_quarrel": ["对线", "别杠", "垃圾"],
        "repost_hint": ["转载", "搬运"],
    }
    return rules


# ============================================================================
# HTML sample fixtures
# ============================================================================

# Common HTML samples for testing
@pytest.fixture
def sample_html_simple():
    """Simple HTML with basic structure."""
    return """
    <html>
    <head><title>Test Page</title></head>
    <body>
        <article>
            <p>This is the main content of the page.</p>
            <img src="/images/test.png" alt="Test image">
        </article>
    </body>
    </html>
    """


@pytest.fixture
def sample_html_with_images():
    """HTML with various image tag formats."""
    return """
    <html>
    <body>
        <article>
            <p>Content with images</p>
            <img src="https://example.com/img1.jpg" alt="Image 1">
            <img data-src="/lazy/img2.png" alt="Lazy image">
            <img srcset="/small.jpg 480w, /large.jpg 1024w" alt="Responsive">
        </article>
    </body>
    </html>
    """


@pytest.fixture
def sample_html_antibot():
    """HTML that triggers antibot detection."""
    return """
    <html>
    <head><title>Just a moment...</title></head>
    <body>
        <p>Checking your browser before accessing the site.</p>
        <p>This process is automatic. Your browser will redirect shortly.</p>
        <p>Please enable JavaScript and Cloudflare cookies.</p>
    </body>
    </html>
    """


@pytest.fixture
def sample_html_login_required():
    """HTML that triggers login required detection."""
    return """
    <html>
    <body>
        <div class="error">
            <p>需要登录才能查看此内容</p>
            <a href="/login">请登录</a>
        </div>
    </body>
    </html>
    """
