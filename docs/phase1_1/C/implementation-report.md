# StockScope V1.1-C 实施报告

日期：2026-11-30。图表与指标视觉升级已完成并通过本阶段自动化及 Chrome 检查。

## 修改文件

- `frontend/src/components/StockChart.tsx`：依据 Lightweight Charts 5.3.0 类型增加品牌蓝面积渐变、价格线、十字标记、科技风网格/光标、价格轴及末点/游标 OHLCV 状态标签。蜡烛和成交量仍用统一涨跌配色。另将最小 bar spacing 设为 0.5，以适配一年数据在窄屏显示。
- `frontend/src/components/ChartToolbar.tsx`：新增图表标题和通往八项行情指标的入口；周期与图表类型回调不变。
- `frontend/src/components/MetricsGrid.tsx`：原八项数值不变，增加键盘可用的选择状态及逐项口径说明，不添加指标计算。
- `frontend/src/styles.css`：图表画布 token、工具栏、OHLCV 栏和指标说明的响应式设计。
- `frontend/tests/browser-v1_1-c.py`：Chrome CDP 针对配置、API 数据一致性、配色、指标键盘选择和截图的检查。

新增 `docs/phase1_1/C/` 三份阶段文档及 `frontend/tests/artifacts/phase1_1/C/` 原始日志、配置检查、文件哈希和截图。A/B 历史文件哈希比对均保持一致，详情见 `file-scope.json`。11 个后端、API、依赖与行情 Hook 保护文件未改变。没有修改依赖、后端、API、Mock 行情计算或图表数据来源；没有 Git 写操作。

## 已知范围

现有指标不是传统派生技术指标；本阶段按现有契约提供八项行情指标选择与说明，没有虚构 MA/MACD。截图和 CDP 测试运行于本地 Chrome 视口模拟；未测试真机触控和其他浏览器。未发现阶段内阻断问题。
