# StockScope MVP V1.0 — Phase 3 最终验收报告

验收日期：2026-11-27（Asia/Shanghai）。范围：现有项目最终回归、最小缺陷修复、本地交付。所有行情均为 Mock 模拟数据。

**最新复验：按用户再次发出的正式指令，于 2026-11-27 17:22 起重新启动两端并完整重跑，结果全部通过。第 14 节记录最新命令、数据和截图；此前各节保留首轮测试记录。**

## 1. 总体完成情况

本机最终回归通过：后端 **11/11**，前端格式测试 **4/4**，前端实际 HTTP 联调通过，Chrome 浏览器 **25/25**，TypeScript 检查和生产构建通过。1440、1024、390px 三种视口已实际运行、截图并人工查看。前后端按用户指定的独立命令重新启动成功。

本阶段没有安装或升级依赖，没有修改 Mock 数据引擎、API 契约或既有后端测试，没有增加产品功能、重新设计 UI 或执行外部发布。本阶段唯一产品修复是补齐页面 favicon，消除浏览器默认图标请求产生的 404。

## 2. Phase 0–3 状态

| 阶段 | 状态与依据 |
| --- | --- |
| Phase 0 初始化 | 用户已验收；本次重新启动两端，首页、health、docs、OpenAPI 均返回 200 |
| Phase 1 Mock 与联调 | 用户已验收；原有 10 个后端测试与前端 HTTP 测试本次全部重跑通过 |
| Phase 2 完整界面 | 用户已验收；本次对既有界面执行真实 Chrome 交互及三种视口回归 |
| Phase 3 最终交付 | 本报告、README、测试日志和截图完成；未发现阻断本地使用的问题，等待用户确认 |

初查项目根目录无 Git 仓库；复用既有 backend、frontend、docs、虚拟环境和 node_modules。没有初始化或重建项目。

## 3. 最终架构与实测环境

```text
React 组件 → useStockData / api.ts → REST JSON
                                      ↓
FastAPI Router → StockService → MockDataAdapter
                                      ↓
                       SHA-256 确定性本地模拟行情
```

前端使用 React StrictMode，报价与历史数据整组提交；过期请求通过 AbortController、搜索序号及标的/周期检查隔离。Lightweight Charts 5 的 addSeries API 提供价格、成交量两个共享时间轴的 pane。图表实例、ResizeObserver 与事件订阅有清理逻辑。

| 实际环境 | 版本 |
| --- | --- |
| Windows / PowerShell | 本地 Windows 环境 |
| Node.js / npm | 24.14.0 / 11.9.0 |
| Python | 3.12.4，backend/.venv |
| React / Vite / TypeScript | 19.3.1 / 7.3.8 / 5.8.3 |
| Tailwind CSS / Lightweight Charts | 4.3.5 / 5.3.0 |
| FastAPI / Pydantic / Uvicorn | 0.165.0 / 2.14.4 / 0.54.0 |
| 浏览器 | 本机 Chrome 157.0.8103.50，headless + CDP |

以上为实际安装版本，未根据 package.json 的范围推测版本。

## 4. 功能清单与前端最终回归

复用现有测试脚本，增加独立输出目录参数、搜索加载检查、七标的移动端数值比对及非预期网络失败检查。实际执行：

```powershell
# frontend 内；两端服务和测试 Chrome 已运行
node tests/api-http.mjs
node --test tests/format.test.mjs
python tests/browser-phase2.py --artifacts tests/artifacts/phase3 --report browser-phase3.json
```

