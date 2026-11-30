# StockScope V1.1-D 回归报告

测试日期：2026-11-30。前端 `http://127.0.0.1:5173/`，FastAPI `http://127.0.0.1:8000`，Chrome CDP `127.0.0.1:9222`。复用本机依赖，无安装/升级。

## 实际执行

| 目录 | 命令 | 结果 |
| --- | --- | --- |
| backend | `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` | 11/11 通过，1.588 秒 |
| frontend | `node tests/api-http.mjs` | 通过；Vite 转换的真实 API 请求联调 |
| frontend | `node --test tests/format.test.mjs` | 4/4 通过 |
| frontend | `python tests/browser-phase2.py --artifacts tests/artifacts/phase1_1/D --report browser-v1_1-d.json` | Chrome 25/25 通过；包括周期、K线、成交量、十字光标、拖动/缩放、配色、八项数值、竞态、API 错误恢复、空图恢复、搜索和七个行情切换 |
| frontend | `python tests/browser-v1_1-d.py` | Chrome 专项 15/15 通过 |
| frontend | `npm run build` | TypeScript + Vite 通过，47 模块，2.35 秒，无构建警告 |
| 根目录 | `git diff --check` | 通过；仅显示部分文件即将统一为 CRLF 的 Git 提示 |

专项交互真实检查搜索聚焦 ring、加载、中文名称/代码分层、键盘上下/Enter/Escape、无结果/非法代码/请求错误及重试。人为延迟旧查询后发起新查询，新结果保持最终选择。模拟一张自选报价失败时显示“暂不可用”而非伪造数值，重试后七张卡片恢复；七个预设卡价格对照 API JSON，全部一致。390px 键盘聚焦和自动滚动也通过。

混合状态测试将股票搜索、切换、颜色模式、5 日周期、K 线类型连续交错，并注入旧股票请求延迟；最终报价/指标/选中标的对应同一股票，周期和图表状态保持预期。未知合法代码正确显示且不错误选中预设卡。阻断历史 API 后主错误状态重试恢复成功。Reduced motion 模拟下转场及进入动画关闭。无未捕获浏览器异常；原回归报告 Network/Console 检查无非预期失败。

## 尺寸与截图

最终页面和搜索下拉已在 1440、1024、390px 视口各实际检查；页面无横向溢出，弹层在视口内且选项可点。最终截图：

- `frontend/tests/artifacts/phase1_1/D/final-1440.png`
- `frontend/tests/artifacts/phase1_1/D/final-1024.png`
- `frontend/tests/artifacts/phase1_1/D/final-390.png`

状态截图：`first-load.png`、`search-error.png`、`watchlist-error.png`、`history-api-error.png`；搜索视口截图为 `search-{1440,1024,390}.png`。原始日志为 `backend-tests.txt`、`api-http.txt`、`format-tests.txt`、`browser-run.txt`、`interactions-run.txt`、`build.txt`，机器可读记录为 `browser-v1_1-d.json` 和 `interactions-v1_1-d.json`。

## 未验证

未测试真机触控、其他浏览器、云环境及长时间运行。无未通过的最终验收项；测试期间专项脚本的早期断言经修正后重新执行，最终 15/15 通过，原始最终通过结果已归档。

**结论：V1.1-D 验收通过；停止于 D 阶段，等待用户确认。**
