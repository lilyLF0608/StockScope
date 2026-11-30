# StockScope V1.1-B 实施报告

日期：2026-11-30。中央报价、摘要卡片、横向行情带及三尺寸响应式布局已完成，实际回归通过。未进入 V1.1-C。

## 本阶段文件

修改：

- `frontend/src/App.tsx`：页面顺序调整，行情摘要及占位移至图表之前，向行情带传递已有报价及语义色。
- `frontend/src/components/QuoteHero.tsx`：中央主视觉、行情身份及计价单位、涨跌组合标签、明确模拟快照时间。
- `frontend/src/components/MetricsGrid.tsx`：保留八项指标及格式逻辑，加入摘要标题及分组结构。
- `frontend/src/components/Watchlist.tsx`：七标的横向行情带，通过 `getQuote` 获取价格及涨跌，保留切换、选中、请求取消及失败占位。
- `frontend/src/styles.css`：复用 A 阶段 Tokens，新增居中主视觉、摘要及行情带响应式规则；移动端摘要内边距调整。

新增：

- `frontend/tests/browser-v1_1-b.py`：行情带 API 数值、页面顺序、无溢出及移动滚动的 Chrome CDP 检查。
- `docs/phase1_1/B/design-decisions.md`、本报告和 `regression-report.md`。
- `frontend/tests/artifacts/phase1_1/B/`：本阶段独立测试日志、JSON 及截图，详见回归报告。

工作区已有 `Header.tsx`、`MarketColorToggle.tsx`、`utils/market.ts` 的 A 阶段未提交修改继续保留；它们不是本阶段新增修改。没有 Git 暂存、提交或推送。

## 保护结果

11 个保护文件与 HEAD 比较内容一致（统一换行后比较，含哈希）：后端适配器、Service、Router、schema、API 契约、前后端依赖声明及锁文件、StockChart、API service 和 useStockData。记录在 `protected-files.json`。

未安装或升级依赖，未修改后端、数据生成、行情计算或股票映射。未新增真实行情、部署或账户功能。

## 限制

没有发现阻断本阶段验收的问题。行情带切换时会重新请求其它预设报价，未增加缓存或实时推送；当前仅七标的 Mock 演示。真机触控、非 Chrome 浏览器和长期运行未验证。图表视觉升级属于下一阶段，尚未实施。

完成后暂停，等待用户确认。