| 功能 | 本次实际验证 | 结果 |
| --- | --- | --- |
| 默认初始化 | 深证成指 SZ399001，点数单位，Mock 标识；首次加载骨架和图表 spinner | 通过 |
| 代码搜索 | 600519 + Enter，切换贵州茅台，人民币单位 | 通过 |
| 中文搜索 | 平安、宁德时代、贵州茅台，建议展示并可点击 | 通过 |
| 键盘操作 | 上下键修改选中建议、Enter 确认、Escape 关闭 | 通过 |
| 合法未知代码 | 600000 建议与模拟标的报价，真实后端响应 | 通过 |
| 非法与空搜索 | INVALID 提示无效，不存在的中文名称提示未找到 | 通过 |
| 股票/指数区分 | 000001 平安银行与 SH000001 上证指数分别切换 | 通过 |
| 自选股 | 390px 视口点击全部七个标的，选中反馈、价格、八项指标逐个比对后端 JSON | 通过 |
| 周期 | 分时 48、5日 5、1月 20、1年 240 点，等待真实响应完成 | 通过 |
| 图表类型 | 面积图与 K 线按钮状态、图表绘制 | 通过 |
| 图表交互 | 鼠标十字光标改变时间与 OHLCV 图例；滚轮和拖动改变 canvas | 通过 |
| 成交量 | 独立成交量 pane 与价格共享时间轴；OHLCV 图例含股数 | 通过 |
| 涨跌颜色 | 切换配色后报价颜色改变，价格不变，无新增行情请求，canvas 实例保持 | 通过 |
| 指标 | 八项数值与 API 比对，万/亿/股/元格式；指数 PE/市值为“—”；无 NaN/null/undefined | 通过 |
| 搜索加载 | 防抖期间显示“正在搜索” | 通过 |
| 快速切换 | 延迟茅台请求后切美的，旧响应不覆盖；连续搜索不回退至旧建议 | 通过 |
| 切换加载 | 加载时隐藏旧报价，避免新代码与旧价格混合 | 通过 |
| API 错误恢复 | 主动阻断中国平安报价/历史，显示错误；解除后点击重试恢复 | 通过 |
| 搜索错误恢复 | 主动阻断 search，显示连接错误；解除后重新搜索成功 | 通过 |
| 空图表恢复 | 测试脚本临时注入 points=[]，显示空图表；恢复真实 fetch 后重试成功 | 通过 |

浏览器 JSON 共 **25 项检查 PASS**。表内部分行合并了多个检查，原始逐项结果见证据文件。

格式测试 **4/4**：日线日期不偏移/分时北京时间；股数不误换成手；缺失或非有限数显示“—”；涨跌色反转及零涨跌中性显示。

## 5. 后端最终回归

