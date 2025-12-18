# Design Document

## Overview

本设计文档描述 nodeseek-bot 项目的改进方案实现细节。改进聚焦于：
1. 提升代码质量（测试覆盖、配置外部化）
2. 增强系统健壮性（重试机制、降低学习门槛）
3. 改善运维体验（新增查询命令）

## Architecture

改进不改变现有架构，主要是对现有模块的增强：

```
┌─────────────────────────────────────────────────────────────┐
│                      nodeseek-bot                           │
├─────────────────────────────────────────────────────────────┤
│  rules/                                                     │
│  ├── rules.yaml        [修改] 新增 penalty_patterns 配置    │
│  └── engine.py         [修改] 读取配置化的正则模式          │
├─────────────────────────────────────────────────────────────┤
│  jobs/                                                      │
│  └── pipeline.py       [修改] AI 重试逻辑、可配置阈值       │
├─────────────────────────────────────────────────────────────┤
│  storage/                                                   │
│  ├── db.py             [修改] 新增 fingerprint 查询方法     │
│  └── migrations.py     [新增] 迁移版本管理                  │
├─────────────────────────────────────────────────────────────┤
│  telegram/                                                  │
│  └── bot.py            [修改] 新增 /fingerprint /stats 命令 │
├─────────────────────────────────────────────────────────────┤
│  tests/                [新增]                               │
│  ├── test_rule_engine.py                                    │
│  └── conftest.py                                            │
└─────────────────────────────────────────────────────────────┘
```

## Components and Interfaces

### 1. RuleEngine 配置化改进

**修改文件**: `nodeseek_bot/rules/engine.py`, `rules/rules.yaml`

**接口变更**: 无，内部实现变更

**配置新增**:
```yaml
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

### 2. AI 重试机制

**修改文件**: `nodeseek_bot/jobs/pipeline.py`, `nodeseek_bot/storage/db.py`

**新增状态**: `STATUS_AI_RETRY`

**新增配置**:
- `AI_MAX_SUMMARY_RETRIES`: 最大重试次数，默认 3
- `AI_RETRY_BACKOFF_BASE`: 退避基数（秒），默认 60

**重试逻辑**:
```python
async def process_one_with_retry(ctx, post_id):
    retry_count = await ctx.storage.get_ai_retry_count(post_id)
    if retry_count >= ctx.config.ai_max_summary_retries:
        # 放弃重试，使用 RSS-only 内容评分
        return await score_without_summary(ctx, post_id)
    
    try:
        summary = await ctx.ai.summarize(...)
        await ctx.storage.reset_ai_retry_count(post_id)
        return summary
    except Exception:
        await ctx.storage.increment_ai_retry_count(post_id)
        backoff = ctx.config.ai_retry_backoff_base * (2 ** retry_count)
        await ctx.storage.set_retry_after(post_id, backoff)
        raise
```

### 3. 自动过滤阈值配置化

**修改文件**: `nodeseek_bot/config.py`, `nodeseek_bot/jobs/pipeline.py`

**新增配置**:
- `AUTO_FILTER_MIN_LABELS`: 激活自动过滤的最小标注数，默认 100

### 4. Fingerprint 查询命令

**修改文件**: `nodeseek_bot/telegram/bot.py`, `nodeseek_bot/storage/db.py`

**新增方法**:
```python
# storage/db.py
async def get_fingerprint_by_url(self, url: str) -> FingerprintRow | None:
    url_hash = sha256_hex(canonicalize_url(url))
    ...

# telegram/bot.py
async def cmd_fingerprint(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    ...
```

### 5. 数据库迁移管理（P2）

**新增文件**: `nodeseek_bot/storage/migrations.py`

**迁移表结构**:
```sql
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL,
    description TEXT
);
```

### 6. 统计命令（P2）

**修改文件**: `nodeseek_bot/telegram/bot.py`, `nodeseek_bot/storage/db.py`

**新增方法**:
```python
# storage/db.py
async def get_stats_24h(self) -> StatsResult:
    ...

# telegram/bot.py
async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    ...
```

## Data Models

### FingerprintRow（新增导出）

```python
@dataclass
class FingerprintRow:
    url_hash: str
    last_seen_at: datetime | None
    last_processed_at: datetime | None
    last_decision: str | None
```

### StatsResult（新增）

```python
@dataclass
class StatsResult:
    posts_discovered: int
    posts_processed: int
    notifications_sent: int
    notifications_ignored: int
    ai_calls: int
    ai_failures: int
    avg_ai_latency_ms: float | None
