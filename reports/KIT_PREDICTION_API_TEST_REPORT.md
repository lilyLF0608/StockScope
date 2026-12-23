# KiT 预测适配 API 测试报告

测试时间：2026-12-23（北京时间）
测试服务器：本地 Uvicorn，全新进程，端口 8767。预测目录和真实行情目录通过环境变量指向 D 盘 Stage 2 产物。API 只读访问文件，没有调用模型或修改数据库。

## OpenAPI

GET /api/v1/kit/predictions 和 GET /api/v1/kit/predictions/{stock_code} 均已注册并由 /openapi.json 返回。

## 实际 HTTP 验收

### 完整数据集

请求 GET /api/v1/kit/predictions

- status available
- count 20
- rejected_count 0
- 唯一 (stock_code, anchor_date) 组合 20
- 所有记录 usage_type=historical_replay
- 没有任何记录标记为 current forecast

### 指定宁德时代历史预测

请求 GET /api/v1/kit/predictions?stock_code=300750.SZ&anchor=2026-11-20

- 返回 1 条，拒绝 0 条
- 16 路径 × 20 交易日
- 区间 2026-11-23 至 2026-12-18
- actual_return=null
- 上涨路径占比 0.8125，解释标记为未校准模型路径占比

兼容六位代码查询 stock_code=300750 通过。

### 显式事后评估

请求 GET /api/v1/kit/predictions/300750.SZ?anchor=2026-11-20&usage_type=retrospective_evaluation

返回 1、5、10、20 日 actual return，并匹配真实预测日期。20 日收益为 -0.09869203329369802。该字段不会出现在默认历史回放结果。

## 自动化测试

- tests/test_kit_prediction_adapter.py：2 passed。验证完整 20 组产物及宁德时代回放/真实事后收益分流。
- Stage 4G.2、Stage 4B、4C、4D 回归合并执行：15 passed。
- 全后端回归：108 passed、1 failed、35 subtests passed。失败为原有 tests/test_market_data.py::MarketDataTests::test_existing_intel_database_copy 的写入行数断言（期望 9，得到 1），与新 API 路由及预测适配器无关。

## 安全和一致性检查

- 20 个 NPZ 文件 SHA 均与对应 prediction.json 声明一致。
- 每个预测的 NPZ 日期与 JSON 日期一致，OHLCV 数值有限且关系合法。
- JSON 中每日分位数与原始 NPZ 逐日重算结果一致。
- 所有原始预测文件只读，适配器未写入其目录。
- API 不接受 current_forecast 用途类型。真实生成时间晚于预测期结束的历史产物无法通过该 API 被伪装成实时预测。
