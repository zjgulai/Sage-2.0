# ADR-004: Stitch Apple HIG 双模设计系统、全站零渐变契约、Blueprint Inspector 门禁与 D04-05 命名隔离

- **状态**: 已采纳 (Accepted)
- **灵魂仓追认**：已由 `Sage-Native-soul` D-66 追认清单（Q66-1）追认（2026-12-18）；语义权威在灵魂仓，本 ADR 为实现记录。
- **日期**: 2026-12-17
- **关联总纲**: [00-MASTER-PLAN.md](../00-MASTER-PLAN.md)
- **设计真源**: Stitch 项目 `projects/15574316014728000822` → `Sage Store Web — Design System` (`node_9272404092578935415`)

---

## 1. 背景与体验/安全治理诉求

在跨团队交付 AI SaaS 商店界面时，常见三类工程退化问题：
1. **LLM 视觉漂移与廉价渐变泛滥**：前端组件开发中极易混入未经授权的紫蓝霓虹渐变（`bg-gradient-to-r`、`linear-gradient`）、非对称圆角及跳动不等宽数字，破坏 Apple HIG 的克制企业级信任感。
2. **调试检视器泄漏至生产环境**：Stitch 设计稿中用于向架构师/实施工程师解释底层契约映射的右侧 **32px 折叠式 `Blueprint Inspector`** 若在生产环境默认可见或打包入公开 DOM，会干扰真实跨境卖家心智并暴露内部组件元数据。
3. **内部研发代号穿透至卖家界面（`D04-05` 违规）**：知识库分层代号（`K0`–`K8`）、业务场景研发编码（`SCN-*`、`BVS-*`）、战略域编号（`D01`–`D10`）、Store 任务卡编号（`ST-*`）及内部执行器代号（如 `SV-Agent`、`AD Agent`，见既有门禁 `tests/store-ui.cjs:164`）若仅靠前端 CSS 隐藏或前端 JS 过滤，仍会在浏览器 DevTools Network JSON 载荷中被卖家与竞品直接截获。

---

## 2. 核心架构裁决

### 2.1 Apple HIG 双模语义变量精确落地规范
`web-store/src/styles/tokens.css` 与 `tailwind.config.ts` 必须 1:1 绑定 Stitch `node_9272404092578935415` 核验出的语义 Token，通过 `<html>` 根节点的 `:root`（Light）与 `.dark`（Dark）自动切换，确保两套模式下正文对比度均 `>= 4.5:1`（WCAG AA）：

| 语义 Token 名称 | Light Mode (`:root`) | Dark Mode (`html.dark`) | 用途边界 |
| :--- | :--- | :--- | :--- |
| `--color-primary` | `#396397` | `#396397` | 主操作按钮实色填充（与官网 `visual-draft.css:95` 品牌钢蓝完全一致） |
| `--color-primary-hover` | `#2F5585` | `#2F5585` | 主按钮悬停/焦点态 |
| `--color-primary-text` | `#396397` | `#80A8DA` | 浅底/深底下的高可读性钢蓝文字与高亮标签 |
| `--color-on-primary` | `#FFFFFF` | `#FFFFFF` | 主按钮文字 |
| `--color-surface` | `#FFFFFF` | `#1C1C1E` | 一级卡片与主内容画布 |
| `--color-surface-soft` | `#F5F5F7` | `#2C2C2E` | 二级底色、表头、分段控件槽位 |
| `--color-surface-tint` | `#EDF3F9` | `#223044` | 品牌浅蓝语义衬底（如「已上架」徽标、Credits 共用说明卡） |
| `--color-on-surface` | `#1D1D1F` | `#F5F5F7` | 一级标题与正文主墨色 |
| `--color-on-surface-muted` | `#6E6E73` | `#A1A1A6` | 辅助说明、表头标签、次要元数据 |
| `--color-border` | `#E5E5EA` | `#38383A` | `1px` 发丝级分割线（Hairline Border） |
| `--color-hero-surface` | `#141820` | `#141820` | 跨亮暗双模恒定深碳石板色顶带（`on-hero: #F5F5F7`, `on-hero-muted: #B9BDC6`） |
| `--color-success` / `soft` | `#15803D` / `#DCFCE7` | `#30D158` / `#143A20` | 运行时门禁就绪、验收通过、宿主回执成功 |
| `--color-warning` / `soft` | `#B45309` / `#FEF3C7` | `#FFB340` / `#422E10` | 仅样例可试跑、无法判断未计费、申诉临期（<24h） |
| `--color-error` / `soft` | `#963D32` / `#FDF2F1` | `#FF6961` / `#441C1A` | 门禁阻断、运行失败、吊销操作 |

