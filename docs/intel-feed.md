# StockScope 场外资讯配置

场外资讯 API：

- `POST /api/v1/intel/fetch`，body 为 `{"query":"600519"}`。聚合东方财富资讯和巨潮公告；配置 Tavily 后也会在手动抓取时搜索近一周网页热点。
- 抓取响应保留原 `query/fetched/inserted/skipped/errors` 字段，并增加 `run_id/status/started_at/ended_at/source_results`。来源状态为 `success`、`partial`、`failed` 或 `skipped`；单源失败不会阻止其他来源完成。
- `GET /api/v1/intel/runs/{run_id}` 读取持久化的抓取批次及逐源结果。
- `GET /api/v1/intel?query=600519&source=all&sort=time&limit=50`。`source` 支持 `all`、`news`、`announcement`、`search`；`sort` 支持 `time`、`hot`。
- `GET /api/v1/intel/scheduler` 返回自动刷新状态。

抓取批次写入独立的 `intel_fetch_runs` 与 `intel_fetch_sources` 表；现有 `stock_intel` 记录不迁移或覆盖。临时连接错误、SSL EOF、超时以及 HTTP 429/502/503 最多尝试 3 次，采用有上限的指数退避；其余错误不重试，并记录原始异常类型和信息。所有 HTTPS 请求继续使用 Python 默认证书验证。

热度排序是启发式分数：标题命中事件词每个 5 分（最多三个），24 小时新鲜度最高 3 分，巨潮正式公告加 1 分。来源没有阅读量或评论量字段，因此当前不包含真实互动热度。

## 定时刷新

复制 `backend/.env.example` 为 `backend/.env`，并设置：

```dotenv
INTEL_SCHEDULER_ENABLED=true
INTEL_SCHEDULER_INTERVAL_SECONDS=300
INTEL_SCHEDULER_CODES=600519,300750,601318
```

重启后端后生效。调度器默认关闭；启用后只轮询东方财富和巨潮，不调用付费搜索 API。轮询错误会在状态接口和页面显示。

## 搜索 API 热点

在 `backend/.env` 中设置 `TAVILY_API_KEY`，然后重启后端。密钥只由后端读取，不得放入 `VITE_*` 变量。Tavily 每次页面手动抓取最多请求 8 条近一周新闻结果；自动轮询不会调用 Tavily。无密钥时，新闻和公告抓取仍可正常工作，页面会显示热点搜索已跳过。

搜索 API 的调用会使用账户额度；真实搜索需在 Tavily 控制台获取并配置密钥。
