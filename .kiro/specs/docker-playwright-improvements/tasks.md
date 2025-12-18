# Implementation Plan

- [x] 1. Docker 基础镜像迁移到 Debian 并集成 Playwright






  - [x] 1.1 重写 Dockerfile 使用 Debian 基础镜像

    - 使用 python:3.11-slim-bookworm 作为基础镜像
    - 安装 Playwright 系统依赖 (libglib2.0-0, libnss3, libnspr4 等)
    - 安装 playwright 包并预装 chromium 浏览器
    - 保持非 root 用户运行
    - _Requirements: 1.1, 1.2, 1.4, 1.5_
  - [x] 1.2 更新 docker-compose.yml


    - 修改镜像名称为 nodeseek-bot:debian
    - 设置 ALLOW_BROWSER_FALLBACK=true 为默认值
    - _Requirements: 2.5_

  - [x] 1.3 更新 requirements-playwright.txt

    - 确保 playwright 版本兼容
    - _Requirements: 1.2_

- [x] 2. 创建共享 HTML 处理模块





  - [x] 2.1 创建 crawler/common.py 模块


    - 实现 ProcessedContent 数据类
    - 实现 process_html() 共享函数
    - 实现 build_content_result() 工厂函数
    - _Requirements: 5.1, 5.2, 5.3_

  - [x] 2.2 重构 http_fetcher.py 使用共享模块

    - 导入并使用 process_html() 和 build_content_result()
    - 移除重复的 HTML 处理代码
    - _Requirements: 5.1, 5.2_

  - [x] 2.3 重构 browser_fetcher.py 使用共享模块

    - 导入并使用 process_html() 和 build_content_result()
    - 移除重复的 HTML 处理代码
    - _Requirements: 5.1, 5.2_

  - [x] 2.4 Write property test for parser consistency

    - **Property 3: Parser consistency between fetchers**
    - **Validates: Requirements 2.3**

- [x] 3. Checkpoint - 确保所有测试通过





  - Ensure all tests pass, ask the user if questions arise.

- [x] 4. 修复图片处理问题





  - [x] 4.1 添加 MIME 魔数检测功能


    - 实现 _detect_mime_from_bytes() 函数
    - 支持 JPEG, PNG, GIF, WebP 格式检测
    - 更新 _guess_mime_type() 使用魔数检测作为 fallback
    - _Requirements: 3.7_

  - [x] 4.2 修复 URL 解析和重定向处理

    - 确保 urljoin 正确处理相对 URL
    - 设置 max_redirects=5 限制重定向次数
    - _Requirements: 3.1, 3.2_
  - [x] 4.3 增强错误处理和日志


    - 确保单个图片失败不影响其他图片下载
    - 添加适当的 debug/warning 日志
    - _Requirements: 3.5_
  - [x] 4.4 Write property test for URL resolution


    - **Property 4: URL resolution correctness**
    - **Validates: Requirements 3.1**


  - [x] 4.5 Write property test for redirect limit


    - **Property 5: Redirect limit enforcement**

    - **Validates: Requirements 3.2**
  - [x] 4.6 Write property test for byte limit enforcement

    - **Property 6: Byte limit enforcement**
    - **Validates: Requirements 3.3**
  - [x] 4.7 Write property test for Cookie sent for NodeSeek

    - **Property 7: Cookie sent for NodeSeek hosts**
    - **Validates: Requirements 3.4**
  - [x] 4.8 Write property test for error resilience


    - **Property 8: Error resilience in batch download**
    - **Validates: Requirements 3.5**
  - [x] 4.9 Write property test for image URL extraction


    - **Property 9: Image URL extraction completeness**
    - **Validates: Requirements 3.6**
  - [x] 4.10 Write property test for MIME detection


    - **Property 10: MIME detection from bytes**
    - **Validates: Requirements 3.7**

- [x] 5. Checkpoint - 确保所有测试通过





  - Ensure all tests pass, ask the user if questions arise.

- [x] 6. 类型安全改进





  - [x] 6.1 修改 AppContext 显式声明 _tasks 属性


    - 使用 field(default_factory=list) 声明 _tasks
    - 添加类型注解 List[asyncio.Task]
    - _Requirements: 4.1, 4.3_
  - [x] 6.2 检查并修复其他 dataclass 的可变默认值


    - 检查所有 dataclass 定义
    - 将 list/dict 默认值改为 field(default_factory=...)
    - _Requirements: 4.3_

