# Design Document

## Overview

本设计文档描述 nodeseek-bot 项目的重大改进方案，包括：
1. Docker 基础镜像从 Alpine 迁移到 Debian，集成 Playwright
2. 实现权限帖的 Cookie 认证抓取
3. 修复图片下载和处理问题
4. 代码质量改进（类型安全、去重、配置外部化、安全增强）
5. 添加测试覆盖

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         Docker Container (Debian)                        │
├─────────────────────────────────────────────────────────────────────────┤
│  System Layer                                                            │
│  ├── Python 3.11                                                         │
│  ├── Chromium Browser (Playwright)                                       │
│  └── System Dependencies (libglib, libnss, etc.)                        │
├─────────────────────────────────────────────────────────────────────────┤
│  Application Layer                                                       │
│  ├── crawler/                                                            │
│  │   ├── common.py        [新增] 共享的 HTML 处理逻辑                    │
│  │   ├── http_fetcher.py  [修改] 使用共享逻辑                            │
│  │   ├── browser_fetcher.py [修改] 使用共享逻辑                          │
│  │   └── service.py       [修改] 改进 fallback 逻辑                      │
│  ├── media/                                                              │
│  │   └── images.py        [修改] 修复 URL 解析、MIME 检测                │
│  ├── rules/                                                              │
│  │   └── engine.py        [修改] 配置化 penalty patterns                 │
│  ├── jobs/                                                               │
│  │   └── pipeline.py      [修改] 配置化阈值、显式类型                    │
│  ├── config.py            [修改] 新增配置项                              │
│  └── utils.py             [修改] 添加日志脱敏工具                        │
├─────────────────────────────────────────────────────────────────────────┤
│  Tests                                                                   │
│  ├── test_rule_engine.py  [新增]                                         │
│  ├── test_images.py       [新增]                                         │
│  ├── test_parser.py       [新增]                                         │
│  └── conftest.py          [新增]                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

## Components and Interfaces

### 1. Dockerfile 重构

**文件**: `Dockerfile`

**变更**:
- 基础镜像从 `python:3.11-alpine` 改为 `python:3.11-slim-bookworm`
- 安装 Playwright 及其依赖
- 预安装 Chromium 浏览器
- 保持非 root 用户运行

```dockerfile
FROM python:3.11-slim-bookworm AS runtime

# Install Playwright dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 libnss3 libnspr4 libdbus-1-3 libatk1.0-0 \
    libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 libxcomposite1 \
    libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2 libpango-1.0-0 \
    libcairo2 libatspi2.0-0 libx11-xcb1 \
    && rm -rf /var/lib/apt/lists/*

# Install Playwright and browsers
RUN pip install playwright && playwright install chromium
```

### 2. 共享 HTML 处理模块

**新增文件**: `nodeseek_bot/crawler/common.py`

```python
from dataclasses import dataclass
from nodeseek_bot.storage.types import ContentResult
from nodeseek_bot.crawler.parser import (
    detect_antibot,
    detect_login_required,
    extract_image_urls_from_html,
    extract_main_text,
)
from nodeseek_bot.utils import collapse_ws, now_utc, sha256_hex

@dataclass
class ProcessedContent:
    text: str
    html: str
    image_urls: list[str]
    is_antibot: bool
    is_login_required: bool

def process_html(html: str, base_url: str) -> ProcessedContent:
    """Shared HTML processing logic for both HTTP and Browser fetchers."""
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
    """Build ContentResult from processed HTML."""
    return ContentResult(
        content_text=processed.text,
        content_html=processed.html,
        content_hash=sha256_hex(processed.text) if processed.text else None,
        content_len=len(processed.text),
        fetched_at=now_utc(),
        source_confidence=source_confidence,
        image_urls=processed.image_urls,
    )
```

### 3. 图片处理修复

**修改文件**: `nodeseek_bot/media/images.py`

**变更**:
1. 添加 MIME 类型魔数检测
2. 修复相对 URL 解析
3. 增强重定向处理
4. 改进错误处理

