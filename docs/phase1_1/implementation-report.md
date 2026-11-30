# StockScope V1.1-A 实施报告

## 阶段范围

完成 Design Tokens 与基础框架的视觉升级：深海军蓝主题、品牌导航、搜索控件、行情配色控件、通用焦点/状态规则、响应式导航参数。本阶段保留 V1.0 信息结构，未实现或预先侵入 V1.1-B 至 E 的布局与图表改造。

## 修改文件

- `frontend/src/styles.css`：添加全局颜色、间距、字号、容器、圆角、动效及状态 tokens；更新页面/导航/搜索/通用卡片与交互样式；响应式规则使用统一页边距变量，并支持 reduce-motion。
- `frontend/src/components/Header.tsx`：品牌图标置于科技蓝边框底座，新增市场类别副标识。
- `frontend/src/components/MarketColorToggle.tsx`：增加配色标签、`aria-pressed` 状态，保留既有切换接口和行为。
- `frontend/src/utils/market.ts`：以单一调色板集中管理红涨绿跌、绿涨红跌及中性色。

新增验收文件：

- `docs/phase1_1/design-decisions.md`
- `docs/phase1_1/implementation-report.md`
- `docs/phase1_1/regression-report.md`
- `frontend/tests/artifacts/phase1_1/A/` 内截图、浏览器 JSON、测试日志、CSS 检查 JSON 与保护文件哈希。

无产品依赖新增或升级。未修改 `App.tsx`、`StockSearch.tsx`、图表组件或任何后端/API/Mock 文件。

## 设计结果

桌面端导航高度由原约 56px 提升至实测 77px；品牌图标、字标和 CN/A股副标识建立清晰品牌层级。搜索宽度调整为 420px，并增加可视的科技蓝聚焦描边/柔和外环。配色控件使用线框 pill、语义颜色点、文字说明和可访问 pressed 状态。

通用组件使用统一深色背景层级、分割线、字号/间距/圆角变量，交互颜色引用语义 tokens。按钮、搜索建议、自选选中项和指标 hover 反馈一致，并尊重减少动态效果系统设置。没有使用高亮动画、渐变背景或新增图表装饰。

## 保留的逻辑

股票默认值、查询与防抖键盘行为、API HTTP 服务、报价数据 Hook、AbortController 竞态保护、图表实例和生命周期、周期/类型切换、自选股票集合、八项指标、模拟标识均未改动。`marketColors` 只调整颜色值和其集中声明，切换模式接口不变，API 请求和行情计算不受主题影响。

## 视觉验收截图

- 桌面：[1440px](../../frontend/tests/artifacts/phase1_1/A/viewport-1440.png)
- 平板：[1024px](../../frontend/tests/artifacts/phase1_1/A/viewport-1024.png)
- 移动：[390px](../../frontend/tests/artifacts/phase1_1/A/viewport-390.png)
- 移动搜索建议：[390px 聚焦状态](../../frontend/tests/artifacts/phase1_1/A/mobile-search.png)

截图来自本机 headless Chrome 页面截图；三种视口无横向溢出，导航搜索和菜单可见，图表尺寸正常，指标无明显遮盖或重叠。

## 遗留事项

A 阶段验收通过。核心报价中央主视觉和摘要卡片布局、图表科技蓝面积表现及细节、八指标和横向行情带的完整新布局属于后续指定阶段，未提前实现。图表画布仍沿用 V1.0 黑底与 Lightweight Charts 配色，此处只建立基础站点 tokens。