- [x] 7. 配置外部化





  - [x] 7.1 添加 AUTO_FILTER_MIN_LABELS 配置


    - 在 Config 中添加 auto_filter_min_labels 字段
    - 在 load_config() 中读取环境变量，默认值 100
    - _Requirements: 6.1, 6.2_
  - [x] 7.2 更新 pipeline.py 使用配置化阈值


    - 移除硬编码的 _MIN_LABELS_TO_AUTOFILTER
    - 使用 ctx.config.auto_filter_min_labels
    - _Requirements: 6.1_
  - [x] 7.3 添加 penalty_patterns 到 rules.yaml


    - 添加 clickbait, emotional_or_quarrel, repost_hint 模式配置
    - _Requirements: 6.3_
  - [x] 7.4 修改 RuleEngine 读取配置化 patterns


    - 从 rules 配置读取 penalty_patterns
    - 实现 fallback 到默认 patterns
    - _Requirements: 6.3, 6.4_
  - [x] 7.5 Write property test for config reading


    - **Property 11: Config reading from environment**
    - **Validates: Requirements 6.1**
  - [x] 7.6 Write property test for penalty patterns


    - **Property 12: Penalty patterns from config**
    - **Validates: Requirements 6.3**

- [x] 8. Checkpoint - 确保所有测试通过





  - Ensure all tests pass, ask the user if questions arise.

- [x] 9. 安全增强





  - [x] 9.1 实现 Cookie 脱敏工具函数


    - 在 utils.py 添加 redact_cookies() 函数
    - 支持多种 Cookie 格式的脱敏
    - _Requirements: 7.1_
  - [x] 9.2 在日志输出中应用 Cookie 脱敏


    - 检查并更新可能输出 Cookie 的日志点
    - _Requirements: 7.1_
  - [x] 9.3 增强 URL scheme 验证


    - 在 browser_fetcher.py 添加 URL scheme 检查
    - 拒绝非 http/https 的 URL
    - _Requirements: 7.4_
  - [x] 9.4 Write property test for Cookie redaction


    - **Property 13: Cookie redaction in logs**
    - **Validates: Requirements 7.1**
  - [x] 9.5 Write property test for private IP blocking


    - **Property 14: Private IP blocking**
    - **Validates: Requirements 7.2**
  - [x] 9.6 Write property test for URL scheme validation


    - **Property 15: URL scheme validation**
    - **Validates: Requirements 7.4**

- [x] 10. 设置测试基础设施









  - [x] 10.1 创建 pytest 配置和 fixtures


    - 创建 tests/conftest.py 共享 fixtures
    - 创建 pytest.ini 或 pyproject.toml pytest 配置
    - 添加 pytest 和 hypothesis 到 requirements-dev.txt
    - _Requirements: 8.1, 8.2, 8.3, 8.4_
  - [x] 10.2 Write property tests for RuleEngine


    - 测试黑名单/白名单关键词匹配
    - 测试评分计算逻辑
    - _Requirements: 8.1_
  - [x] 10.3 Write unit tests for configuration loading


    - 测试环境变量读取
    - 测试默认值回退
    - _Requirements: 8.4_


- [x] 11. 改进 Playwright fallback 逻辑




  - [x] 11.1 优化 CrawlerService fallback 触发条件


    - 确保 login-required 时自动触发 Playwright fallback
    - 改进错误处理和状态管理
    - _Requirements: 2.1_
  - [x] 11.2 确保 Playwright 正确注入 Cookie


    - 验证 Cookie header 设置方式
    - 测试认证访问权限帖
    - _Requirements: 2.2_
  - [x] 11.3 Write property test for HTTP fallback


    - **Property 1: HTTP fallback to Playwright on login-required**
    - **Validates: Requirements 2.1**
  - [x] 11.4 Write property test for Cookie injection


    - **Property 2: Cookie injection in Playwright**
    - **Validates: Requirements 2.2**

- [x] 12. 更新文档和配置示例





  - [x] 12.1 更新 README.md


    - 更新 Docker 部署说明
    - 说明 Playwright 已内置
    - 更新环境变量说明
    - _Requirements: 1.1, 2.5_
  - [x] 12.2 更新 .env.example


    - 添加新配置项说明
    - 更新默认值
    - _Requirements: 6.1, 6.2_

- [x] 13. Final Checkpoint - 确保所有测试通过





  - Ensure all tests pass, ask the user if questions arise.
