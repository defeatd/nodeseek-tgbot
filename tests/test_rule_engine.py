"""Property-based tests for RuleEngine.

Tests for blacklist/whitelist keyword matching and scoring calculation logic.
**Validates: Requirements 8.1**
"""
from __future__ import annotations

from hypothesis import given, settings, assume
from hypothesis import strategies as st

from nodeseek_bot.rules.engine import RuleEngine


# ============================================================================
# Blacklist/Whitelist Keyword Matching Tests
# ============================================================================

@settings(max_examples=100)
@given(
    keyword=st.text(min_size=2, max_size=20).filter(lambda x: x.strip() and x.isalnum()),
)
def test_blacklist_keyword_blocks_post(keyword: str):
    """
    **Feature: docker-playwright-improvements, Property: Blacklist keyword blocking**
    **Validates: Requirements 8.1**
    
    Property: For any keyword in the blacklist, if it appears in title or text,
    the post SHALL be marked as BLACKLIST with score -999.
    """
    rules = {
        "score_threshold": 18,
        "keywords": {
            "whitelist": [],
            "blacklist": [keyword],
            "topics": {},
            "trash": [],
        },
        "weights": {"penalties": {}, "bonuses": {}, "category": {}},
    }
    
    engine = RuleEngine(rules)
    
    # Test keyword in title
    result = engine.score(title=f"Post about {keyword}", text="Some content", source_confidence="FULLTEXT_HTTP")
    assert result.decision == "BLACKLIST", f"Blacklist keyword '{keyword}' in title should block"
    assert result.score_total == -999
    
    # Test keyword in text
    result = engine.score(title="Normal title", text=f"Content with {keyword} inside", source_confidence="FULLTEXT_HTTP")
    assert result.decision == "BLACKLIST", f"Blacklist keyword '{keyword}' in text should block"
    assert result.score_total == -999


@settings(max_examples=100)
@given(
    keyword=st.text(min_size=2, max_size=20).filter(lambda x: x.strip() and x.isalnum()),
)
def test_whitelist_keyword_approves_post(keyword: str):
    """
    **Feature: docker-playwright-improvements, Property: Whitelist keyword approval**
    **Validates: Requirements 8.1**
    
    Property: For any keyword in the whitelist, if it appears in title or text,
    the post SHALL be marked as WHITELIST with score 999.
    """
    rules = {
        "score_threshold": 18,
        "keywords": {
            "whitelist": [keyword],
            "blacklist": [],
            "topics": {},
            "trash": [],
        },
        "weights": {"penalties": {}, "bonuses": {}, "category": {}},
    }
    
    engine = RuleEngine(rules)
    
    # Test keyword in title
    result = engine.score(title=f"Post about {keyword}", text="Some content", source_confidence="FULLTEXT_HTTP")
    assert result.decision == "WHITELIST", f"Whitelist keyword '{keyword}' in title should approve"
    assert result.score_total == 999


@settings(max_examples=100)
@given(
    blacklist_kw=st.sampled_from(["spam", "广告", "blocked", "forbidden", "banned"]),
    whitelist_kw=st.sampled_from(["important", "官方", "allowed", "approved", "trusted"]),
)
def test_blacklist_takes_precedence_over_whitelist(blacklist_kw: str, whitelist_kw: str):
    """
    **Feature: docker-playwright-improvements, Property: Blacklist precedence**
    **Validates: Requirements 8.1**
    
    Property: Blacklist keywords are checked before whitelist keywords,
    so a post with both should be BLACKLIST.
    """
    # Keywords are guaranteed different by using separate sampled_from lists
    
    rules = {
        "score_threshold": 18,
        "keywords": {
            "whitelist": [whitelist_kw],
            "blacklist": [blacklist_kw],
            "topics": {},
            "trash": [],
        },
        "weights": {"penalties": {}, "bonuses": {}, "category": {}},
    }
    
    engine = RuleEngine(rules)
    
    # Post containing both keywords
    result = engine.score(
        title=f"Post with {blacklist_kw} and {whitelist_kw}",
        text="Content",
        source_confidence="FULLTEXT_HTTP"
    )
    
    assert result.decision == "BLACKLIST", "Blacklist should take precedence over whitelist"
    assert result.score_total == -999


