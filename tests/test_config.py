"""Property-based tests for configuration loading.

Tests for environment variable reading and default values.
"""
from __future__ import annotations

import os
from unittest.mock import patch

from hypothesis import given, settings, assume
from hypothesis import strategies as st

from nodeseek_bot.config import load_config, _env_int


# ============================================================================
# Property 11: Config reading from environment
# ============================================================================

@settings(max_examples=100)
@given(
    value=st.integers(min_value=1, max_value=10000),
)
def test_auto_filter_min_labels_from_env(value: int):
    """
    **Feature: docker-playwright-improvements, Property 11: Config reading from environment**
    **Validates: Requirements 6.1**
    
    Property: For any value of AUTO_FILTER_MIN_LABELS environment variable,
    the config SHALL reflect that value.
    """
    env_vars = {
        "BOT_TOKEN": "test_token",
        "AUTO_FILTER_MIN_LABELS": str(value),
    }
    
    with patch.dict(os.environ, env_vars, clear=False):
        config = load_config()
        assert config.auto_filter_min_labels == value, \
            f"Expected {value}, got {config.auto_filter_min_labels}"


def test_auto_filter_min_labels_default():
    """
    **Feature: docker-playwright-improvements, Property 11: Config reading from environment**
    **Validates: Requirements 6.2**
    
    Property: When AUTO_FILTER_MIN_LABELS is not set, the system SHALL default to 100.
    """
    # Remove the env var if it exists
    env_vars = {
        "BOT_TOKEN": "test_token",
    }
    
    # Clear AUTO_FILTER_MIN_LABELS if set
    env_to_clear = ["AUTO_FILTER_MIN_LABELS"]
    
    with patch.dict(os.environ, env_vars, clear=False):
        # Remove the specific env var
        for key in env_to_clear:
            os.environ.pop(key, None)
        
        config = load_config()
        assert config.auto_filter_min_labels == 100, \
            f"Expected default 100, got {config.auto_filter_min_labels}"


@settings(max_examples=50)
@given(
    value=st.integers(min_value=0, max_value=100000),
)
def test_env_int_parsing(value: int):
    """
    **Feature: docker-playwright-improvements, Property 11: Config reading from environment**
    **Validates: Requirements 6.1**
    
    Property: _env_int should correctly parse any valid integer string from environment.
    """
    with patch.dict(os.environ, {"TEST_INT": str(value)}, clear=False):
        result = _env_int("TEST_INT", 0)
        assert result == value, f"Expected {value}, got {result}"


def test_env_int_default_fallback():
    """
    **Feature: docker-playwright-improvements, Property 11: Config reading from environment**
    **Validates: Requirements 6.2**
    
    Property: _env_int should return default when env var is not set.
    """
    # Ensure the env var doesn't exist
    os.environ.pop("NONEXISTENT_VAR", None)
    
    result = _env_int("NONEXISTENT_VAR", 42)
    assert result == 42, f"Expected default 42, got {result}"


# ============================================================================
# Property 12: Penalty patterns from config
# ============================================================================

from nodeseek_bot.rules.engine import RuleEngine, _DEFAULT_PENALTY_PATTERNS


@settings(max_examples=100)
@given(
    clickbait_patterns=st.lists(st.text(min_size=1, max_size=10), min_size=1, max_size=5),
    emotional_patterns=st.lists(st.text(min_size=1, max_size=10), min_size=1, max_size=5),
    repost_patterns=st.lists(st.text(min_size=1, max_size=10), min_size=1, max_size=5),
)
def test_penalty_patterns_from_config(
    clickbait_patterns: list[str],
    emotional_patterns: list[str],
    repost_patterns: list[str],
):
    """
    **Feature: docker-playwright-improvements, Property 12: Penalty patterns from config**
    **Validates: Requirements 6.3**
    
    Property: For any penalty_patterns configuration in rules.yaml,
    the RuleEngine SHALL use those patterns for scoring.
    """
    rules = {
        "score_threshold": 18,
        "penalty_patterns": {
            "clickbait": clickbait_patterns,
            "emotional_or_quarrel": emotional_patterns,
            "repost_hint": repost_patterns,
        },
        "weights": {
            "penalties": {
                "clickbait": -8,
                "emotional_or_quarrel": -10,
                "repeated_or_repost_hint": -6,
            }
        },
    }
    
    engine = RuleEngine(rules)
    
    # Verify the patterns are loaded correctly
    assert engine._compiled.penalty_patterns["clickbait"] == clickbait_patterns
    assert engine._compiled.penalty_patterns["emotional_or_quarrel"] == emotional_patterns
    assert engine._compiled.penalty_patterns["repost_hint"] == repost_patterns


