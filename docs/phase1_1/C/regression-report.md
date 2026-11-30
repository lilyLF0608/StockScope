# StockScope V1.1-C 回归报告

测试日期：2026-11-30。测试服务：Vite `http://127.0.0.1:5173/`，FastAPI `http://127.0.0.1:8000`，Chrome CDP `127.0.0.1:9222`。复用现有环境，无依赖安装或升级。

## 实际测试

| 工作目录 | 命令 | 结果 |
| --- | --- | --- |
| backend | `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` | 11/11 通过；含四周期 OHLCV、一致性、确定性及 API 契约 |
| frontend | `node tests/api-http.mjs` | PASS；前端请求模块真实联调本地 FastAPI |
| frontend | `node --test tests/format.test.mjs` | 4/4 通过 |
| frontend | `python tests/browser-phase2.py --artifacts tests/artifacts/phase1_1/C --report browser-v1_1-c.json` | Chrome 25/25 通过；含周期、图表类型、十字光标 OHLCV、缩放拖动、颜色、加载、竞态、错误恢复、搜索、自选和三尺寸 |
| frontend | `python tests/browser-v1_1-c.py` | 11/11 通过；实际配置、八项指标选择、数据映射、两种配色及面积/K线三尺寸 |
| frontend | `npm run build` | TypeScript 和 Vite build 通过，47 模块，2.43 秒，无构建警告 |
| 根目录 | `git diff --check` | 通过；输出只有已有工作区文件换行 CRLF 提示 |

图表专项检查实际读取 Lightweight Charts 实例选项：版本 5.3.0、蓝色线 `#35B9FF`、渐变顶部 `#35B9FF52`、底部透明、十字点半径 4、末价线启用、背景 `#0A111D`、归属标识启用、2 个 pane。四周期分别 48/5/20/240 点。逐点将 chart area close、candlestick OHLC、volume 与同一 range 的后端 history 比较，全部一致。配色切换核验蜡烛 body、wick、成交量颜色变化，蓝色面积线、图表实例和数据不变。

八项指标依次通过点击/`aria-pressed`、说明显示、数值保持不变与键盘焦点检查。无新计算指标。

## 截图

`frontend/tests/artifacts/phase1_1/C/`：`final-1440.png`、`final-1024.png`、`final-390.png` 为分时面积图完整页；`area-{1440,1024,390}.png` 和 `candles-{1440,1024,390}.png` 为两种类型图表视图。最终截图已实际查看，页面宽度无溢出；图表桌面/平板 420px、移动 310px，工具栏不溢出。

原始证据包括 `backend-tests.txt`、`api-http.txt`、`format-tests.txt`、`browser-run.txt`、`chart-run.txt`、`build.txt`、`chart-and-metrics.json`、`file-scope.json` 和 `baseline-hashes.json`。检查显示 Console 异常、console error 和非预期 Network 失败均为 0，见 `browser-v1_1-c.json`。

## 未验证

未验证真机触控、其他浏览器、生产托管或长时间运行。页面布局为本地 Chrome 视口模拟，不代表所有设备的视觉测试。

**结论：V1.1-C 验收完成，停止于本阶段并等待用户确认。**