```python
# 新增 MIME 魔数检测
_MIME_SIGNATURES = {
    b'\xff\xd8\xff': 'image/jpeg',
    b'\x89PNG\r\n\x1a\n': 'image/png',
    b'GIF87a': 'image/gif',
    b'GIF89a': 'image/gif',
    b'RIFF': 'image/webp',  # 需要进一步检查 WEBP
}

def _detect_mime_from_bytes(content: bytes) -> str | None:
    """Detect MIME type from file magic bytes."""
    for sig, mime in _MIME_SIGNATURES.items():
        if content.startswith(sig):
            if mime == 'image/webp' and b'WEBP' not in content[:12]:
                continue
            return mime
    return None

def _guess_mime_type(url: str, content_type: str | None, content: bytes | None = None) -> str:
    """Enhanced MIME type detection with fallback to magic bytes."""
    # 1. Try Content-Type header
    ct = (content_type or "").split(";")[0].strip().lower()
    if ct.startswith("image/"):
        return ct
    
    # 2. Try URL extension
    guess, _ = mimetypes.guess_type(url)
    if guess and guess.startswith("image/"):
        return guess
    
    # 3. Try magic bytes
    if content:
        detected = _detect_mime_from_bytes(content)
        if detected:
            return detected
    
    return "application/octet-stream"
```

### 4. AppContext 类型改进

**修改文件**: `nodeseek_bot/jobs/pipeline.py`

```python
from dataclasses import dataclass, field
from typing import List
import asyncio

@dataclass
class AppContext:
    config: Config
    storage: Storage
    rss: AsyncRssPoller
    crawler: CrawlerService
    ai: OpenAICompatClient
    rules: RuleEngine
    metrics: Metrics
    runtime_stats: RuntimeStats
    html_limiter: MinIntervalLimiter
    paused: bool = False
    _tasks: List[asyncio.Task] = field(default_factory=list)  # 显式声明
```

### 5. 配置外部化

**修改文件**: `nodeseek_bot/config.py`

```python
@dataclass(frozen=True)
class Config:
    # ... existing fields ...
    
    # Auto-filter
    auto_filter_min_labels: int
    
    # ... in load_config() ...
    auto_filter_min_labels=_env_int("AUTO_FILTER_MIN_LABELS", 100),
```

**修改文件**: `rules/rules.yaml`

```yaml
# 新增 penalty_patterns 配置
penalty_patterns:
  clickbait:
    - "震惊"
    - "必看"
    - "不看后悔"
    - "速看"
    - "重磅"
  emotional_or_quarrel:
    - "对线"
    - "别杠"
    - "喷"
    - "垃圾"
    - "傻"
    - "滚"
    - "引战"
  repost_hint:
    - "转载"
    - "搬运"
    - "转发"
```

### 6. 安全增强

**修改文件**: `nodeseek_bot/utils.py`

```python
import re

_COOKIE_PATTERN = re.compile(r'(Cookie:\s*)[^\r\n]+', re.IGNORECASE)
_COOKIE_HEADER_PATTERN = re.compile(r"('Cookie':\s*')[^']+(')", re.IGNORECASE)

def redact_cookies(text: str) -> str:
    """Redact Cookie values from log output."""
    text = _COOKIE_PATTERN.sub(r'\1[REDACTED]', text)
    text = _COOKIE_HEADER_PATTERN.sub(r'\1[REDACTED]\2', text)
    return text
```

**修改文件**: `nodeseek_bot/media/images.py`

```python
MAX_REDIRECTS = 5

async def download_images_as_data_urls(...) -> list[ImageData]:
    # 使用 httpx 的 max_redirects 参数
    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=True,
        max_redirects=MAX_REDIRECTS,
        limits=limits
    ) as client:
        ...
```

## Data Models

### ProcessedContent (新增)

```python
@dataclass
class ProcessedContent:
    text: str
    html: str
    image_urls: list[str]
    is_antibot: bool
    is_login_required: bool
```

### Config 扩展