在 backend 内、Uvicorn 已启动时执行：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -c "from app.main import app; print(app.title)"
```

实际结果：**Ran 11 tests in 1.725s / OK**；导入输出 StockScope API。

| 测试 | 验证内容 | 结果 |
| --- | --- | --- |
| test_health_and_search | 实际 HTTP health、代码和中文搜索 | 通过 |
| test_invalid_inputs_have_standard_errors_and_cors | 非法代码/周期 422，不支持指数 404，标准错误，5173 CORS | 通过 |
| test_preset_and_unknown_quotes | 茅台、银行、上证报价与 Mock 标志，未知合法代码重复请求 | 通过 |
| test_ranges_quote_alignment_and_ohlcv | 实际 HTTP 四周期点数、OHLCV、末价及分时成交量汇总 | 通过 |
| test_preset_name_search_and_index_are_distinct | 中文名称，银行与上证区分 | 通过 |
| test_unknown_legal_code_is_deterministic | 相同代码报价与 1Y 历史稳定、交易所推断 | 通过 |
| test_history_ranges_and_ohlcv_consistency | 四周期 OHLCV、分时聚合与报价一致 | 通过 |
| test_invalid_symbol_and_range_are_rejected | Service 层代码/周期/未知指数异常 | 通过 |
| test_response_models_validate_service_payloads | Pydantic 验证搜索、报价、历史 | 通过 |
| test_all_instruments_have_consistent_daily_and_intraday_data | 七预设+三个未知代码，涨跌额/幅度、成交额、时间唯一有序、OHLCV、末价、分时汇总 | 通过 |
| test_sha256_payload_digest_survives_process_restart | 新增：两个独立进程，PYTHONHASHSEED=1/999，10 标的报价与四周期历史序列化摘要一致 | 通过 |

跨进程摘要：

```text
dbf60b399ba0608fe47ca803554a5a64edc44673d8245ac7863cd6d36b9e0dd4
```

OHLCV 断言包含 high ≥ max(open, close)、low ≤ min(open, close)、high ≥ low、volume ≥ 0、末 close=quote.price。涨跌额=round(price-prev_close,2)，涨跌幅=round(change/prev_close×100,2)，成交额=round(price×volume,2)。分时成交量总和、高低及今开与报价一致。

初次额外导入探测误在项目根目录执行，出现 ModuleNotFoundError: app；按实际启动要求切到 backend 后导入成功。该问题属于探测工作目录错误，无需修改代码或安装依赖。

## 6. HTTP 通信证据与接口

| GET 接口 | 实际结果 |
| --- | --- |
| /api/v1/health | 200；status=ok、data_source=mock、UTC timestamp |
| /api/v1/stocks/search?q=600519 | 200；含贵州茅台 |
| /api/v1/stocks/search?q=贵州茅台 | 200；symbol=600519 |
| /api/v1/stocks/600519/quote | 200；贵州茅台，price=2155.73 |
| /api/v1/stocks/000001/quote | 200；平安银行，price=14.80 |
| /api/v1/stocks/SH000001/quote | 200；上证指数，与银行为不同标的 |
| /api/v1/stocks/600000/quote | 200；模拟标的，SSE，重复响应一致 |
| /api/v1/stocks/INVALID/quote | 422；error.code=invalid_symbol |
| /api/v1/stocks/SH000002/quote | 404；error.code=unknown_symbol |
| /api/v1/stocks/600519/history?range=1D/5D/1M/1Y | 均 200；分别 48/5/20/240 点 |
| /api/v1/stocks/600519/history?range=2D | 422；统一 error 格式 |

表中多周期用斜线合并表示四个独立请求，实际参数分别为 1D、5D、1M、1Y。

Node HTTP 测试直接执行 Vite 转换后的前端 API 模块，真实 fetch 后显示茅台 2155.73 → 平安银行 14.80、1M 20 点、非法代码友好错误及未知合法代码成功。该脚本自身不做浏览器交互，浏览器验收由独立 Chrome 测试完成。

浏览器 Network 记录 **54 个 200 的 API 响应**（包含七标的指标核对请求），原始 URL 和状态保存在 browser-phase3.json。正常请求没有非预期失败。主动阻断的错误测试与快速切换导致的取消请求单独排除，不声称所有网络操作都成功。

## 7. 浏览器和视觉验收

使用已安装 Chrome，CDP 发送真实鼠标和键盘事件，无 Playwright/Selenium 安装。测试 Chrome 因本机沙箱环境使用隔离项目 profile、headless、no-sandbox 和软件 GPU 参数，不改变日常浏览器设置。Chrome 进程启动输出的系统加密/权限诊断与网页 Console 分开处理。

| 视口宽度 | 文档 scrollWidth | 图表宽×高 | 指标布局 | 结果 |
| --- | --- | --- | --- | --- |
| 1440 | 1425 | 1120×420 | 四列 | 通过 |
| 1024 | 1009 | 945×420 | 四列 | 通过 |
| 390 | 390 | 350×310 | 两列 | 通过 |

桌面 scrollWidth 比视口小 15px 是垂直滚动条占位，无横向溢出。截图人工查看：图表正常、指标未见重叠、留白与暗黑风格保持；移动端自选股仅在自身容器横向滚动。移动搜索建议边界与命中测试通过，下拉菜单未被遮挡。

Console/Network 最终结果：未捕获异常 **0**、console.error **0**、非预期浏览器日志错误 **0**、非预期网络失败 **0**。

首次运行发现 /favicon.ico 404，导致 Console/Network 门禁失败；已补充 favicon.svg 并在 index.html 声明。保留 browser-first-run.json、browser-first-run.txt、failure.png 作为修复前诊断记录，**不作为最终通过证据**。修复后重启测试 Chrome，完整 25 项重跑通过。

最终截图：

- [1440px 桌面](../frontend/tests/artifacts/phase3/viewport-1440.png)
- [1024px 平板](../frontend/tests/artifacts/phase3/viewport-1024.png)
- [390px 移动端](../frontend/tests/artifacts/phase3/viewport-390.png)
- [K 线图](../frontend/tests/artifacts/phase3/candles-desktop.png)
- [移动搜索建议](../frontend/tests/artifacts/phase3/mobile-search.png)
- [主动阻断后的错误态](../frontend/tests/artifacts/phase3/api-error.png)

## 8. 生产构建与资源

在 frontend 内执行 npm run build，实际运行 tsc -b && vite build，退出码 0。修复 favicon 后最终构建：47 modules，2.43s，无 TypeScript 阻断错误和构建警告。

| 产物 | 大小 | gzip |
| --- | --- | --- |
| dist/index.html | 0.51 kB | 0.32 kB |
| dist/assets/index-JL2FI4p0.css | 15.25 kB | 4.22 kB |
| dist/assets/index-B_RBiQ9v.js | 416.05 kB | 133.63 kB |

另用 npm run preview -- --host 127.0.0.1 --port 4173 --strictPort 验证最终构建首页、引用 JS/CSS、favicon、NOTICE 和 LICENSE，六个资源均 HTTP 200、非空、Content-Type 正确。没有部署；4173 仅验资源，未验该来源下的全应用通信（当前 CORS 仅允许 5173）。

## 9. 本地启动方式

从项目根目录分别打开两个 PowerShell 终端，使用已安装依赖：

```powershell
# 后端终端
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
# 前端终端
cd frontend
npm run dev -- --host 127.0.0.1
```

实际重启成功，访问地址：

- 前端：http://127.0.0.1:5173/ （200）
- 后端：http://127.0.0.1:8000/ （200）
- 健康：http://127.0.0.1:8000/api/v1/health （200）
- Swagger：http://127.0.0.1:8000/docs （200）
- OpenAPI：http://127.0.0.1:8000/openapi.json （200）

health 探测返回 status=ok、data_source=mock、timestamp=2026-11-27T09:10:19.665976+00:00。启动时应保持 8000/5173 空闲，避免误连其他服务或 Vite 自动改端口。环境变量配置和操作说明见 README。

## 10. 静态检查、已知限制与未验证事项

已实际验证的项目为上述命令、HTTP、浏览器交互、截图和构建；以下仅静态检查：后端三层模块划分、SHA-256 种子实现、请求隔离逻辑、StrictMode/图表订阅/ResizeObserver 清理、许可证及归属保留。没有据此宣称完成长期内存泄漏证明。

已知限制：

- 全部数据固定为 Mock，模拟截止日为 2026-11-27，不随真实时间更新，不接外部行情。
- 日历只剔除周末，不模拟完整节假日、停牌、涨跌停及复权；成交额按末价乘成交量简化。
- 合法未知代码按前缀生成，不验证真实上市身份；拼音仅为预置别名。
- 后端沿用既有指数合成 PE/市值字段，前端按“不适用”显示“—”，未改变已验收契约。
- 无真实交易、账号、数据库、实时推送、自选股增删/持久化。
- Swagger HTML/OpenAPI HTTP 可访问；外部 CDN 驱动的 Swagger UI 交互未单独验收。

未验证：真实手机触控与设备、其他浏览器、长时间运行/内存压力、生产托管与 4173 跨域联调。未将视口模拟视为真机测试，也未将构建或 HTTP 200 等同于全部浏览器交互通过。

本阶段要求范围内没有遗留阻断缺陷。上述设备/长期/生产环境验证不计为已通过；如后续需要，应另行安排人工或专门测试。未进行部署、GitHub 操作、LaTeX 或下一阶段开发。

## 11. 本阶段修改与保护核对

修改：README.md；frontend/index.html（图标引用）；frontend/tests/browser-phase2.py（输出参数及最终回归断言）。
新增：frontend/public/favicon.svg；backend/tests/test_final_regression.py；本报告；frontend/tests/artifacts/phase3/ 内日志、JSON 与截图。

以下文件前后 SHA-256 一致，确认未修改：

| 文件 | SHA-256 |
| --- | --- |
| backend/app/adapters/mock_data_adapter.py | 9A991DDC5A0C62AD2F9834CA8C8E372B702D3E2606CCE74ED3285DE6AC9E5AA8 |
| docs/api-contract.md | 6BD95F033C184E764489B6E4A18CE074D2F8AE85DB99B5D31E14BD291C341909 |
| frontend/package.json | DDA5000502AAE93923E6EB3838E18024E4C827475752F7D0B1FF92BBCBDA632E |
| frontend/package-lock.json | 20380CE1A343FD22B73A9154CE4DFF146D682C5BCBE053B3A76F92C108E13E5D |
| backend/requirements.txt | 6C843B6682A0A51DD3B4EC3DDA593B53D13EA62B43B1C795923BEC6F62574C66 |

## 12. 最终项目文件清单

以下为源文件与验收证据，排除 node_modules、.venv、dist、Chrome profile、Python 缓存和 TypeScript 缓存。

```text
StockScope/
├── .env.example
├── .gitignore
├── README.md
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── schemas.py
│   │   ├── adapters/{__init__.py,mock_data_adapter.py}
│   │   ├── routers/{__init__.py,stocks.py}
│   │   └── services/{__init__.py,stock_service.py}
│   └── tests/
│       ├── test_api_http.py
│       ├── test_mock_data.py
│       └── test_final_regression.py
├── docs/
│   ├── api-contract.md
│   ├── phase2-report.md
│   └── phase3-final-report.md
└── frontend/
    ├── package.json
    ├── package-lock.json
    ├── index.html
    ├── vite.config.ts
    ├── tsconfig.json
    ├── tsconfig.app.json
    ├── tsconfig.node.json
    ├── public/
    │   ├── favicon.svg
    │   └── licenses/{NOTICE.txt,lightweight-charts-LICENSE.txt}
    ├── src/
    │   ├── App.tsx
    │   ├── main.tsx
    │   ├── styles.css
    │   ├── vite-env.d.ts
    │   ├── components/
    │   │   ├── Header.tsx
    │   │   ├── StockSearch.tsx
    │   │   ├── MarketColorToggle.tsx
    │   │   ├── QuoteHero.tsx
    │   │   ├── ChartToolbar.tsx
    │   │   ├── StockChart.tsx
    │   │   ├── MetricsGrid.tsx
    │   │   └── Watchlist.tsx
    │   ├── hooks/useStockData.ts
    │   ├── services/api.ts
    │   ├── types/stock.ts
    │   └── utils/{format.ts,market.ts}
    └── tests/
        ├── api-http.mjs
        ├── format.test.mjs
        ├── browser-phase2.py
        └── artifacts/
            ├── browser-phase2.json
            ├── viewport-1440.png
            ├── viewport-1024.png
            ├── viewport-390.png
            ├── candles-desktop.png
            ├── mobile-search.png
            ├── api-error.png
            ├── failure.png                 # 历史诊断
            └── phase3/
                ├── backend-tests.txt
                ├── api-http.txt
                ├── format-tests.txt
                ├── build.txt
                ├── browser-run.txt
                ├── browser-phase3.json
                ├── browser-first-run.json  # 修复前失败记录
                ├── browser-first-run.txt
                ├── service-checks.json
                ├── production-resources.json
                ├── viewport-1440.png
                ├── viewport-1024.png
                ├── viewport-390.png
                ├── candles-desktop.png
                ├── mobile-search.png
                ├── api-error.png
                ├── failure.png             # favicon 修复前诊断
                └── recheck/                # 本次完整复验，未覆盖首轮证据
                    ├── backend-tests.txt
                    ├── api-http.txt
                    ├── format-tests.txt
                    ├── build.txt
                    ├── browser-run.txt
                    ├── browser-phase3.json
                    ├── service-checks.json
                    ├── production-resources.json
                    ├── protected-before.json
                    ├── protected-after.json
                    ├── viewport-1440.png
                    ├── viewport-1024.png
                    ├── viewport-390.png
                    ├── candles-desktop.png
                    ├── mobile-search.png
                    └── api-error.png