- **版式、圆角与动效契约**：
  - 字体栈：正文与标题采用 `-apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "PingFang SC", "Noto Sans SC", sans-serif`；API Key、运行单号（`R2026...`）、报价码（`Q...`）、请求 ID 与代码块强制使用 `"SF Mono", "JetBrains Mono", ui-monospace, monospace`（`13px/20px`）。
  - 同心圆角层级：`sm: 4px`（状态徽标）、`DEFAULT: 8px`（输入框与标准按钮）、`md: 12px`（卡片/数据表/提示条）、`lg: 16px`（定价卡/弹窗）、`xl: 20px`（Hero 容器）、`full: 9999px`（胶囊 CTA / 分段控制器 / Apple Switch）。
  - 空间与顶栏：桌面最大容器宽 `1360px`（水平内边距 `56px`，平板 `40px`，`<=1180px` 抽屉折叠，`<=760px` 单列 + **390px 移动端底部拇指热区吸底栏**）；全局顶栏采用 Liquid Glass 半透明毛玻璃（桌面高 `64px`、移动高 `56px`，`backdrop-filter: saturate(180%) blur(20px)` + `1px` 底部发丝边框）。
  - 阻尼弹簧动效：微交互统一使用 `active:scale-[0.97]` 与临界阻尼曲线 `cubic-bezier(0.22, 1, 0.36, 1)`（入场 `240ms`、状态切换 `150ms`），并在 `@media (prefers-reduced-motion: reduce)` 下全面关闭位移与缩放过渡。

### 2.2 全站零 CSS 渐变硬契约（Zero-Gradient Hard Contract）
1. **设计铁律**：`web-store/` 全站所有背景、卡片、按钮、徽标、边框、骨架屏与遮罩层**一律采用纯色语义 Token + `1px` 发丝线 + 毛玻璃半透明叠加（`rgba` / `color-mix` 纯色透明度）表达层次，严禁使用任何 CSS 渐变函数**。
2. **禁止清单**：
   - CSS 原生函数：`linear-gradient(`、`radial-gradient(`、`conic-gradient(`、`repeating-linear-gradient(`、`repeating-radial-gradient(`；
   - Tailwind 渐变工具类：`bg-gradient-to-*`、`bg-linear-*`、`bg-radial-*`、`from-*`、`via-*`、`to-*`；
   - React 内联样式：`style={{ background: '...gradient...' }}` 及 SVG 装饰背景内的 `<linearGradient>` / `<radialGradient>`（唯一豁免项：官网共享冻结品牌 Logo 文件 `assets/brand/sage-logo-*.svg`，因其属于受 `docs/BILLING_DEVELOPMENT.md:14-24` 保护的注册商标图形资产，Store 仅以 `<img src="/assets/brand/...">` 外链引用，不在 `web-store/` 内新建任何渐变 SVG）。
3. **CI 编译期断路器**：
   - 在 `tailwind.config.ts` 中显式设置 `backgroundImage: {}` 清空默认渐变预设；
   - 新增 `scripts/check-store-design-gates.mjs`，在 `npm run build` 前后同时扫描 `web-store/src/**/*` 源码与 `web-store/out/_next/static/css/*.css` 编译产物，检出任何 `gradient(` 字样直接报错阻断构建。

### 2.3 全量数值 `tabular-nums` 强制对齐规范
1. **覆盖范围**：所有涉及金额、单价、小写计费单位 `credits`（文案铁律：计费单位永远写全小写 `credits` 或单数 `0 credit`，与 Stitch Design System Voice 规范一致）、预算额度、预留中额度、样本条数、代理 NPS 区间、倒计时（设备码 15m / 报价 30m / 申诉截止剩余小时）、时间戳、版本号、运行单号、来源 IP 的 DOM 节点，**100% 强制应用 `font-variant-numeric: tabular-nums`（Tailwind `tabular-nums`）**。
2. **组件级收口**：在 `web-store/src/components/ui/Numeric.tsx` 提供 `<Numeric>` 与 `<CreditsAmount>` 基础原语组件，并在全局样式表对 `td[data-numeric="true"], .tabular-nums, time, code` 默认开启 `font-variant-numeric: tabular-nums lining-nums`。