@settings(max_examples=100)
@given(
    keyword=st.text(min_size=2, max_size=20).filter(lambda x: x.strip() and x.isalnum()),
)
def test_keyword_matching_case_insensitive(keyword: str):
    """
    **Feature: docker-playwright-improvements, Property: Case-insensitive matching**
    **Validates: Requirements 8.1**
    
    Property: Keyword matching should be case-insensitive.
    """
    rules = {
        "score_threshold": 18,
        "keywords": {
            "whitelist": [],
            "blacklist": [keyword.lower()],
            "topics": {},
            "trash": [],
        },
        "weights": {"penalties": {}, "bonuses": {}, "category": {}},
    }
    
    engine = RuleEngine(rules)
    
    # Test with uppercase version
    result = engine.score(
        title=f"Post about {keyword.upper()}",
        text="Content",
        source_confidence="FULLTEXT_HTTP"
    )
    
    assert result.decision == "BLACKLIST", "Keyword matching should be case-insensitive"


# ============================================================================
# Scoring Calculation Tests
# ============================================================================

@settings(max_examples=100)
@given(
    threshold=st.floats(min_value=0, max_value=100, allow_nan=False, allow_infinity=False),
    raw_score=st.floats(min_value=-50, max_value=50, allow_nan=False, allow_infinity=False),
)
def test_score_threshold_decision(threshold: float, raw_score: float):
    """
    **Feature: docker-playwright-improvements, Property: Score threshold decision**
    **Validates: Requirements 8.1**
    
    Property: Posts with score >= threshold should be PUSH, otherwise IGNORE.
    """
    rules = {
        "score_threshold": threshold,
        "keywords": {"whitelist": [], "blacklist": [], "topics": {}, "trash": []},
        "weights": {"penalties": {}, "bonuses": {}, "category": {}},
        "length_rules": {"min_effective_chars": 0, "very_short_chars": 0, "long_chars_bonus_threshold": 99999},
    }
    
    engine = RuleEngine(rules)
    
    # Create content that won't trigger any penalties/bonuses
    result = engine.score(
        title="Normal title",
        text="x" * 100,  # Enough content to avoid too_short penalty
        source_confidence="FULLTEXT_HTTP"
    )
    
    # With no bonuses/penalties, raw_score should be 0
    # Decision should be based on threshold
    if result.score_total >= threshold:
        assert result.decision == "PUSH"
    else:
        assert result.decision == "IGNORE"


@settings(max_examples=100)
@given(
    category_weight=st.floats(min_value=-20, max_value=20, allow_nan=False, allow_infinity=False),
    topic_keyword=st.text(min_size=2, max_size=10).filter(lambda x: x.strip() and x.isalnum()),
)
def test_category_scoring(category_weight: float, topic_keyword: str):
    """
    **Feature: docker-playwright-improvements, Property: Category scoring**
    **Validates: Requirements 8.1**
    
    Property: When a topic keyword matches, the category weight should be added to score.
    """
    rules = {
        "score_threshold": 0,
        "keywords": {
            "whitelist": [],
            "blacklist": [],
            "topics": {"test_category": [topic_keyword]},
            "trash": [],
        },
        "weights": {
            "penalties": {},
            "bonuses": {},
            "category": {"test_category": category_weight},
        },
        "length_rules": {"min_effective_chars": 0, "very_short_chars": 0, "long_chars_bonus_threshold": 99999},
    }
    
    engine = RuleEngine(rules)
    
    result = engine.score(
        title=f"Post about {topic_keyword}",
        text="x" * 100,
        source_confidence="FULLTEXT_HTTP"
    )
    
    # Check that category contribution is in explain
    contributions = result.explain.get("contributions", [])
    category_contrib = [c for c in contributions if c.get("name") == "category.test_category"]
    
    assert len(category_contrib) == 1, f"Should have category contribution for '{topic_keyword}'"
    assert category_contrib[0]["score"] == category_weight


@settings(max_examples=100)
@given(
    text_length=st.integers(min_value=10, max_value=2000),
    very_short_threshold=st.integers(min_value=50, max_value=100),
    long_threshold=st.integers(min_value=500, max_value=1500),
)
def test_length_based_scoring(text_length: int, very_short_threshold: int, long_threshold: int):
    """
    **Feature: docker-playwright-improvements, Property: Length-based scoring**
    **Validates: Requirements 8.1**
    
    Property: Text length affects scoring - very short gets penalty, long gets bonus.
    """
    too_short_penalty = -8
    long_bonus = 3
    
    rules = {
        "score_threshold": 0,
        "keywords": {"whitelist": [], "blacklist": [], "topics": {}, "trash": []},
        "weights": {
            "penalties": {"too_short": too_short_penalty},
            "bonuses": {"long_content": long_bonus},
            "category": {},
        },
        "length_rules": {
            "min_effective_chars": 180,
            "very_short_chars": very_short_threshold,
            "long_chars_bonus_threshold": long_threshold,
        },
    }
    
    engine = RuleEngine(rules)
    
    result = engine.score(
        title="Normal title",
        text="x" * text_length,
        source_confidence="FULLTEXT_HTTP"
    )
    
    contributions = result.explain.get("contributions", [])
    
    if text_length < very_short_threshold:
        # Should have too_short penalty
        short_contrib = [c for c in contributions if c.get("name") == "penalty.too_short"]
        assert len(short_contrib) == 1, f"Should have too_short penalty for length {text_length}"
        assert short_contrib[0]["score"] == too_short_penalty
    
    if text_length >= long_threshold:
        # Should have long_content bonus
        long_contrib = [c for c in contributions if c.get("name") == "bonus.long_content"]
        assert len(long_contrib) == 1, f"Should have long_content bonus for length {text_length}"
        assert long_contrib[0]["score"] == long_bonus