def test_penalty_patterns_default_fallback():
    """
    **Feature: docker-playwright-improvements, Property 12: Penalty patterns from config**
    **Validates: Requirements 6.4**
    
    Property: When penalty_patterns is not configured, the system SHALL use sensible default patterns.
    """
    # Rules without penalty_patterns
    rules = {
        "score_threshold": 18,
        "weights": {
            "penalties": {
                "clickbait": -8,
                "emotional_or_quarrel": -10,
                "repeated_or_repost_hint": -6,
            }
        },
    }
    
    engine = RuleEngine(rules)
    
    # Should use default patterns
    assert engine._compiled.penalty_patterns["clickbait"] == _DEFAULT_PENALTY_PATTERNS["clickbait"]
    assert engine._compiled.penalty_patterns["emotional_or_quarrel"] == _DEFAULT_PENALTY_PATTERNS["emotional_or_quarrel"]
    assert engine._compiled.penalty_patterns["repost_hint"] == _DEFAULT_PENALTY_PATTERNS["repost_hint"]


def test_penalty_patterns_partial_config():
    """
    **Feature: docker-playwright-improvements, Property 12: Penalty patterns from config**
    **Validates: Requirements 6.4**
    
    Property: When only some penalty_patterns are configured, 
    missing ones SHALL fall back to defaults.
    """
    custom_clickbait = ["自定义", "测试"]
    
    rules = {
        "score_threshold": 18,
        "penalty_patterns": {
            "clickbait": custom_clickbait,
            # emotional_or_quarrel and repost_hint not specified
        },
        "weights": {
            "penalties": {
                "clickbait": -8,
                "emotional_or_quarrel": -10,
                "repeated_or_repost_hint": -6,
            }
        },
    }
    
    engine = RuleEngine(rules)
    
    # Custom patterns should be used
    assert engine._compiled.penalty_patterns["clickbait"] == custom_clickbait
    # Missing patterns should fall back to defaults
    assert engine._compiled.penalty_patterns["emotional_or_quarrel"] == _DEFAULT_PENALTY_PATTERNS["emotional_or_quarrel"]
    assert engine._compiled.penalty_patterns["repost_hint"] == _DEFAULT_PENALTY_PATTERNS["repost_hint"]


@settings(max_examples=50)
@given(
    pattern=st.sampled_from(["震惊", "必看", "速看"]),
)
def test_clickbait_pattern_triggers_penalty(pattern: str):
    """
    **Feature: docker-playwright-improvements, Property 12: Penalty patterns from config**
    **Validates: Requirements 6.3**
    
    Property: When a title contains a clickbait pattern, the scoring should apply the penalty.
    """
    rules = {
        "score_threshold": 18,
        "penalty_patterns": {
            "clickbait": [pattern],
            "emotional_or_quarrel": [],
            "repost_hint": [],
        },
        "weights": {
            "penalties": {
                "clickbait": -8,
            }
        },
    }
    
    engine = RuleEngine(rules)
    
    # Title containing the pattern should trigger penalty
    result = engine.score(title=f"这是一个{pattern}的标题", text="正文内容", source_confidence="FULLTEXT_HTTP")
    
    # Check that clickbait penalty was applied
    contributions = result.explain.get("contributions", [])
    clickbait_contrib = [c for c in contributions if c.get("name") == "penalty.clickbait"]
    
    assert len(clickbait_contrib) == 1, f"Expected clickbait penalty for pattern '{pattern}'"
    assert clickbait_contrib[0]["score"] == -8


@settings(max_examples=50)
@given(
    pattern=st.sampled_from(["对线", "别杠", "垃圾", "引战"]),
)
def test_emotional_pattern_triggers_penalty(pattern: str):
    """
    **Feature: docker-playwright-improvements, Property 12: Penalty patterns from config**
    **Validates: Requirements 6.3**
    
    Property: When text contains an emotional/quarrel pattern, the scoring should apply the penalty.
    """
    rules = {
        "score_threshold": 18,
        "penalty_patterns": {
            "clickbait": [],
            "emotional_or_quarrel": [pattern],
            "repost_hint": [],
        },
        "weights": {
            "penalties": {
                "emotional_or_quarrel": -10,
            }
        },
    }
    
    engine = RuleEngine(rules)
    
    # Text containing the pattern should trigger penalty
    result = engine.score(title="普通标题", text=f"这是一个包含{pattern}的内容", source_confidence="FULLTEXT_HTTP")
    
    # Check that emotional penalty was applied
    contributions = result.explain.get("contributions", [])
    emotional_contrib = [c for c in contributions if c.get("name") == "penalty.emotional_or_quarrel"]
    
    assert len(emotional_contrib) == 1, f"Expected emotional penalty for pattern '{pattern}'"
    assert emotional_contrib[0]["score"] == -10


