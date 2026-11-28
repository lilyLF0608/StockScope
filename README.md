# StockScope MVP V1.0

本地运行的中国 A 股及境内指数行情演示应用。React 前端通过真实 REST HTTP 请求获取 FastAPI 返回的报价、指标和历史行情。**所有行情均为 Mock 模拟数据，不代表真实或实时市场行情。**

## 技术栈与架构

前端：React 19、Vite、TypeScript、Tailwind CSS、TradingView Lightweight Charts 5.3.0。
后端：Python、FastAPI、Pydantic、Uvicorn；Router → StockService → MockDataAdapter；无数据库和外部行情服务。
前端：组件 → useStockData → services/api.ts → FastAPI；报价与历史整组更新，取消过期请求，并通过搜索序号防止旧结果覆盖。

本次实测版本：Node.js 24.14.0、npm 11.9.0、Python 3.12.4、React 19.3.1、Vite 7.3.8、TypeScript 5.8.3、Tailwind CSS 4.3.5、Lightweight Charts 5.3.0、FastAPI 0.165.0、Pydantic 2.14.4、Uvicorn 0.54.0。未升级或重新安装依赖。

## 目录结构

```text
StockScope/
├── backend/
│   ├── app/
│   │   ├── adapters/mock_data_adapter.py
│   │   ├── services/stock_service.py
│   │   ├── routers/stocks.py
│   │   ├── schemas.py
│   │   └── main.py
│   ├── tests/                    # 单元、实际 HTTP、跨进程测试
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/           # 搜索、报价、图表、指标、自选股
│   │   ├── hooks/useStockData.ts
│   │   ├── services/api.ts
│   │   ├── types/stock.ts
│   │   ├── utils/
│   │   ├── App.tsx
│   │   ├── main.tsx
│   │   └── styles.css
│   ├── public/                  # 页面图标、图表版权许可
│   ├── tests/                   # HTTP、格式、Chrome 测试及截图
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── vite.config.ts
│   └── tsconfig*.json
├── docs/
│   ├── api-contract.md
│   ├── phase2-report.md
│   └── phase3-final-report.md
├── .env.example
├── .gitignore
└── README.md
```

虚拟环境、node_modules、dist、Python 缓存及 Chrome 测试配置为本地生成目录，不属于源文件清单。

## Windows 环境要求

Windows 11 / PowerShell，Python 3.10+，Node.js 20.19+ 或 22.12+ 的受支持版本，npm。当前工作区已具备 backend/.venv 和 frontend/node_modules，直接复用，无需重新安装。正常使用网页不需要浏览器自动化依赖。

## 启动后端

在项目根目录打开一个 PowerShell 终端：

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

无需激活虚拟环境。必须在 backend 内运行，以便 Python 导入 app。

## 启动前端

在项目根目录另开一个 PowerShell 终端：

```powershell
cd frontend
npm run dev -- --host 127.0.0.1
```

两端终端都需保持运行，按 Ctrl+C 停止。若端口被占用，先确认并停止之前启动的本项目服务。联调使用 5173；Vite 自动改用其他端口后，该来源不在当前后端 CORS 允许列表中。

## 本地地址与环境变量

| 用途 | 地址 |
| --- | --- |
| 前端网页 | http://127.0.0.1:5173/ |
| 后端服务说明 | http://127.0.0.1:8000/ |
| 健康检查 | http://127.0.0.1:8000/api/v1/health |
| Swagger | http://127.0.0.1:8000/docs |
| OpenAPI JSON | http://127.0.0.1:8000/openapi.json |

前端 API 基地址默认为 http://127.0.0.1:8000/api/v1。需要覆盖时，从项目根目录执行：

```powershell
Copy-Item .env.example frontend/.env.local
```

编辑 frontend/.env.local 中的 VITE_API_BASE_URL，之后重启 Vite。该变量在生产构建时写入产物，修改后需重新构建。后端 CORS 仅允许 http://127.0.0.1:5173 和 http://localhost:5173。

## 功能与 API