### 2.4 `Blueprint Inspector`（32px 折叠检视器）生产默认隐藏门禁
1. **职责定位**：`Blueprint Inspector` 是桌面端右侧宽 `32px` 的可展开折叠式架构检视条，仅用于在本地研发与内部架构走查（Stage QA）时实时查看当前视图绑定的契约版本、状态机节点与合成夹具 ID。
2. **生产物理剔除机制**：
   - 由编译期环境变量 `NEXT_PUBLIC_ENABLE_BLUEPRINT_INSPECTOR` 控制，默认值为 `'false'`；`Dockerfile` 的 `store-build` 生产构建阶段硬编码 `NEXT_PUBLIC_ENABLE_BLUEPRINT_INSPECTOR=false`。
   - 代码层采用条件动态引入与静态死代码消除（Dead-Code Elimination）：当该开关不为 `'true'` 时，根布局直接返回 `null`，Webpack/Turbopack Tree-Shaking 将整个 `components/dev/BlueprintInspector` 模块从生产 bundle 中物理剔除——**生产静态包 `dist/store/` 中既无 32px 折叠栏 DOM，也无任何快捷键或 URL 参数可将其唤醒**。

### 2.5 `D04-05` 卖家命名隔离（后端默认序列化层剥离，严禁仅靠前端隐藏）
1. **核心安全原则**：前端 UI 不渲染只是最后一道视觉防线；**真正的隔离边界必须设在 Django 公开/租户 API 的默认出站序列化层（`backend/store_serializers.py`）**。任何面向匿名访客、普通卖家成员、企业 Owner、远程 MCP 客户端（`/mcp/v1`）及桌面宿主（`/api/desktop/store/*`）的 HTTP JSON 响应，在离开服务端前必须物理剥离全部内部研发与架构编码。
2. **受控剥离与阻断的内部编码族清单**：

| 内部编码模式（正则） | 内部含义举例 | 卖家端公开替代语义 |
| :--- | :--- | :--- |
| `\bST-[A-Z0-9-]+\b` | Store 内部工作项/规格编号（如 `ST-014`） | 公开 `slug`（如 `voc-opportunity-insight`）或公开显示名 |
| `\bD(?:0[1-9]|10)(?:-[A-Z0-9]+)?\b` | 内部十域架构/工作包编号（如 `D01`、`D04-05`、`WP-D01-06`） | 8 大公开业务域中文/英文名（如 `产品与创新`、`渠道经营`） |
| `\bSCN-[A-Z0-9-]+\b` | 内部场景研发编码（如 `SCN-003`） | 公开经营场景文案（如 `新品机会与老品改良 · 机会点发现`） |
| `\bBVS-[A-Z0-9-]+\b` | 内部业务验证集/价值切片编号（如 `BVS-02`） | 完全剥离，不出境 |
| `\bK[0-8](?:-[A-Z0-9]+)?\b` | 内部知识库九级分层研发代号（`K0`～`K8`） | `desktop_governance` 公开 6 层所有权枚举（`personal` / `org` / `business_domain` / `business_scenario` / `company` / `sage_pack`） |
| `SV-Agent` / `AD Agent` / `ExecutionLedger` 字段 | 内部执行器与底层 LLM/语料供应商遥测（`cost_micros`、`provider`） | 完全剥离（延续 `models.py:825` 与 `tests/store-ui.cjs:164` 既有铁律） |

3. **双层技术实现机制**：
   - **第一层：显式白名单 DTO 投影（Allowlist Projection）**：所有 Store 公开与租户序列化函数严禁使用 `model_to_dict()` 或透传原始 `engine` JSON，仅按白名单字段构造字典。
   - **第二层：出站序列化消毒断言器（Outbound Redaction Guard）**：在 `store_serializers.public_json_response(payload)` 出口统一运行递归键值扫描器。开发/测试环境（`SAGE_ENV in ('development', 'test')`）一旦检测到上述正则命中，立即抛出 `AssertionError('D04_05_INTERNAL_CODE_LEAK')` 使测试红灯失败；生产环境（`SAGE_ENV == 'production'`）执行安全剥离并记录脱敏告警日志（不含敏感上下文）。

---

## 3. 验证与门禁断言

1. **零渐变构建门禁**：向测试样式注入 `linear-gradient(...)` 或 `bg-gradient-to-b`，验证 `check-store-design-gates.mjs` 以非零状态码阻断构建。
2. **生产包无 `Blueprint Inspector` 门禁**：扫描生产构建输出 `dist/store/**/*`，断言零 `blueprint-inspector`、`data-blueprint` 字符串残留。
3. **`D04-05` API 穿透负向测试**：在数据库测试夹具的内部备注或扩展元数据中故意写入 `ST-101`、`D04-05`、`SCN-08`、`BVS-01`、`K3`、`SV-Agent`，请求 `/api/store/catalog`、`/api/store/workflows`、`/mcp/v1 (sage_search/sage_describe)`，断言返回报文原始字节流 100% 零命中上述编码。