@settings(max_examples=50)
@given(
    pattern=st.sampled_from(["转载", "搬运", "转发"]),
)
def test_repost_pattern_triggers_penalty(pattern: str):
    """
    **Feature: docker-playwright-improvements, Property 12: Penalty patterns from config**
    **Validates: Requirements 6.3**
    
    Property: When text contains a repost hint pattern, the scoring should apply the penalty.
    """
    rules = {
        "score_threshold": 18,
        "penalty_patterns": {
            "clickbait": [],
            "emotional_or_quarrel": [],
            "repost_hint": [pattern],
        },
        "weights": {
            "penalties": {
                "repeated_or_repost_hint": -6,
            }
        },
    }
    
    engine = RuleEngine(rules)
    
    # Text containing the pattern should trigger penalty
    result = engine.score(title="普通标题", text=f"这是一个{pattern}的内容", source_confidence="FULLTEXT_HTTP")
    
    # Check that repost penalty was applied
    contributions = result.explain.get("contributions", [])
    repost_contrib = [c for c in contributions if c.get("name") == "penalty.repost"]
    
    assert len(repost_contrib) == 1, f"Expected repost penalty for pattern '{pattern}'"
    assert repost_contrib[0]["score"] == -6


# ============================================================================
# Unit tests for configuration loading helpers
# ============================================================================

from nodeseek_bot.config import _env_str, _env_bool


def test_env_str_reads_value():
    """
    **Feature: docker-playwright-improvements, Unit test: _env_str**
    **Validates: Requirements 8.4**
    
    Test that _env_str correctly reads string values from environment.
    """
    with patch.dict(os.environ, {"TEST_STR": "hello_world"}, clear=False):
        result = _env_str("TEST_STR", "default")
        assert result == "hello_world"


def test_env_str_default_fallback():
    """
    **Feature: docker-playwright-improvements, Unit test: _env_str**
    **Validates: Requirements 8.4**
    
    Test that _env_str returns default when env var is not set.
    """
    os.environ.pop("NONEXISTENT_STR_VAR", None)
    result = _env_str("NONEXISTENT_STR_VAR", "default_value")
    assert result == "default_value"


def test_env_str_raises_without_default():
    """
    **Feature: docker-playwright-improvements, Unit test: _env_str**
    **Validates: Requirements 8.4**
    
    Test that _env_str raises RuntimeError when env var is missing and no default.
    """
    import pytest
    os.environ.pop("MISSING_REQUIRED_VAR", None)
    
    with pytest.raises(RuntimeError, match="Missing required env"):
        _env_str("MISSING_REQUIRED_VAR")


@settings(max_examples=50)
@given(
    value=st.sampled_from(["1", "true", "yes", "y", "on", "TRUE", "True", "YES", "ON"]),
)
def test_env_bool_truthy_values(value: str):
    """
    **Feature: docker-playwright-improvements, Unit test: _env_bool**
    **Validates: Requirements 8.4**
    
    Test that _env_bool correctly parses truthy values.
    """
    with patch.dict(os.environ, {"TEST_BOOL": value}, clear=False):
        result = _env_bool("TEST_BOOL", False)
        assert result is True, f"'{value}' should be parsed as True"


@settings(max_examples=50)
@given(
    value=st.sampled_from(["0", "false", "no", "n", "off", "FALSE", "False", "NO", "OFF", "random"]),
)
def test_env_bool_falsy_values(value: str):
    """
    **Feature: docker-playwright-improvements, Unit test: _env_bool**
    **Validates: Requirements 8.4**
    
    Test that _env_bool correctly parses falsy values.
    """
    with patch.dict(os.environ, {"TEST_BOOL": value}, clear=False):
        result = _env_bool("TEST_BOOL", True)
        assert result is False, f"'{value}' should be parsed as False"


def test_env_bool_default_fallback():
    """
    **Feature: docker-playwright-improvements, Unit test: _env_bool**
    **Validates: Requirements 8.4**
    
    Test that _env_bool returns default when env var is not set.
    """
    os.environ.pop("NONEXISTENT_BOOL_VAR", None)
    
    assert _env_bool("NONEXISTENT_BOOL_VAR", True) is True
    assert _env_bool("NONEXISTENT_BOOL_VAR", False) is False


def test_load_config_required_fields():
    """
    **Feature: docker-playwright-improvements, Unit test: load_config**
    **Validates: Requirements 8.4**
    
    Test that load_config creates a valid Config object with required fields.
    """
    env_vars = {
        "BOT_TOKEN": "test_token_12345",
    }
    
    with patch.dict(os.environ, env_vars, clear=False):
        config = load_config()
        
        # Check required field
        assert config.bot_token == "test_token_12345"
        
        # Check some defaults
        assert config.auto_filter_min_labels == 100
        assert config.rss_interval_seconds == 60
        assert config.fulltext_enabled is True
        assert config.allow_browser_fallback is True
