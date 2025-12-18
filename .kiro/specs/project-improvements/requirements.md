# Requirements Document

## Introduction

本文档定义了 nodeseek-bot 项目的改进需求，旨在提升代码质量、可维护性和系统健壮性。改进分为三个优先级：P0（必须）、P1（重要）、P2（可选）。

## Glossary

- **RuleEngine**: 规则引擎，负责对帖子内容进行评分和决策
- **ScoreResult**: 评分结果，包含总分、决策和解释信息
- **Fingerprint**: 指纹，用于帖子去重的 URL 哈希
- **AutoFilter**: 自动过滤，基于用户标注数据自动调整推送阈值
- **Backoff**: 退避策略，失败后延迟重试的机制

## Requirements

### Requirement 1 (P0)

**User Story:** As a developer, I want comprehensive unit tests for the rule engine, so that I can confidently modify scoring logic without breaking existing behavior.

#### Acceptance Criteria

1. WHEN the RuleEngine receives a post with a blacklist keyword THEN the system SHALL return a BLACKLIST decision with score -999
2. WHEN the RuleEngine receives a post with a whitelist keyword THEN the system SHALL return a WHITELIST decision with score 999
3. WHEN the RuleEngine receives a post matching a block_title_regex pattern THEN the system SHALL return a BLACKLIST decision
4. WHEN the RuleEngine calculates category scores THEN the system SHALL sum all matching category weights correctly
5. WHEN the RuleEngine applies source_confidence factor THEN the system SHALL multiply raw_score by the confidence factor before adding penalties
6. WHEN the RuleEngine evaluates length penalties THEN the system SHALL apply too_short penalty only when text length is below very_short_chars threshold

### Requirement 2 (P0)

**User Story:** As a developer, I want hardcoded regex patterns moved to configuration, so that I can adjust content filtering rules without code changes.

#### Acceptance Criteria

1. WHEN loading rules from rules.yaml THEN the system SHALL read clickbait patterns from the configuration file
2. WHEN loading rules from rules.yaml THEN the system SHALL read emotional/quarrel patterns from the configuration file
3. WHEN loading rules from rules.yaml THEN the system SHALL read repost hint patterns from the configuration file
4. WHEN a pattern is missing from configuration THEN the system SHALL use sensible default patterns

### Requirement 3 (P1)

**User Story:** As an operator, I want a lower threshold for auto-filter activation, so that the system can start learning from fewer labeled samples.

#### Acceptance Criteria

1. WHEN the label count reaches the configurable minimum THEN the system SHALL activate auto-filter threshold calculation
2. WHEN AUTO_FILTER_MIN_LABELS environment variable is set THEN the system SHALL use that value as the activation threshold
3. WHEN AUTO_FILTER_MIN_LABELS is not set THEN the system SHALL default to 100 labels

### Requirement 4 (P1)

**User Story:** As an operator, I want AI summarization failures to be retried automatically, so that temporary API issues don't cause permanent data loss.

#### Acceptance Criteria

1. WHEN an AI summarization fails THEN the system SHALL mark the post for retry instead of skipping permanently
2. WHEN a post has failed AI summarization THEN the system SHALL retry up to AI_MAX_SUMMARY_RETRIES times
3. WHEN retrying AI summarization THEN the system SHALL apply exponential backoff between attempts
4. WHEN max retries are exhausted THEN the system SHALL proceed with scoring using RSS-only content

### Requirement 5 (P1)

**User Story:** As an operator, I want to query fingerprint status via Telegram commands, so that I can debug duplicate detection issues.

#### Acceptance Criteria

1. WHEN an admin sends /fingerprint <url> command THEN the system SHALL return the fingerprint record for that URL
2. WHEN querying a fingerprint THEN the system SHALL display last_seen_at, last_processed_at, and last_decision fields
3. WHEN the URL has no fingerprint record THEN the system SHALL respond with "未找到记录"

### Requirement 6 (P2)

**User Story:** As a developer, I want proper database migration versioning, so that schema changes are tracked and applied safely.

#### Acceptance Criteria

1. WHEN the database is initialized THEN the system SHALL create a schema_version table
2. WHEN a new migration is available THEN the system SHALL apply it in order
3. WHEN a migration fails THEN the system SHALL rollback and report the error
4. WHEN checking migration status THEN the system SHALL log the current schema version

### Requirement 7 (P2)

**User Story:** As an operator, I want detailed statistics via Telegram commands, so that I can monitor system performance without accessing the server.

#### Acceptance Criteria

1. WHEN an admin sends /stats command THEN the system SHALL return processing statistics for the last 24 hours
2. WHEN displaying stats THEN the system SHALL include posts_discovered, posts_processed, notifications_sent, and notifications_ignored counts
3. WHEN displaying stats THEN the system SHALL include average AI latency and success rate