```

## 13. 原始证据索引

- [后端测试日志](../frontend/tests/artifacts/phase3/backend-tests.txt)
- [前端 HTTP 联调日志](../frontend/tests/artifacts/phase3/api-http.txt)
- [格式测试日志](../frontend/tests/artifacts/phase3/format-tests.txt)
- [最终构建日志](../frontend/tests/artifacts/phase3/build.txt)
- [浏览器逐项结果与 Network URL](../frontend/tests/artifacts/phase3/browser-phase3.json)
- [浏览器运行日志](../frontend/tests/artifacts/phase3/browser-run.txt)
- [服务访问探测](../frontend/tests/artifacts/phase3/service-checks.json)
- [最终生产资源探测](../frontend/tests/artifacts/phase3/production-resources.json)

PowerShell 合并原生命令 stderr 时可能将 unittest 的常规输出包装为 NativeCommandError 文本；本报告按实际 Python 退出码 0 与末尾 OK 判定，不把该包装当成测试失败。截图和 JSON 使用独立的 Phase 3 目录，Phase 2 原始证据保留。

交付后保留前后端开发服务，关闭临时测试 Chrome 与 4173 预览服务。Phase 3 至此暂停，等待用户确认。

## 14. 本次完整复验（2026-11-27 17:22 起）

### 14.1 现状检查与保护

重新检查根目录、package.json、已安装依赖、API 契约、现有测试和后端三层代码。项目已有完整实现，无 Git 仓库。停止上一轮本项目开发服务，按用户给出的命令分别重新启动 Uvicorn 和 Vite；本次无需修复缺陷，**未修改任何产品代码、测试代码、依赖或 API 契约**。只更新 README、本报告并新增本次验收产物。

启动及测试复用 backend/.venv、frontend/node_modules、本机 Chrome 和系统 Python 已有 websocket-client，没有执行安装、升级、GitHub 或部署命令。Mock 引擎、API 契约、package.json、package-lock.json、requirements.txt 的前后 SHA-256 比对一致，记录见 protected-before.json 和 protected-after.json。

### 14.2 命令与实际结果

以下命令分别在指定目录执行。后端测试的本次日志通过 subprocess 捕获原始合并输出，避免 PowerShell 对 unittest stderr 的格式包装；实际测试命令及退出码不变。

| 工作目录 | 执行命令 | 实际结果 |
| --- | --- | --- |
| backend | `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000` | 启动成功，监听 127.0.0.1:8000 |
| frontend | `npm run dev -- --host 127.0.0.1` | Vite 7.3.8 启动成功，监听 127.0.0.1:5173 |
| backend | `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` | **11/11，1.752s，OK，退出码 0** |
| backend | `.\.venv\Scripts\python.exe -c "from app.main import app; print(app.title)"` | IMPORT_OK / StockScope API；本次同时输出依赖实际版本 |
| frontend | `node tests/api-http.mjs` | PASS；600519 2155.73 → 000001 14.80；20 个 1M 点；非法代码友好错误、未知合法代码成功 |
| frontend | `node --test tests/format.test.mjs` | **4/4，通过，0 失败** |
| frontend | `python tests/browser-phase2.py --artifacts tests/artifacts/phase3/recheck --report browser-phase3.json` | **25/25 PASS，退出码 0** |
| frontend | `npm run build` | **tsc -b + Vite 成功，47 modules，2.24s，退出码 0**；无构建警告 |
| frontend | `npm run preview -- --host 127.0.0.1 --port 4173 --strictPort` | 本地预览启动成功，用于下列静态资源 HTTP 检查 |

11 个后端用例与本报告第 5 节一致，覆盖健康、代码/中文搜索、报价、四周期、合法未知/非法代码、股票与指数区分、Mock 标记、Pydantic、错误/CORS、OHLCV、涨跌额/幅度及跨进程确定性。本次独立进程输出的 SHA-256 摘要仍为：

```text
dbf60b399ba0608fe47ca803554a5a64edc44673d8245ac7863cd6d36b9e0dd4
```

构建产物和首轮相同：HTML 0.51 kB、CSS 15.25 kB、JS 416.05 kB；gzip 分别 0.32/4.22/133.63 kB。实际 GET 4173 首页、favicon.svg、引用 JS/CSS、NOTICE 和 LICENSE，**6/6 HTTP 200**、资源非空，未发现缺失资源。

### 14.3 Chrome、视觉与真实通信

使用既有隔离 Chrome/CDP 测试能力，重新执行第 4 节所有交互检查。默认深证成指；代码/中文/合法未知搜索；上下键/Enter/Escape；七标的自选切换；四周期和面积/K 线；十字光标/OHLCV/成交量；缩放拖动；八指标与真实 API 数值逐个比对；配色；搜索/首次/切换加载；旧请求竞态；请求错误/空图表及重试恢复均通过。

本次 Network 实际记录 **54 个 200 的 API 响应**，包括数值核对请求。未捕获应用异常 0、console.error 0、非预期浏览器错误 0、非预期网络失败 0。主动阻断和请求取消仍按测试预期区分，不当作正常成功请求统计。

1440、1024、390px 的文档宽度与图表尺寸断言通过，分别为 1120×420、945×420、350×310；已实际查看本次三张截图和移动搜索截图，未见横向溢出、指标重叠、图表异常或下拉遮挡。七标的移动端点击和选中状态均通过。设备模拟的验证边界保持第 10 节所述，不等同于真实手机触控或长期稳定性测试。

本次最终截图：

- [桌面 1440px](../frontend/tests/artifacts/phase3/recheck/viewport-1440.png)
- [平板 1024px](../frontend/tests/artifacts/phase3/recheck/viewport-1024.png)
- [移动端 390px](../frontend/tests/artifacts/phase3/recheck/viewport-390.png)
- [K 线图](../frontend/tests/artifacts/phase3/recheck/candles-desktop.png)
- [移动搜索建议](../frontend/tests/artifacts/phase3/recheck/mobile-search.png)
- [错误恢复测试中的错误态](../frontend/tests/artifacts/phase3/recheck/api-error.png)

### 14.4 实际访问地址与范围

17:23:10 的实际 HTTP 探测：前端 http://127.0.0.1:5173/、后端 http://127.0.0.1:8000/、health、/docs、/openapi.json 全部 200。health 返回 status=ok、data_source=mock、timestamp=2026-11-27T09:23:10.546089+00:00。

启动命令保持第 9 节及 README，不需要重新安装或激活虚拟环境。4173 只验证资源，没有声称其来源下的跨域交互通过。Swagger 仍仅验证 HTML/OpenAPI；真实手机、其他浏览器、长期内存压力与托管环境未验收。本次没有新增阻断问题、未完成的范围内功能或代码修复。

### 14.5 本次原始证据与交付

- [后端完整原始输出](../frontend/tests/artifacts/phase3/recheck/backend-tests.txt)
- [前端 API HTTP 输出](../frontend/tests/artifacts/phase3/recheck/api-http.txt)
- [格式测试输出](../frontend/tests/artifacts/phase3/recheck/format-tests.txt)
- [构建输出](../frontend/tests/artifacts/phase3/recheck/build.txt)
- [Chrome 25 项断言与实际 API URL/状态](../frontend/tests/artifacts/phase3/recheck/browser-phase3.json)
- [Chrome 运行输出](../frontend/tests/artifacts/phase3/recheck/browser-run.txt)
- [本地服务探测](../frontend/tests/artifacts/phase3/recheck/service-checks.json)
- [生产资源 HTTP 探测](../frontend/tests/artifacts/phase3/recheck/production-resources.json)
- [保护文件测试前哈希](../frontend/tests/artifacts/phase3/recheck/protected-before.json)
- [保护文件测试后哈希](../frontend/tests/artifacts/phase3/recheck/protected-after.json)

最终文件清单已补入第 12 节。保留两端开发服务，关闭测试 Chrome 与预览服务；暂停等待用户确认，不进入其他阶段。
