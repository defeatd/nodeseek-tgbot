# Design Document: Image Content Recognition Enhancement

## Overview

本设计文档描述如何增强NodeSeek Bot的图片内容识别功能，确保帖子中的图片信息能够被正确提取、识别并整合到AI总结中。

当前系统已有基础架构：
- `ai/client.py` 中的 `summarize_images()` 方法支持视觉模型调用
- `media/images.py` 中的图片下载功能
- `crawler/parser.py` 中的图片URL提取功能
- `pipeline.py` 中的图片处理流程

主要改进方向：
1. 增强日志和诊断能力，便于排查问题
2. 改进图片提取的覆盖范围
3. 优化图片内容与文字总结的整合
4. 添加配置验证和错误提示

## Architecture

```mermaid
flowchart TD
    A[RSS/Fulltext Fetch] --> B[Extract Image URLs]
    B --> C{Images Found?}
    C -->|No| D[Log: No images]
    C -->|Yes| E[Download Images]
    E --> F{Download Success?}
    F -->|Partial/Full| G[Convert to Data URLs]
    F -->|All Failed| H[Log: Download failures]
    G --> I{Vision Model Configured?}
    I -->|No| J[Log: Vision not available]
    I -->|Yes| K[Call Vision API]
    K --> L{API Success?}
    L -->|Yes| M[Parse Image Summaries]
    L -->|No| N[Log: API error]
    M --> O[Merge with Text Summary]
    O --> P[Render Final Message]
    
    D --> Q[Text-only Summary]
    H --> Q
    J --> Q
    N --> Q
    Q --> P
```

## Components and Interfaces

### 1. Enhanced Image Extraction (`crawler/parser.py`)

现有的 `extract_image_urls_from_html()` 和 `extract_image_urls_from_markdown()` 函数已经支持：
- 标准 `<img src="">` 标签
- 懒加载 `data-src` 属性
- `srcset` 属性
- Markdown `![](url)` 语法

无需修改提取逻辑，但需要增加日志。

### 2. Image Download with Logging (`media/images.py`)

增强 `download_images_as_data_urls()` 函数：
- 记录每个图片的下载状态
- 返回下载统计信息
- 保持现有的安全检查（SSRF防护）

```python
@dataclass(frozen=True)
class ImageDownloadStats:
    total_requested: int
    successful: int
    failed_urls: list[str]
    failed_reasons: list[str]
```

### 3. Vision API Client Enhancement (`ai/client.py`)

增强 `summarize_images()` 方法：
- 添加详细日志
- 验证模型是否支持视觉
- 改进错误处理

### 4. Pipeline Integration (`jobs/pipeline.py`)

改进图片处理流程：
- 在关键步骤添加日志
- 统一图片总结与文字总结的整合逻辑
- 添加配置验证

## Data Models

### ImageDownloadStats

```python
@dataclass(frozen=True)
class ImageDownloadStats:
    total_requested: int      # 请求下载的图片数量
    successful: int           # 成功下载的数量
    failed_urls: list[str]    # 失败的URL列表
    failed_reasons: list[str] # 失败原因列表
```

### SummaryResult (现有，无需修改)

```python
@dataclass(frozen=True)
class SummaryResult:
    model: str
    prompt_version: str
    summary_text: str
    key_points: list[str]
    actions: list[str]
    image_summaries: list[str]  # 图片识别结果
    token_in: int | None
    token_out: int | None
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

Based on the prework analysis, the following properties have been identified:

### Property 1: Image count limiting
*For any* list of image URLs with length N, the download function SHALL process at most 10 images, returning min(N, 10) results.
**Validates: Requirements 1.4**

### Property 2: HTML image extraction completeness
*For any* HTML document containing img tags with src, data-src, or srcset attributes, the extraction function SHALL return all unique image URLs from these attributes.
**Validates: Requirements 5.1, 5.2, 5.3**

### Property 3: Markdown image extraction
*For any* Markdown text containing image syntax `![alt](url)`, the extraction function SHALL return all image URLs.
**Validates: Requirements 5.4**

### Property 4: URL resolution correctness
*For any* relative image URL and base URL, the resolution function SHALL produce a valid absolute URL that combines the base and relative paths correctly.
**Validates: Requirements 5.5**

### Property 5: Config-based skip (disabled flag)
*For any* configuration where image_summary_enabled is False, the system SHALL not attempt to download or process images.
**Validates: Requirements 3.3**

### Property 6: Config-based skip (missing credentials)
*For any* configuration where AI_API_KEY or AI_BASE_URL is empty, the image summarization SHALL be skipped and return an empty list.
**Validates: Requirements 3.2**

### Property 7: Combined summary rendering
*For any* SummaryResult with non-empty image_summaries, the rendered message SHALL contain a "图片识别" section with all image summary items.
**Validates: Requirements 1.2, 4.1**

## Error Handling

### Download Errors
- 网络超时：记录URL和超时时间，继续处理其他图片
- HTTP错误：记录状态码和URL
- 安全拦截（SSRF）：记录被拦截的URL和原因
- 大小超限：记录URL和实际大小

### API Errors
- 模型不支持视觉：记录警告，返回空列表
- API调用失败：记录错误详情，返回空列表
- 响应解析失败：记录原始响应，尝试降级处理

### Configuration Errors
- 缺少API配置：跳过图片总结，记录原因
- 功能禁用：静默跳过，不记录

## Testing Strategy

### Dual Testing Approach

本功能采用单元测试和属性测试相结合的方式：

#### Unit Tests
- 测试特定的边界情况和错误条件
- 测试日志输出格式
- 测试配置验证逻辑

#### Property-Based Tests

使用 **Hypothesis** 库进行属性测试（项目已使用）。

每个属性测试配置运行至少100次迭代。

测试标注格式：`**Feature: image-content-recognition, Property {number}: {property_text}**`

### Test Cases

1. **图片URL提取测试**
   - 生成随机HTML，验证所有img标签被提取
   - 生成随机Markdown，验证所有图片语法被提取
   - 测试相对URL解析

2. **图片数量限制测试**
   - 生成0-20个随机URL，验证最多处理10个

3. **配置跳过测试**
   - 测试disabled配置
   - 测试空API配置

4. **渲染测试**
   - 生成随机SummaryResult，验证渲染输出包含所有image_summaries
