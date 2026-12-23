# Stage 4G.3 KiT 前端展示与历史行情对照实施报告

## 实施范围

本阶段在现有「场内外综合研判」页面中增加独立的「KiT 模型预测分析」区域，没有新增一级导航，也没有修改 KiT 官方源码、权重、原始预测文件、Stage 2–3C 冻结材料或数据库 Schema。

## 实际修改文件

- `frontend/src/components/KitPredictionAnalysis.tsx`
- `frontend/src/components/IntegratedAnalysis.tsx`
- `frontend/src/types/stage4d.ts`
- `frontend/src/services/api.ts`
- `frontend/src/styles.css`
- `backend/app/services/kit_prediction_adapter.py`
- `backend/app/routers/kit_predictions.py`
- `backend/app/main.py`
- `backend/tests/test_kit_prediction_adapter.py`

## 页面功能

- 默认选择宁德时代 `300750.SZ`、anchor `2026-11-20`，从 `/api/v1/kit/predictions/index` 读取可用历史案例。
- 展示模型名称、checkpoint SHA-256、推理生成时间、推理设备、精度、路径数量和预测交易日数量。
- 图表 A 展示预测中位数、Q05–Q95 区间和可选的 16 条原始 close 路径。
- 图表 B 在明确切换 `retrospective_evaluation` 后叠加实际收盘价。实际行情由后端按预测日期读取 Stage 2 Parquet，并核对 SHA-256、复权口径、OHLCV 合法性和日期覆盖。
- 默认 `historical_replay` 不返回实际收益和实际行情序列，页面显示历史回放提示。
- 所有旧结果均显示「历史回放，非实时预测」。路径上涨占比显示为「未校准模型路径统计」，不会显示为上涨概率。
- 没有 KiT 结果时显示空状态，不影响文本、行情和技术指标区域。

## API 与数据来源

- `GET /api/v1/kit/predictions/index`
- `GET /api/v1/kit/predictions?stock_code=300750.SZ&anchor=2026-11-20`
- `GET /api/v1/kit/predictions/300750.SZ?anchor=2026-11-20&usage_type=retrospective_evaluation`

预测数据来自 `D:\KiT\phase4_stage2\runs\fixed_batch\predictions` 的真实 `prediction.json` 和 `paths.npz`。后端逐次校验模型元数据、NPZ 哈希、16×20×5 结构、预测日期、OHLCV 关系及 JSON 分位数。事后实际行情来自 `D:\KiT\phase4_stage2\data\ashare\1d\<code>.parquet`，使用 `data_manifest.json` 核验 SHA-256 和 `hfq` 价格口径。

## 已验证的实际结果

宁德时代指定案例返回 16 条路径和 20 个预测交易日，预测区间为 2026-11-23 至 2026-12-18。默认回放没有 `actual_return`。事后评估模式返回真实 20 日收益约 -9.8692%，并保留实际 OHLCV 序列。路径上涨占比为 0.8125，语义为未校准模型路径统计。

## 测试结果

- `npm run build`：通过。
- 前端 Node 回归测试：10 passed。
- Stage 4G.3、Stage 4B、Stage 4C、Stage 4D 后端定向测试：15 passed。
- `git diff --check`：通过。
- 浏览器自动化：**BLOCKED**。本轮尝试使用现有 Edge headless/CDP 环境时，调试端口未稳定提供可用页面目标，且已有 5173/8000 进程状态与当前会话不一致。因此没有把浏览器验收标记为通过，也没有生成新的截图。

## 人工验收步骤

1. 启动后端并设置 `STOCKSCOPE_KIT_PREDICTIONS_ROOT=D:\KiT\phase4_stage2\runs\fixed_batch\predictions` 和 `STOCKSCOPE_KIT_DATA_ROOT=D:\KiT\phase4_stage2\data`。
2. 启动前端，进入「场内外综合研判」。
3. 确认默认案例为宁德时代 2026-11-20，页面显示历史回放提示、16 条路径、20 个预测日和 Q05/Q95 区间。
4. 保持「历史回放」选项，确认实际行情和实际收益没有显示。
5. 切换到「事后评估」，确认图表出现实际收盘线，价格口径显示为后复权，20 日实际收益约 -9.8692%。
6. 切换到中国平安、海康威视或其他有结果的案例，确认股票代码、anchor、日期区间和模型元数据同步变化。
7. 手动输入没有 KiT 结果的股票，确认页面显示 KiT 空状态且原综合研判其他区域仍可使用。
8. 在桌面和窄窗口检查图表、案例选择器及预测卡片没有横向溢出。

## 已知限制

当前浏览器自动化会话没有完成稳定联调，因此页面实际截图和交互证据仍待人工验收。该限制不影响 API、适配器和构建测试结果，也没有触发任何模型或数据修改。
