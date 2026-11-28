# StockScope Phase 2 实际交付与验收

日期：2026-11-27。阶段：P2-B 至 P2-G 完成，暂停等待用户确认，不进入 Phase 3。

## 实施范围

使用用户安装的 Lightweight Charts **5.3.0**，核对其 `dist/typings.d.ts` 后采用 `addSeries(AreaSeries/CandlestickSeries/HistogramSeries, options, paneIndex)`。没有安装依赖或更改依赖清单，没有改动后端、Mock 引擎、API 契约及 Phase 1 测试。

组件：Header、StockSearch、MarketColorToggle、QuoteHero、ChartToolbar、StockChart、MetricsGrid、Watchlist；行情编排位于 `useStockData`，格式和颜色规则位于 `utils`。

页面为 1120px 内容宽度的居中暗黑布局，细分割线、开放式指标网格。默认深证成指；完整实现搜索、报价、图表、指标、自选股和配色。请求来自 FastAPI，前端预设列表仅存标的身份。图表保留 TradingView 标识，发行目录含许可证和版权说明。

## 实际执行结果

| 执行位置 | 命令 | 结果 |
| --- | --- | --- |
| backend | `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` | 10/10 通过 |
| frontend | `node tests/api-http.mjs` | 通过；真实 fetch：贵州茅台 2155.73 → 平安银行 14.80，历史 20 点 |
| frontend | `node --test tests/format.test.mjs` | 4/4 通过：时区、股/手单位、缺失指标、配色 |
| frontend | `npm run build` | TypeScript 与 Vite 构建通过，47 modules；JS 416.05 kB / gzip 133.63 kB，CSS 15.25 kB |
| frontend | `python tests/browser-phase2.py` | 本机真实 headless Chrome CDP，23 组检查通过 |

浏览器脚本使用系统已有 websocket-client，未安装 Playwright。当前受限 Windows 环境默认 GPU/渲染子进程无法工作，测试 Chrome 使用独立、项目内 profile 和 `--headless=new --no-sandbox --disable-gpu --in-process-gpu --no-proxy-server` 等启动参数；该设置仅用于临时本地自动化实例，不是应用运行要求。

## 浏览器验收

以下内容实际操作通过，不以 HTTP 200 或构建成功代替交互测试：

- 首次加载：Network 限速下检测占位及图表 spinner，最终显示 SZ399001。
- 搜索：代码 Enter 确认、中文名、上下键、鼠标点建议、Escape、合法未知代码、非法代码和空结果。
- 平安银行/上证指数独立，股票价格人民币、指数点数；指数 PE/市值为 `—`。
- 四周期刷新为 48/5/20/240 点；面积/K 线切换；十字光标更新 OHLC、日期及成交量。
- 缩放与分步拖动后检查主 canvas 像素内容确实发生变化。
- 八指标格式正确，无 undefined/NaN/null；成交量单位为股。
- 切换颜色后报价颜色变化、价格不变、canvas 实例不变、没有新增 API 请求。
- 真实请求前注入延迟，验证快速股票及搜索切换不会被旧请求覆盖；加载期间不显示旧标的报价。
- CDP 阻断行情与搜索网络请求，检测错误、解除阻断、点击重试恢复。
- 仅测试环境注入空历史响应，检测无图表数据及重试恢复。产品代码没有前端生成的行情数据。
- 1440/1024/390px 页面无整体横向溢出，图表高度为 420/420/310px；手机指标两列、自选内部横向滚动；搜索建议在视口内且可命中。
- Console/Network：0 未捕获异常、0 应用 console.error、0 非预期浏览器日志错误；记录 35 个成功 API 响应。故障恢复测试中的网络阻断是故意制造的失败，不计为正常请求成功。

原始结果：`frontend/tests/artifacts/browser-phase2.json`。此前调试中失败的截图 `failure.png` 仅为排错记录，最终结果以 JSON 的 PASS 和以下截图为准。

截图：

- [1440 桌面](../frontend/tests/artifacts/viewport-1440.png)
- [1024 桌面](../frontend/tests/artifacts/viewport-1024.png)
- [390 手机](../frontend/tests/artifacts/viewport-390.png)
- [桌面 K 线](../frontend/tests/artifacts/candles-desktop.png)
- [手机搜索建议](../frontend/tests/artifacts/mobile-search.png)
- [API 错误状态](../frontend/tests/artifacts/api-error.png)

## 文件变更

新增：`frontend/src/components/{Header,StockSearch,MarketColorToggle,QuoteHero,ChartToolbar,StockChart,MetricsGrid,Watchlist}.tsx`、`hooks/useStockData.ts`、`utils/{format,market}.ts`、`tests/{format.test.mjs,browser-phase2.py}`、`tests/artifacts/` 下 JSON 与 PNG、`public/licenses/{NOTICE.txt,lightweight-charts-LICENSE.txt}`、本文档。

修改：`frontend/src/App.tsx`、`frontend/src/styles.css`、`frontend/src/services/api.ts`、`frontend/vite.config.ts`、`.gitignore`、`README.md`。Vite 排除自动化 profile/截图目录，Tailwind 仅扫描源码，避免浏览器临时文件导致页面重载。

## 限制和启动

本阶段没有已知阻断性问题；浏览器验证覆盖本机桌面 Chrome 的手机视口模拟，不等于实体手机/Safari/Firefox 全平台验证，也未做长期内存压力测试。Mock 固定快照与简化交易日规则保持 Phase 1 原样。

分别启动：

```powershell
# 终端一，项目根目录
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
# 终端二，项目根目录
cd frontend
npm run dev -- --host 127.0.0.1
```

前端 http://127.0.0.1:5173/；后端 http://127.0.0.1:8000；Swagger http://127.0.0.1:8000/docs。