```python
@dataclass(frozen=True)
class Config:
    # ... existing fields ...
    auto_filter_min_labels: int  # 新增
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: HTTP fallback to Playwright on login-required
*For any* HTTP fetch that returns a login-required page, the CrawlerService SHALL attempt a Playwright fetch if ALLOW_BROWSER_FALLBACK is true
**Validates: Requirements 2.1**

### Property 2: Cookie injection in Playwright
*For any* Playwright page navigation, the configured Cookie header SHALL be included in the request headers
**Validates: Requirements 2.2**

### Property 3: Parser consistency between fetchers
*For any* HTML content, the text and image URLs extracted by HTTP fetcher and Browser fetcher SHALL be identical
**Validates: Requirements 2.3**

### Property 4: URL resolution correctness
*For any* base URL and image URL (absolute or relative), the resolved URL SHALL be a valid absolute URL
**Validates: Requirements 3.1**

### Property 5: Redirect limit enforcement
*For any* image download with more than 5 redirects, the download SHALL fail gracefully
**Validates: Requirements 3.2**

### Property 6: Byte limit enforcement
*For any* image download, if the image size exceeds max_bytes_per_image or total exceeds max_total_bytes, the download SHALL be stopped
**Validates: Requirements 3.3**

### Property 7: Cookie sent for NodeSeek hosts
*For any* image URL with hostname matching cookie_host_suffixes, the Cookie header SHALL be included in the request
**Validates: Requirements 3.4**

### Property 8: Error resilience in batch download
*For any* batch of image URLs where some fail, the successful downloads SHALL still be returned
**Validates: Requirements 3.5**

### Property 9: Image URL extraction completeness
*For any* HTML containing img tags with src, data-src, or srcset attributes, all image URLs SHALL be extracted
**Validates: Requirements 3.6**

### Property 10: MIME detection from bytes
*For any* image content with valid magic bytes but missing Content-Type header, the MIME type SHALL be correctly detected
**Validates: Requirements 3.7**

### Property 11: Config reading from environment
*For any* value of AUTO_FILTER_MIN_LABELS environment variable, the config SHALL reflect that value
**Validates: Requirements 6.1**

### Property 12: Penalty patterns from config
*For any* penalty_patterns configuration in rules.yaml, the RuleEngine SHALL use those patterns for scoring
**Validates: Requirements 6.3**

### Property 13: Cookie redaction in logs
*For any* log output containing Cookie values, the values SHALL be replaced with [REDACTED]
**Validates: Requirements 7.1**

### Property 14: Private IP blocking
*For any* hostname that resolves to a private IP address, the image download SHALL be blocked
**Validates: Requirements 7.2**

### Property 15: URL scheme validation
*For any* URL with scheme other than http or https, the fetch SHALL be rejected
**Validates: Requirements 7.4**

## Error Handling

### Playwright 错误处理

1. **浏览器启动失败**: 记录错误，禁用 browser fallback，继续使用 HTTP-only
2. **导航超时**: 返回 FetchError(ERROR_TIMEOUT)，触发 fallback 或 RSS-only
3. **Antibot 检测**: 禁用 fulltext，发送告警，切换 RSS-only 模式

### 图片下载错误处理

1. **网络错误**: 记录 debug 日志，跳过该图片，继续处理其他图片
2. **超过大小限制**: 静默跳过，不计入结果
3. **SSRF 检测**: 静默跳过，记录 warning 日志
4. **重定向过多**: 静默跳过，记录 debug 日志

## Testing Strategy

### 测试框架

- **单元测试**: pytest
- **属性测试**: hypothesis
- **配置**: 每个属性测试运行 100 次迭代

### 测试文件结构

```
tests/
├── conftest.py              # 共享 fixtures
├── test_rule_engine.py      # RuleEngine 单元测试和属性测试
├── test_images.py           # 图片下载测试
├── test_parser.py           # HTML 解析测试
├── test_config.py           # 配置加载测试
└── test_utils.py            # 工具函数测试
```

### 属性测试示例

```python
from hypothesis import given, settings
from hypothesis import strategies as st

@settings(max_examples=100)
@given(
    base_url=st.sampled_from(["https://example.com", "https://example.com/path/"]),
    img_url=st.one_of(
        st.just("/image.png"),
        st.just("image.png"),
        st.just("https://cdn.example.com/image.png"),
    )
)
def test_url_resolution_correctness(base_url, img_url):
    """
    **Feature: docker-playwright-improvements, Property 4: URL resolution correctness**
    **Validates: Requirements 3.1**
    """
    from urllib.parse import urljoin, urlparse
    
    resolved = urljoin(base_url, img_url)
    parsed = urlparse(resolved)
    
    assert parsed.scheme in ("http", "https")
    assert parsed.netloc  # Has a host
```

### 单元测试覆盖

1. **RuleEngine**: 黑名单/白名单、评分计算、配置化 patterns
2. **图片下载**: URL 验证、大小限制、Cookie 发送、MIME 检测
3. **HTML 解析**: 各种 img 标签格式、srcset 解析
4. **配置**: 环境变量读取、默认值、新增配置项
