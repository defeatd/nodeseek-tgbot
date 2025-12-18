# Implementation Plan

- [-] 1. Set up testing infrastructure



  - [x] 1.1 Create tests directory and pytest configuration



    - Create `tests/` directory structure
    - Create `tests/conftest.py` with shared fixtures
    - Create `pytest.ini` or `pyproject.toml` pytest section
    - Add pytest and hypothesis to requirements-dev.txt
    - _Requirements: 1.1-1.6_
  - [ ]* 1.2 Write property test for blacklist keyword decision
    - **Property 1: Blacklist keyword triggers BLACKLIST decision**
    - **Validates: Requirements 1.1**
  - [ ]* 1.3 Write property test for whitelist keyword decision
    - **Property 2: Whitelist keyword triggers WHITELIST decision**
    - **Validates: Requirements 1.2**
  - [ ]* 1.4 Write property test for block title regex decision
    - **Property 3: Block title regex triggers BLACKLIST decision**
    - **Validates: Requirements 1.3**
  - [ ]* 1.5 Write property test for category score summation
    - **Property 4: Category score summation correctness**
    - **Validates: Requirements 1.4**
  - [ ]* 1.6 Write property test for confidence factor application
    - **Property 5: Confidence factor application order**
    - **Validates: Requirements 1.5**
  - [ ]* 1.7 Write property test for length penalty threshold
    - **Property 6: Length penalty threshold correctness**
    - **Validates: Requirements 1.6**

- [ ] 2. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 3. Externalize hardcoded regex patterns to configuration
  - [ ] 3.1 Update rules.yaml with penalty_patterns configuration
    - Add penalty_patterns section with clickbait, emotional_or_quarrel, repost_hint patterns
    - _Requirements: 2.1, 2.2, 2.3_
  - [ ] 3.2 Modify RuleEngine to read patterns from configuration
    - Update `_compile()` to load penalty_patterns
    - Update `score()` to use configured patterns instead of hardcoded regex
    - Implement fallback to default patterns when config is missing
    - _Requirements: 2.1, 2.2, 2.3, 2.4_
  - [ ]* 3.3 Write unit tests for configuration loading
    - Test patterns loaded from config
    - Test fallback to defaults
    - _Requirements: 2.1, 2.2, 2.3, 2.4_

- [ ] 4. Implement configurable auto-filter threshold
  - [ ] 4.1 Add AUTO_FILTER_MIN_LABELS to config
    - Add environment variable and config field
    - Set default value to 100
    - _Requirements: 3.2, 3.3_
  - [ ] 4.2 Update pipeline to use configurable threshold
    - Replace hardcoded `_MIN_LABELS_TO_AUTOFILTER` with config value
    - _Requirements: 3.1_
  - [ ]* 4.3 Write property test for auto-filter activation threshold
    - **Property 7: Auto-filter activation threshold**
    - **Validates: Requirements 3.1**

- [ ] 5. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 6. Implement AI summarization retry mechanism
  - [ ] 6.1 Add retry-related configuration options
    - Add AI_MAX_SUMMARY_RETRIES (default 3)
    - Add AI_RETRY_BACKOFF_BASE (default 60)
    - _Requirements: 4.2, 4.3_
  - [ ] 6.2 Extend posts table with retry tracking fields
    - Add ai_retry_count column
    - Add ai_retry_after column
    - Update _ensure_columns() migration
    - _Requirements: 4.1_
  - [ ] 6.3 Add storage methods for retry tracking
    - Implement get_ai_retry_count()
    - Implement increment_ai_retry_count()
    - Implement set_retry_after()
    - Implement reset_ai_retry_count()
    - _Requirements: 4.1, 4.2_
  - [ ] 6.4 Update process_one() with retry logic
    - Check retry count before AI call
    - Apply exponential backoff on failure
    - Fall back to RSS-only scoring after max retries
    - _Requirements: 4.1, 4.2, 4.3, 4.4_
  - [ ]* 6.5 Write property test for retry count limit
    - **Property 8: AI retry count limit**
    - **Validates: Requirements 4.2**
  - [ ]* 6.6 Write unit tests for retry mechanism
    - Test retry count increment
    - Test backoff calculation
    - Test fallback after max retries
    - _Requirements: 4.1, 4.2, 4.3, 4.4_

- [ ] 7. Implement fingerprint query command
  - [ ] 7.1 Add get_fingerprint_by_url() to storage
    - Implement URL canonicalization and hash lookup
    - Return FingerprintRow dataclass
    - _Requirements: 5.1, 5.2_
  - [ ] 7.2 Add /fingerprint command handler
    - Parse URL argument
    - Query fingerprint record
    - Format and return response with last_seen_at, last_processed_at, last_decision
    - Handle missing record case
    - _Requirements: 5.1, 5.2, 5.3_
  - [ ]* 7.3 Write unit tests for fingerprint command
    - Test successful query
    - Test missing record response
    - _Requirements: 5.1, 5.2, 5.3_

- [ ] 8. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 9. Implement database migration versioning (P2)
  - [ ] 9.1 Create migrations module
    - Create `nodeseek_bot/storage/migrations.py`
    - Define Migration dataclass
    - Implement schema_migrations table creation
    - _Requirements: 6.1_
  - [ ] 9.2 Implement migration runner
    - Implement get_current_version()
    - Implement apply_migration() with rollback support
    - Implement run_pending_migrations()
    - _Requirements: 6.2, 6.3, 6.4_
  - [ ] 9.3 Integrate migrations into Storage.connect()
    - Call run_pending_migrations() after schema creation
    - Log current schema version
    - _Requirements: 6.4_
  - [ ]* 9.4 Write property test for migration ordering
    - **Property 9: Migration ordering**
    - **Validates: Requirements 6.2**
  - [ ]* 9.5 Write unit tests for migration system
    - Test migration application
    - Test rollback on failure
    - Test version tracking
    - _Requirements: 6.1, 6.2, 6.3, 6.4_

- [ ] 10. Implement stats command (P2)
  - [ ] 10.1 Add get_stats_24h() to storage
    - Query posts_discovered, posts_processed counts
    - Query notifications_sent, notifications_ignored counts
    - Calculate AI call stats from metrics or logs
    - _Requirements: 7.1, 7.2, 7.3_
  - [ ] 10.2 Add /stats command handler
    - Query 24h statistics
    - Format response with all required metrics
    - _Requirements: 7.1, 7.2, 7.3_
  - [ ]* 10.3 Write unit tests for stats command
    - Test stats calculation
    - Test response format
    - _Requirements: 7.1, 7.2, 7.3_

- [ ] 11. Final Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.
