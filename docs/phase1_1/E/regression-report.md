# StockScope V1.1-E 最终回归报告

测试日期：2026-11-30。前端 `http://127.0.0.1:5173/`，FastAPI `http://127.0.0.1:8000`，本机 headless Chrome CDP `127.0.0.1:9222`。以下是 E 阶段新执行的结果，不引用历史通过结果代替本次测试。

## 已通过

| 检查 | 本阶段执行 | 实际结果 |
| --- | --- | --- |
| 后端完整测试 | backend：`.\.venv\Scripts\python.exe -m unittest discover -s tests -v` | 11/11 通过，1.650 秒 |
| 前端 HTTP 联调 | frontend：`node tests/api-http.mjs` | PASS；Vite 转换前端 API 模块实际请求本地 FastAPI，股票、历史、未知合法码、非法码场景通过 |
| 格式测试 | frontend：`node --test tests/format.test.mjs` | 4/4 通过 |
| Chrome 原有全功能回归 | frontend：`python tests/browser-phase2.py --artifacts tests/artifacts/phase1_1/E --report browser-v1_1-e.json` | 25/25 通过；默认指数、搜索与键盘、七标的切换、四周期、面积/K线、OHLCV、缩放/拖动、配色、加载、竞态、API 错误重试、空图恢复均覆盖 |
| A/B/C/D 专项重跑 | `python tests/browser-v1_1-b.py`、`browser-v1_1-c.py`、`browser-v1_1-d.py` | 分别 4/4、11/11、15/15 通过；原始摘要在 `B-special.txt`、`C-special.txt`、`D-special.txt` |
| E 六视口专项 | frontend：`python tests/browser-v1_1-e.py` | 7/7 通过：360、390、768、1024、1440、1920 视口及异常检查 |
| TypeScript/Vite 生产构建 | frontend：`npm run build` | 通过，TS 检查成功，Vite 47 modules，2.28 秒，无构建警告 |
| Console/Network | Chrome CDP 回归脚本采集 | 未捕获异常 0、console.error 0、非预期浏览器日志错误 0、非预期网络失败 0；299 个成功 API response。主动阻断的恢复场景单独标注 |
| Git whitespace | 根目录：`git diff --check` | 退出码 0，通过；Git 提示部分既有工作区文件下次写入会由 LF 转为 CRLF，没有 whitespace error |
| 敏感信息模式扫描 | Python 扫描 205 个 `git ls-files -co --exclude-standard` 文件 | token/凭据模式匹配 0。唯一敏感名称匹配为 `.env.example`，内容仅 `VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1` 示例地址，无凭据 |
| 范围/历史证据保护 | E 起始哈希与结束比较 | 94 个既有文件均未变化；无产品源码变更，A–D 历史证据保留 |

## 六视口实测数据

机器读数见 `responsive-v1_1-e.json`。360、390、768、1024、1440、1920px 下 document width 均不超过 viewport；控件最小高度 28px；指标子项和 chart toolbar 无溢出。360/390 图表 310px 高，其余 420px。360/390/768 下自选行情带自身横向滚动且页面不溢出。搜索建议左右边界在视口内，并使用 `elementFromPoint` 验证可点击。

每个视口的最终页面截图：

- `frontend/tests/artifacts/phase1_1/E/final-360.png`
- `frontend/tests/artifacts/phase1_1/E/final-390.png`
- `frontend/tests/artifacts/phase1_1/E/final-768.png`
- `frontend/tests/artifacts/phase1_1/E/final-1024.png`
- `frontend/tests/artifacts/phase1_1/E/final-1440.png`
- `frontend/tests/artifacts/phase1_1/E/final-1920.png`

搜索下拉截图对应 `search-{width}.png`。`first-load.png`、`search-error.png`、`watchlist-error.png`、`history-api-error.png` 为 D 专项测试在 E 证据目录中新生成的状态截图。PNG 已人工检查。

## 未通过

最终重跑项目：无。

## 未执行 / 环境限制

- 未执行真实公网部署或生产域名 Network 检查；任务明确禁止部署。
- 未在真实手机/平板设备检查触控、惯性滚动及物理像素；使用桌面 Chrome 视口模拟。
- 未测试非 Chrome 浏览器。
- 敏感扫描是针对常见密钥/token 模式的静态扫描，不构成对所有编码或二进制秘密的取证保证；本仓库为本地 MVP，无个人文件路径命中。

## 最终结论

本地前后端、交互、响应式、Console/Network 和构建验收项目全部通过。受环境/范围限制的验证已列明。没有未通过的验收项目。本阶段结束后停止，等待用户确认；不进入公网部署或 Git 发布。
首次视口测试脚本因未序列化的 CDP 返回字段出现 harness KeyError；修订为在浏览器上下文直接检查滚动尺寸后，重新执行完整六视口测试并通过 7/7。此为测试脚本校验写法问题，不是产品缺陷；`responsive-failure.png` 保留初次调试图，最终截图采用 `final-*` 文件。