@settings(max_examples=100)
@given(
    confidence_factor=st.floats(min_value=0.1, max_value=2.0, allow_nan=False, allow_infinity=False),
)
def test_source_confidence_multiplier(confidence_factor: float):
    """
    **Feature: docker-playwright-improvements, Property: Source confidence multiplier**
    **Validates: Requirements 8.1**
    
    Property: Raw score is multiplied by source confidence factor.
    """
    category_weight = 10.0
    
    rules = {
        "score_threshold": 0,
        "source_confidence": {"TEST_SOURCE": confidence_factor},
        "keywords": {
            "whitelist": [],
            "blacklist": [],
            "topics": {"tech": ["Python"]},
            "trash": [],
        },
        "weights": {
            "penalties": {},
            "bonuses": {},
            "category": {"tech": category_weight},
        },
        "length_rules": {"min_effective_chars": 0, "very_short_chars": 0, "long_chars_bonus_threshold": 99999},
    }
    
    engine = RuleEngine(rules)
    
    result = engine.score(
        title="Python tutorial",
        text="x" * 100,
        source_confidence="TEST_SOURCE"
    )
    
    # Raw score should be category_weight, total should be raw * confidence
    expected_total = category_weight * confidence_factor
    assert abs(result.score_total - expected_total) < 0.01, \
        f"Expected {expected_total}, got {result.score_total}"


def test_rss_only_penalty():
    """
    **Feature: docker-playwright-improvements, Property: RSS_ONLY penalty**
    **Validates: Requirements 8.1**
    
    Property: RSS_ONLY source confidence should apply additional penalty.
    """
    rss_penalty = -4
    
    rules = {
        "score_threshold": 0,
        "source_confidence": {"RSS_ONLY": 0.7},
        "keywords": {"whitelist": [], "blacklist": [], "topics": {}, "trash": []},
        "weights": {
            "penalties": {"rss_only_penalty": rss_penalty},
            "bonuses": {},
            "category": {},
        },
        "length_rules": {"min_effective_chars": 0, "very_short_chars": 0, "long_chars_bonus_threshold": 99999},
    }
    
    engine = RuleEngine(rules)
    
    result = engine.score(
        title="Normal title",
        text="x" * 100,
        source_confidence="RSS_ONLY"
    )
    
    # Should have RSS_ONLY penalty in contributions
    contributions = result.explain.get("contributions", [])
    rss_contrib = [c for c in contributions if c.get("name") == "penalty.rss_only"]
    
    assert len(rss_contrib) == 1, "Should have RSS_ONLY penalty"
    assert rss_contrib[0]["score"] == rss_penalty


@settings(max_examples=100)
@given(
    regex_pattern=st.sampled_from([r"^\[广告\]", r"^AD:", r"^\[推广\]"]),
)
def test_block_title_regex(regex_pattern: str):
    """
    **Feature: docker-playwright-improvements, Property: Block title regex**
    **Validates: Requirements 8.1**
    
    Property: Titles matching block_title_regex should be BLACKLIST.
    """
    rules = {
        "score_threshold": 18,
        "keywords": {"whitelist": [], "blacklist": [], "topics": {}, "trash": []},
        "weights": {"penalties": {}, "bonuses": {}, "category": {}},
        "block_title_regex": [regex_pattern],
    }
    
    engine = RuleEngine(rules)
    
    # Create title that matches the pattern
    if regex_pattern == r"^\[广告\]":
        title = "[广告] Some product"
    elif regex_pattern == r"^AD:":
        title = "AD: Buy now"
    else:
        title = "[推广] Special offer"
    
    result = engine.score(title=title, text="Content", source_confidence="FULLTEXT_HTTP")
    
    assert result.decision == "BLACKLIST", f"Title matching {regex_pattern} should be blocked"
    assert result.score_total == -999
