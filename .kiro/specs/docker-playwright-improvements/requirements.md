# Requirements Document

## Introduction

本文档定义了 nodeseek-bot 项目的重大改进需求，包括：Docker 基础镜像从 Alpine 迁移到 Debian、集成 Playwright 浏览器支持、修复权限帖和图片处理问题、以及代码质量改进。

## Glossary

- **Playwright**: 微软开发的浏览器自动化库，用于渲染 JavaScript 页面和绕过简单反爬
- **权限帖**: NodeSeek 论坛中需要登录才能查看的帖子
- **Cookie 登录**: 通过携带用户 Cookie 模拟登录状态访问受限内容
- **SSRF**: Server-Side Request Forgery，服务端请求伪造攻击
- **Data URL**: 将二进制数据编码为 base64 的 URL 格式，用于内联图片
- **AppContext**: 应用上下文对象，包含所有运行时依赖
- **RuleEngine**: 规则引擎，负责对帖子内容进行评分和决策

## Requirements

### Requirement 1: Docker 基础镜像迁移

**User Story:** As a system operator, I want the Docker image based on Debian instead of Alpine, so that I can use Playwright browser automation without compatibility issues.

#### Acceptance Criteria

1. WHEN building the Docker image THEN the system SHALL use python:3.11-slim-bookworm as the base image
2. WHEN the container starts THEN the system SHALL have Chromium browser installed and accessible to Playwright
3. WHEN Playwright is used THEN the system SHALL run in headless mode by default
4. WHEN the container runs THEN the system SHALL use a non-root user for security
5. WHEN building the image THEN the system SHALL install all required system dependencies for Playwright

### Requirement 2: Playwright 集成与权限帖处理

**User Story:** As a content aggregator, I want the bot to use Playwright with Cookie authentication to read permission-restricted posts, so that I can aggregate more valuable content.

#### Acceptance Criteria

1. WHEN HTTP fetching detects a login-required page THEN the system SHALL automatically fallback to Playwright browser fetching
2. WHEN Playwright fetches a page THEN the system SHALL inject the configured Cookie header for authentication
3. WHEN Playwright successfully fetches content THEN the system SHALL extract text and images using the same parser as HTTP fetching
4. WHEN Playwright encounters an antibot challenge THEN the system SHALL disable fulltext fetching and send an alert
5. WHEN ALLOW_BROWSER_FALLBACK is true THEN the system SHALL enable Playwright fallback by default in Docker

### Requirement 3: 图片处理修复

**User Story:** As a content consumer, I want the bot to correctly download and summarize images from posts, so that I can get complete information including visual content.

#### Acceptance Criteria

1. WHEN downloading images THEN the system SHALL handle both absolute and relative URLs correctly
2. WHEN downloading images THEN the system SHALL follow HTTP redirects up to 5 hops
3. WHEN downloading images THEN the system SHALL respect the configured byte limits per image and total
4. WHEN downloading images from NodeSeek THEN the system SHALL send the Cookie header for authenticated access
5. WHEN an image download fails THEN the system SHALL log the error and continue with remaining images
6. WHEN extracting image URLs from HTML THEN the system SHALL handle data-src, srcset, and lazy-loading attributes
7. WHEN the image MIME type cannot be determined THEN the system SHALL attempt to detect it from content bytes

### Requirement 4: 类型安全改进

**User Story:** As a developer, I want explicit type declarations for dynamic attributes, so that I can catch type errors during development.

#### Acceptance Criteria

1. WHEN AppContext is defined THEN the system SHALL declare _tasks as an explicit typed attribute
2. WHEN functions return optional values THEN the system SHALL use explicit Optional type hints
3. WHEN dataclasses have list fields THEN the system SHALL use field(default_factory=list) instead of mutable defaults

### Requirement 5: 代码重复消除

**User Story:** As a developer, I want common fetcher logic extracted to shared utilities, so that I can maintain code more easily.

#### Acceptance Criteria

1. WHEN HTTP and Browser fetchers process HTML THEN the system SHALL use a shared post-processing function
2. WHEN building ContentResult THEN the system SHALL use a shared factory function
3. WHEN detecting antibot or login-required pages THEN the system SHALL use the same detection logic in both fetchers

### Requirement 6: 配置外部化

**User Story:** As an operator, I want hardcoded values moved to configuration, so that I can tune system behavior without code changes.

#### Acceptance Criteria

1. WHEN the auto-filter minimum labels threshold is needed THEN the system SHALL read it from AUTO_FILTER_MIN_LABELS environment variable
2. WHEN AUTO_FILTER_MIN_LABELS is not set THEN the system SHALL default to 100
3. WHEN penalty regex patterns are needed THEN the system SHALL read them from rules.yaml penalty_patterns section
4. WHEN penalty_patterns is not configured THEN the system SHALL use sensible default patterns

### Requirement 7: 安全增强

**User Story:** As a security-conscious operator, I want enhanced protection against SSRF and credential leakage, so that the system is more secure.

#### Acceptance Criteria

1. WHEN logging HTTP requests THEN the system SHALL redact Cookie values from log output
2. WHEN downloading images THEN the system SHALL block requests to private IP ranges resolved via DNS
3. WHEN downloading images THEN the system SHALL enforce a maximum redirect count of 5
4. WHEN Playwright navigates to a URL THEN the system SHALL validate the URL scheme is http or https

### Requirement 8: 测试覆盖

**User Story:** As a developer, I want comprehensive tests for core modules, so that I can refactor with confidence.

#### Acceptance Criteria

1. WHEN testing RuleEngine THEN the system SHALL verify blacklist/whitelist/scoring logic with property-based tests
2. WHEN testing image download THEN the system SHALL verify URL validation and byte limit enforcement
3. WHEN testing HTML parsing THEN the system SHALL verify image URL extraction from various HTML patterns
4. WHEN testing configuration THEN the system SHALL verify environment variable loading and defaults
