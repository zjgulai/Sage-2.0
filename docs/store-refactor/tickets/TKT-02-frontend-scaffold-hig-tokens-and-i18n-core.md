# TKT-02：`web-store/` Next.js 15 脚手架、Apple HIG 双模零渐变 Token、双语架构与同源幂等 Fetcher

- **工单编号**: `TKT-02`
- **并行波次 / 泳道**: `Wave 1`（M1 基座波）· `Frontend Lane`（可与 `TKT-01` 100% 并行）
- **规模**: `large`

---

## ① 目标与 Spec / ADR 锚点

1. 初始化 `web-store/` 工作区（Next.js 15.2 + React 19 + TypeScript strict + Tailwind CSS + Zustand 5），锁定纯静态导出配置，并将开发态 `:8000` API 代理 `rewrites` 严格包裹在 `process.env.NODE_ENV === 'development'` 条件内。
2. 1:1 落地 Stitch `Sage Store Web — Design System`（`node_9272404092578935415`）浅/深双模 CSS 变量、**零 CSS 渐变**编译守卫与全量数值 `tabular-nums` 原语组件。
3. 建立按业务域拆分的零冲突中英双语词典架构（`defineMessages`）、前后端同构 6 维 `OperatingScope` TS 校验器、实时敏感信息脱敏纯函数库，以及支持同源 CSRF、`X-Billing-Account`、`client_request_id` 幂等与弱网 `UNKNOWN` 防重交状态的 API 客户端。
- **权威锚点**: [SPEC-03 §1, §3](../specs/SPEC-03-FRONTEND-WEB-STORE.md) · [ADR-001](../adr/ADR-001-nextjs-static-export-same-origin.md) · [ADR-004](../adr/ADR-004-stitch-hig-design-system-and-d04-05-isolation.md) · [ADR-005](../adr/ADR-005-clean-room-operating-scope-and-entity-ledger-boundary.md)

---

## ② 前置依赖（DAG Prerequisites）

- `PREREQUISITES: N/A`（Wave 1 根工单）。

---

## ③ 独占写入白名单与禁碰红线

### 独占写入文件白名单（Exclusive File Write Scope）
- `web-store/package.json`、`web-store/package-lock.json`、`web-store/.gitignore`
- `web-store/next.config.ts`、`web-store/tsconfig.json`、`web-store/tsconfig.public.json`
- `web-store/tailwind.config.ts`、`web-store/postcss.config.mjs`
- `web-store/scripts/build-public.mjs`、`web-store/scripts/build-internal.mjs`（初始产出最小隔离占位 `out-internal/index.html`，供 `TKT-04` 容器链路先行联调，待 `TKT-08` 替换为完整内部评审台）
- `web-store/src/styles/tokens.css`
- `web-store/src/lib/i18n.ts`、`web-store/src/locales/common.messages.ts`
- `web-store/src/lib/api-client.ts`、`web-store/src/lib/operating-scope.ts`、`web-store/src/lib/sanitization.ts`
- `web-store/src/stores/useSessionAccountStore.ts`
- `web-store/src/components/ui/{Numeric,CreditsAmount,StatusBadge,HairlineCard,SegmentedControl,AppleSwitch,Button}.tsx`
- `web-store/src/app/layout.tsx`、`web-store/src/app/page.tsx`（最小静态构建自检页，`TKT-03` 扩展为 52 路由骨架）
- `web-store/tests/core-primitives.test.mts`（Node 原生 `node:test` 纯函数与构建守卫单测）

### 禁碰红线（No-Touch Redlines）
- **严禁**修改 `backend/**`、`src/**`、`pages/**`、`build.py`、`Dockerfile`、`drafts/**` 或仓库根目录文件。
- **严禁**引入任何需要 Node.js SSR 运行时的特性（Server Actions、`app/api/` Route Handlers、Edge `middleware.ts`、`next/headers`、`cookies()`）。

---

## ④ 核心实现契约

1. **`next.config.ts` 静态导出与开发代理条件隔离（防阻塞硬契约）**：
   - 当 `process.env.NODE_ENV !== 'development'` 时，启用 `output: 'export'`；
   - `basePath: process.env.STORE_BUILD_TARGET === 'internal' ? '/internal/store-official' : '/store'`，`trailingSlash: true`，`images: { unoptimized: true }`；
   - **关键防坑**：`async rewrites()` **必须且仅能**在 `process.env.NODE_ENV === 'development'` 时注入对象（代理 `/api/:path*`、`/oauth/:path*`、`/mcp/:path*`、`/pages/:path*`、`/assets/:path*`、`/install/:path*` 至 `http://127.0.0.1:8000`），确保生产 `next build` 静态导出零报错、零 `rewrites` 失效警告。