默认展示 SZ399001 深证成指。支持代码、中文名称和预置拼音别名搜索、建议列表上下键/Enter/Escape、七个预设自选股、面积图/K 线、分时/5日/1月/1年、十字光标与 OHLCV、成交量、缩放拖动、八项指标、涨跌配色切换，以及加载、空结果、请求错误、空图表和重试恢复。

API 前缀 /api/v1，完整字段见 [API 契约](docs/api-contract.md)。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | /health | status、data_source、UTC timestamp |
| GET | /stocks/search?q=贵州茅台 | items：symbol、name、market、exchange |
| GET | /stocks/{symbol}/quote | 报价、涨跌、八项指标、Mock 标记和时间 |
| GET | /stocks/{symbol}/history?range=1D | symbol、range、OHLCV points |

历史周期：1D 48 点、5D 5 点、1M 20 点、1Y 240 点。日线日期为 YYYY-MM-DD，分时为带时区的 ISO 8601 时间。统一错误格式为 `{"error":{"code":"...","message":"..."}}`；非法代码/周期 422，未支持指数代码 404，合法未知 A 股代码返回确定性模拟标的。

## Mock 数据说明

预置贵州茅台、宁德时代、中国平安、美的集团、平安银行、上证指数、深证成指。000001 为平安银行，SH000001 为上证指数。

SHA-256 按代码生成确定性种子，重复请求和进程重启不改变同一标的行情。历史固定截至 2026-11-27，排除周末，不包含完整交易所节假日日历。最新报价与各周期末点一致；OHLC、成交量、涨跌及成交额关系经测试验证。成交额简化为末价乘成交量，并非真实逐笔统计。

报价始终返回 is_mock=true、data_source=mock。股票为人民币，指数为点数；成交量按模拟股数显示，不误换为手；指数 PE 和市值显示“—”，后端既有合成字段不作为有效指数指标展示。

## 验证与构建

保持两端服务运行，再执行：

```powershell
# 项目根目录
cd backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
cd ../frontend
node tests/api-http.mjs
node --test tests/format.test.mjs
npm run build
```

2026-11-27 最终实测：后端 11/11、前端 HTTP 联调通过、格式测试 4/4、Chrome 检查 25/25、生产构建通过。详见 [最终验收报告](docs/phase3-final-report.md)。

按用户本次指令于同日 17:22 起重新启动并完整复验，结果仍全部通过，未修改产品代码。最新证据保存在 frontend/tests/artifacts/phase3/recheck/，命令、结果和截图见最终报告第 14 节；此前测试记录保留。

浏览器测试复用 tests/browser-phase2.py、本机 Chrome 和系统 Python 已有的 websocket-client，不下载浏览器。先从项目根目录启动测试专用 Chrome（仅用于本地隔离测试）：

```powershell
$chromeProfile = Join-Path (Get-Location) 'frontend\.browser-profile'
& 'C:\Program Files\Google\Chrome\Application\chrome.exe' --headless=new --no-sandbox --disable-gpu --in-process-gpu --no-proxy-server --disable-background-networking --disable-extensions --no-first-run --no-default-browser-check --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222 "--user-data-dir=$chromeProfile" about:blank
```

另开终端：

```powershell
cd frontend
python tests/browser-phase2.py --artifacts tests/artifacts/phase3 --report browser-phase3.json
```

脚本执行真实点击、键盘和 HTTP 检查；错误测试主动阻断请求，空图表测试仅在测试中注入空历史响应。这些测试不修改后端数据或产品代码。

## 已知限制

- 仅为本地 Mock 演示，无真实行情、实时推送、交易、账号、数据库、自选股增删或持久化。
- 未知代码按前缀生成，不校验是否为真实上市证券；拼音仅支持预置别名。
- 已验收本机 headless Chrome 三种视口，未覆盖真实手机触控、其他浏览器、长时间运行和生产托管环境。
- Swagger HTML/OpenAPI 已通过 HTTP 检查；Swagger UI 的外部 CDN 资源离线时可能无法加载。
- 4173 预览端口只用于构建资源检查，当前 CORS 不允许该来源；完整本地联调使用 5173。
- 不包含云端部署、GitHub 发布及 LaTeX 报告。Phase 3 完成后暂停。
