# StockScope V1.1-A 回归报告

测试日期：2026-11-30。应用服务真实访问地址 `http://127.0.0.1:5173/` 和 `http://127.0.0.1:8000`。未安装或升级依赖。

## 命令及结果

| 工作目录 | 命令 | 实际结果 |
| --- | --- | --- |
| backend | `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` | 11/11 通过，1.904 秒，OK |
| frontend | `node tests/api-http.mjs` | PASS；Vite 转换模块真实 fetch FastAPI：茅台→平安银行、20 个历史点、非法输入错误、合法未知代码 |
| frontend | `node --test tests/format.test.mjs` | 4/4 通过 |
| frontend | `npm run build` | `tsc -b` 与 Vite build 通过，47 modules，3.43 秒；无 TypeScript 阻断、构建警告 |
| frontend | `python tests/browser-phase2.py --artifacts tests/artifacts/phase1_1/A --report browser-v1_1-a.json` | Chrome CDP 25/25 PASS；包括 V1.0 搜索、图表、周期、交互、加载、错误恢复、竞态与三尺寸检查 |
| Chrome/CDP | 自定义 V1.1-A token/focus/color/reduced-motion 检查 | PASS；记录于 `design-system-checks.json` |
| git | `git diff --check` | 通过 |

构建输出：`index.html 0.51 kB`，CSS `18.63 kB / gzip 4.82 kB`，JS `416.32 kB / gzip 133.70 kB`。CSS 增加来自 tokens 与组件样式；JS 增量约 0.27 kB，无新依赖。

## 浏览器检查

实际检查视口 1440、1024、390px。完整 25 项浏览器脚本通过并产生 `browser-v1_1-a.json` 及桌面/平板/移动截图。检查前端 API 返回仍正常、周期和图表按钮仍正常、十字光标/拖动/缩放仍工作、自选切换/指标随服务更新、配色切换不新增请求、竞态/错误恢复继续通过。浏览器错误计数 0，非预期网络失败 0。

独立主题检查实际读取 computed style：

- 背景 `#080D16`、表面 `#0D1522/#111B2A/#18263A`、文字 `#F1F5FA/#91A0B5`、边线 `#243348`、品牌蓝 `#35B9FF`、内容最大宽 `1280px`。
- 桌面导航高度 77px。
- 搜索焦点边线为科技蓝 RGB(53,185,255)，focus ring 存在。
- 默认上涨红 `#F04B55`、下跌绿 `#19D995`；点按配色后 `aria-pressed=true` 且上涨色映射变绿。
- 模拟 `prefers-reduced-motion: reduce` 时搜索 transition duration 为 `0s`。

摘要保存在 `design-system-checks.json`。

## 保护范围校验

在工作区逐文件核对相对 HEAD 内容未变，11 个保护文件包括：

`backend/app/adapters/mock_data_adapter.py`、`backend/app/services/stock_service.py`、`backend/app/routers/stocks.py`、`backend/app/schemas.py`、`docs/api-contract.md`、`frontend/package.json`、`frontend/package-lock.json`、`backend/requirements.txt`、`frontend/src/components/StockChart.tsx`、`frontend/src/services/api.ts`、`frontend/src/hooks/useStockData.ts`。

明细哈希位于 `protected-files.json`。V1.0 原截图/日志保留在原路径，本阶段截图和新日志单独写入 `frontend/tests/artifacts/phase1_1/A/`。

## 实测范围限制

已通过的是本机 Chrome 桌面窗口尺寸模拟、真实 CDP 页面操作、真实本地 API 交互和本机构建。未作真机触控、非 Chrome 浏览器、云托管或长期运行测试；本阶段不涉及这些项目。

**结论：Phase V1.1-A 验收条件通过，现暂停等待用户确认；未进入 V1.1-B。**