2. **Stitch `node_9272404092578935415` 双模 Token 与零渐变门禁**：
   - `tokens.css` 完整定义 `:root`（Light）与 `html.dark`（Dark）语义变量（`--color-primary: #396397`、`--color-surface`、`--color-surface-soft`、`--color-surface-tint`、`--color-hero-surface: #141820`、`--glass-surface-bg`、`--glass-backdrop-filter: saturate(180%) blur(20px)`、临界阻尼弹簧 `cubic-bezier(0.22, 1, 0.36, 1)` 及 `@media (prefers-reduced-motion: reduce)` 降级）。
   - `tailwind.config.ts` 显式设置 `backgroundImage: {}` 禁用全部 Tailwind 渐变类；`scripts/build-public.mjs` 在编译前后扫描 `src/` 与 `out/_next/static/css/*.css`，检出任何 `gradient(` 或 `<linearGradient` / `<radialGradient` 立即 `process.exit(1)`。
   - `<Numeric>` 与 `<CreditsAmount>` 强制绑定 `tabular-nums`，并写死小写单位规则（`0` → `"0 credit"`，非零 → `"${n} credits"`，严禁出现大写 `"Credits"`）。
3. **同源 Session / CSRF / 幂等 / `UNKNOWN` 防重交 Fetcher（`src/lib/api-client.ts`）**：
   - `credentials: 'same-origin'`, `cache: 'no-store'`；启动时从 `GET /api/auth/session` 读取 `csrf_token`、`authenticated`、`accounts`、`active_account_id` 存入 `useSessionAccountStore`。
   - 所有非 `GET/HEAD` 请求自动附加 `X-CSRFToken`；账户域请求自动附加 `X-Billing-Account: <activeAccountId>`；收到 `409 ACCOUNT_CHANGED` 立即广播全局租户缓存清空事件并重拉 `/api/auth/session`。
   - 提供 `createIdempotentMutation({ generateRequestId })` 原语：每次新意图固定一个 UUID v4 `client_request_id`；当遇到网络超时（`AbortSignal.timeout(10000)`）、断网或 `502/504` 时，返回确定性 `{ outcome: 'UNKNOWN_PENDING_VERIFY', clientRequestId }` 状态对象并冻结 `clientRequestId`，物理禁止自动静默生成新 ID 重交。
4. **模块化双语架构（`src/lib/i18n.ts`）**：
   - 提供 `defineMessages({ zh: {...}, en: {...} })` 类型安全工厂（编译期校验 `zh` 与 `en` 键集合 100% 对称），各后续工单仅在 `src/locales/<domain>.messages.ts` 新增各自文件，互不触碰共享词表。

---

## ⑤ Stitch Node ID 索引

- **`node_9272404092578935415`**：`Sage Store Web — Design System`（色彩、字阶 `display-lg`～`mono-sm`、圆角 `4px`～`9999px`、间距 `4px`～`56px`、Badge / Button / Card / Table / Segmented Control / Apple Switch 原语真源）。

---

## ⑥ 自动化测试命令与必测负例断言（DoD）

```bash
# 1. 严格依赖安装与 TypeScript 零错误检查
npm --prefix web-store ci --ignore-scripts
npm --prefix web-store run typecheck

# 2. 纯函数原语与零渐变断路器单测
node --test web-store/tests/core-primitives.test.mts

# 3. 生产静态导出构建验证（验证 NODE_ENV=production 下无 rewrites 冲突，正常生成 out/index.html）
npm --prefix web-store run build

# 4. Kander 交付自检与秘密扫描
kander check delivery --base "$BASE_SHA" --json
```

### 必测负例断言（全部写入 `web-store/tests/core-primitives.test.mts`）
- [ ] **零渐变拦截负例**：向扫描函数喂入包含 `linear-gradient(...)`、`radial-gradient(...)`、`bg-gradient-to-r`、`<linearGradient>` 的样式/JSX 夹具，断言 100% 检出并抛错。
- [ ] **弱网 `UNKNOWN` 冻结 ID 负例**：模拟 `fetch` 抛出 `TimeoutError` / `504`，断言状态跃迁为 `UNKNOWN_PENDING_VERIFY` 且连续调用重试时 `clientRequestId` 保持恒等不变。
- [ ] **`409 ACCOUNT_CHANGED` 防串户负例**：模拟后端返回 `409 {"error": {"code": "ACCOUNT_CHANGED"}}`，断言所有注册到 `registerAccountScopedReset()` 的 Store 切片被立即清空。
- [ ] **Clean-Room 6 维 `OperatingScope` 同构负例**：断言前端 `operating-scope.ts` 对同一 6 维输入计算的规范化 JSON 与 `SHA-256` 与 `SPEC-01 §2` 完全一致，且拒绝未知维度与真实 `B0...` ASIN（在脱敏模式下）。

---

## ⑦ 确定性回滚命令（Rollback）

```bash
git revert --no-edit <TKT-02-merge-commit-sha>
```