```

### AI 重试相关字段（posts 表扩展）

```sql
ALTER TABLE posts ADD COLUMN ai_retry_count INTEGER DEFAULT 0;
ALTER TABLE posts ADD COLUMN ai_retry_after TEXT;
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Blacklist keyword triggers BLACKLIST decision
*For any* post containing any blacklist keyword, the RuleEngine SHALL return a ScoreResult with decision="BLACKLIST" and score_total=-999
**Validates: Requirements 1.1**

### Property 2: Whitelist keyword triggers WHITELIST decision
*For any* post containing any whitelist keyword (and no blacklist keyword), the RuleEngine SHALL return a ScoreResult with decision="WHITELIST" and score_total=999
**Validates: Requirements 1.2**

### Property 3: Block title regex triggers BLACKLIST decision
*For any* post with a title matching any block_title_regex pattern, the RuleEngine SHALL return a ScoreResult with decision="BLACKLIST"
**Validates: Requirements 1.3**

### Property 4: Category score summation correctness
*For any* post matching multiple category keywords, the raw_score SHALL equal the sum of all matched category weights
**Validates: Requirements 1.4**

### Property 5: Confidence factor application order
*For any* raw_score and source_confidence, the score_total SHALL equal (raw_score * confidence_factor) + applicable_penalties
**Validates: Requirements 1.5**

### Property 6: Length penalty threshold correctness
*For any* text, the too_short penalty SHALL be applied if and only if len(text.strip()) < very_short_chars
**Validates: Requirements 1.6**

### Property 7: Auto-filter activation threshold
*For any* label count >= AUTO_FILTER_MIN_LABELS, the auto-filter threshold calculation SHALL be activated
**Validates: Requirements 3.1**

### Property 8: AI retry count limit
*For any* post, the AI summarization retry count SHALL never exceed AI_MAX_SUMMARY_RETRIES
**Validates: Requirements 4.2**

### Property 9: Migration ordering
*For any* set of pending migrations, they SHALL be applied in ascending version order
**Validates: Requirements 6.2**

## Error Handling

### AI 重试错误处理

1. **网络错误/超时**: 标记为可重试，应用退避
2. **429 Rate Limit**: 标记为可重试，使用更长退避
3. **4xx 客户端错误**: 不重试，记录错误
4. **5xx 服务端错误**: 标记为可重试

### 数据库迁移错误处理

1. **迁移失败**: 回滚当前迁移，记录错误，不继续后续迁移
2. **版本冲突**: 记录警告，跳过已应用的迁移

## Testing Strategy

### 测试框架选择

- **单元测试**: pytest
- **属性测试**: hypothesis（Python PBT 库）
- **配置**: 每个属性测试运行 100 次迭代

### 单元测试覆盖

1. **RuleEngine 测试** (`tests/test_rule_engine.py`)
   - 黑名单/白名单关键词匹配
   - 标题正则阻断
   - 分类评分计算
   - 信号正则匹配
   - 长度惩罚逻辑
   - 置信度因子应用

2. **配置加载测试** (`tests/test_config.py`)
   - 环境变量读取
   - 默认值回退
   - 新增配置项

3. **Telegram 命令测试** (`tests/test_telegram_commands.py`)
   - /fingerprint 命令
   - /stats 命令

### 属性测试覆盖

每个属性测试必须：
- 使用 hypothesis 库
- 运行至少 100 次迭代
- 使用注释标注对应的正确性属性

```python
# tests/test_rule_engine_properties.py

from hypothesis import given, settings
from hypothesis import strategies as st

@settings(max_examples=100)
@given(
    blacklist_kw=st.sampled_from(["出", "test_blacklist"]),
    title=st.text(min_size=1, max_size=100),
    text=st.text(min_size=0, max_size=500)
)
def test_blacklist_keyword_triggers_blacklist_decision(blacklist_kw, title, text):
    """
    **Feature: project-improvements, Property 1: Blacklist keyword triggers BLACKLIST decision**
    **Validates: Requirements 1.1**
    """
    rules = {"keywords": {"blacklist": [blacklist_kw]}}
    engine = RuleEngine(rules)
    
    # Inject blacklist keyword into content
    content = f"{title} {blacklist_kw} {text}"
    result = engine.score(title=title, text=content, source_confidence="RSS_ONLY")
    
    assert result.decision == "BLACKLIST"
    assert result.score_total == -999
```
