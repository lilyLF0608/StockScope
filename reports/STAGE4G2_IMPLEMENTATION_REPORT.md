# Stage 4G.2 实施报告

## 完成内容

- 新增只读 KiT 历史预测适配器，默认扫描 D:\KiT\phase4_stage2\runs\fixed_batch\predictions，路径可由 STOCKSCOPE_KIT_PREDICTIONS_ROOT 配置。
- 为每组产物读取 prediction.json 和 paths.npz，核验 NPZ SHA-256、NPZ 字段、16×20 形状、日期一致性、finite values、OHLCV 合法性、参数计数和 JSON 分位数。
- 依据固定 Stage 2 experiment.json 解析证券名称与 318 根输入区间起点，避免从路径名猜测。
- 新增 GET /api/v1/kit/predictions 和 GET /api/v1/kit/predictions/{stock_code}，支持 stock_code、anchor 日期过滤。
- 默认返回 historical_replay。显式传 usage_type=retrospective_evaluation 时才读取真实 Parquet 并返回 1、5、10、20 日实际收益。
- 未提供 current_forecast 选项。20 组产物均生成于各自预测期结束后，适配器不会将它们声明成当前预测。
- 新增 KIT_PREDICTION_DATASET_INDEX.json，登记 20 组身份、日期、模型、NPZ/JSON SHA-256 和可回放状态。

## 统一输出字段

输出含股票代码/名称、anchor、输入区间、预测区间、模型名称/commit/checkpoint hash、推理生成时间和设备、16×20 OHLCV 路径、按路径维计算的 q05/中位/q95 曲线、路径方向比例、来源状态和用途类型。actual_return 在普通历史回放中为 null，仅独立事后评估模式返回实际收益。

NPZ 中用于还原 OHLCV 的数据是 pred_open、pred_high、pred_low、pred_close、pred_volume 五个 16×20 数组。pred_feat 是归一化模型特征，不能当成价格数组。适配器对五个还原数组按路径索引组成 16×20×5。

## 宁德时代验收

300750.SZ、anchor 2026-11-20 查询到一组记录。输入 2025-07-30 至 2026-11-20，预测 2026-11-23 至 2026-12-18，16 条路径，每条 20 个 OHLCV 点。哈希、结构、日期和摘要分位均通过核验。

路径上涨占比为 13/16，即 81.25%，输出解释字段为 uncalibrated_model_path_fraction，没有赋予真实上涨概率含义。事后模式按真实 Parquet 日期对齐所得 20 日实际收益为 -9.8692%。普通回放模式不包含这项实际收益。

## 修改文件

- backend/app/services/kit_prediction_adapter.py
- backend/app/routers/kit_predictions.py
- backend/app/main.py
- backend/tests/test_kit_prediction_adapter.py
- reports/KIT_PREDICTION_DATASET_INDEX.json
- reports/KIT_PREDICTION_API_TEST_REPORT.md
- reports/STAGE4G2_IMPLEMENTATION_REPORT.md

没有修改 KiT 源码、checkpoint、Stage 2–3C 产物、数据库 Schema 或 Stage 4A–4F 业务逻辑。

## 验收结果

- 20/20 真实产物通过 SHA、日期、结构、数值和 JSON/NPZ 分位一致性验证，0 条拒绝记录。
- 适配器定向测试：2 passed。
- Stage 4G.2、Stage 4B/4C/4D 相关测试（含最终模型元数据校验）：15 passed。
- 全部后端测试：108 passed、1 failed、35 subtests passed。唯一失败为既有 test_existing_intel_database_copy，期望数据库写入 9 条但实测 1 条，测试文件未改动。
- 实际 Uvicorn HTTP 验收与 OpenAPI 路由检查见 KIT_PREDICTION_API_TEST_REPORT.md。

## 时间边界

所有预测文件的生成时间在预测区间结束之后，数据集索引将 current_forecast_count 保持为 0。历史回放与事后评估是唯一支持用途。
