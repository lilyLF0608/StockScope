# StockScope API 契约

所有行情接口均返回本地模拟数据，不调用外部行情源。

基础地址：`http://127.0.0.1:8000/api/v1`

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/health` | 健康状态、数据源和 UTC 时间戳 |
| GET | `/stocks/search?q=贵州茅台` | 搜索预置股票/指数或合法 A 股代码 |
| GET | `/stocks/{symbol}/quote` | 最新模拟报价与指标 |
| GET | `/stocks/{symbol}/history?range=1D` | OHLCV 历史数据 |

报价字段：`symbol/name/market/exchange/price/change/change_pct/open/prev_close/high/low/volume/turnover/pe/market_cap/is_mock/data_source/timestamp`。`is_mock` 始终为 `true`，`data_source` 始终为 `mock`。

历史范围支持 `1D`（48 个分时点）、`5D`、`1M`（20 个交易日）和 `1Y`（240 个交易日）。每个点含 ISO 8601 `time` 以及 `open/high/low/close/volume`。模拟数据按标的代码确定性生成，报价收盘价与每个周期最后一个点一致。

错误使用统一结构：`{"error":{"code":"...","message":"..."}}`。非法代码和参数返回 HTTP 422；不支持的指数代码返回 HTTP 404。
