# StockScope V1.1-B 回归报告

测试日期：2026-11-30。真实本地服务：前端 `http://127.0.0.1:5173/`，后端 `http://127.0.0.1:8000`。复用现有 Chrome CDP `127.0.0.1:9222` 及已有依赖，无安装。

## 最终测试

| 工作目录 | 命令 | 实际结果 |
| --- | --- | --- |
| backend | `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` | 11/11，通过，1.745 秒 |
| frontend | `node tests/api-http.mjs` | PASS，真实前端 API 模块经 HTTP 获取茅台、平安银行、历史、合法未知代码，非法代码友好错误 |
| frontend | `node --test tests/format.test.mjs` | 4/4，通过；日期/北京时间、成交量单位、缺失值、颜色模式 |
| frontend | `python tests/browser-phase2.py --artifacts tests/artifacts/phase1_1/B --report browser-v1_1-b.json` | Chrome CDP 25/25，通过 |
| frontend | `python tests/browser-v1_1-b.py` | Chrome CDP 4/4，通过；七标的 HTTP 对照及三种宽度布局 |
| frontend | `npm run build` | `tsc -b` 和 Vite 构建通过，47 模块，2.33 秒；无构建警告 |
| 根目录 | `git diff --check` | 通过；Git 另提示部分文件下次写入时 LF 转 CRLF，属于换行提示 |
| 根目录 | 11 个保护文件与 HEAD 内容对照 | 全部一致，见 `protected-files.json` |

后端包含健康检查、搜索、非法参数、CORS、预置/未知代码、四周期、OHLCV、报价一致性及跨进程确定性检查。10 标的确定性 SHA-256：`dbf60b399ba0608fe47ca803554a5a64edc44673d8245ac7863cd6d36b9e0dd4`。

生产构建：HTML 0.51 kB，CSS 21.46 kB（gzip 5.37），JS 417.92 kB（gzip 134.13）。实际运行 Vite 7.3.8，Lightweight Charts 锁定 5.3.0；未修改依赖。

## 浏览器实际操作

原有 Chrome 脚本覆盖默认深证成指、代码/中文/合法未知代码搜索、非法/无结果、键盘选择与 Escape、平安银行与上证指数区分、四周期、面积/K线、十字光标 OHLCV、缩放拖动、配色切换、指标、七个自选切换、加载、竞态、接口失败重试、搜索失败恢复及空图表恢复。

Console 未捕获异常 0、console.error 0、非预期浏览器错误 0、非预期网络失败 0。记录到成功 API 响应 293 条；恢复测试使用的主动阻断和取消请求单独处理，不计为非预期失败。API 联调脚本自身不模拟浏览器操作；交互结论来自另行执行的 Chrome 测试。

新增 B 检查逐一将行情带七个名称、价格、涨跌额、涨跌幅与真实 FastAPI JSON 对照，并确认 `is_mock=true`、`data_source=mock`。三种宽度均确认报价 → 摘要 → 行情带 → 图表的单列顺序和页面无横向溢出；390px 实际设置并读取行情带 scrollLeft，确认可横向滚动。

## 截图与证据

证据目录：`frontend/tests/artifacts/phase1_1/B/`。A 阶段及 V1.0 原证据保留。

- `final-1440.png`、`final-1024.png`、`final-390.png`：最终完整页面截图，已实际打开检查。桌面/平板信息完整，移动摘要两列、行情带横向滚动，无明显重叠。
- `viewport-1440.png`、`viewport-1024.png`、`viewport-390.png`、`candles-desktop.png`、`mobile-search.png`、`api-error.png`：完整回归脚本运行截图。
- `browser-v1_1-b.json`、`browser-run.txt`：25 项交互结果及 API 请求证据。
- `layout-and-watchlist.json`、`layout-run.txt`：4 项 B 专项检查及所有行情带数据对照。
- `backend-tests.txt`、`api-http.txt`、`format-tests.txt`、`build.txt`：测试原始输出。
- `protected-files.json`：保护文件比较记录。
- `layout-first-run.json`、`layout-first-run.txt`：专项脚本首次失败记录。首次断言误用“文档宽度等于视口宽度”，桌面滚动条占 15px 使实际文档宽度较小。修正为“不大于视口宽度”后复测 4/4；产品代码无需修复。保留原始失败证据。

PowerShell 将 unittest 的 stderr 正常输出包装为 NativeCommandError 样式写入原始日志；测试实际退出码 0，结尾 `Ran 11 tests` / `OK`，没有测试失败。

## 未验证与结论

已验证的是本机 Chrome headless 的真实页面交互和模拟 1440/1024/390px 视口；未验证真机触控、其它浏览器、云部署或长时间运行。视觉检查为截图人工复核，不代表所有设备上的自动视觉比对。

本阶段无未解决的阻断性问题。V1.1-B 完成，停止在本阶段，等待确认。
