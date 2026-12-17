# SPEC-03：`web-store/` Next.js 15 前端工程架构、Stitch 92 屏映射、Zustand 状态机与 Apple HIG 视觉技术规格书

- **文档编号**: `STORE-REFACTOR-SPEC-03`
- **阶段**: Stage 2（`to-spec` · 生产编码与工单拆解基准）
- **上游依据**: `00-MASTER-PLAN.md`、`ADR-001`、`ADR-002`、`ADR-003`、`ADR-004`、`ADR-006`、Stitch 项目 `projects/15574316014728000822`（`node_9272404092578935415` Design System + 92 屏实时核验清单）
- **适用代码域**: `web-store/`（新建独立前端静态导出工作区）

---

## 1. 工程目录树与构建配置锁定

### 1.1 `web-store/` 完整目录结构

```text
web-store/
├── package.json
├── package-lock.json
├── next.config.ts
├── tsconfig.json
├── tsconfig.public.json          # 公开构建物理排除 src-internal/** 与 BlueprintInspector
├── tailwind.config.ts            # backgroundImage: {} 锁死零渐变
├── postcss.config.mjs
├── scripts/
│   ├── build-public.mjs          # 编译公开 /store/ 产物至 web-store/out/ 并执行零泄漏断言
│   └── build-internal.mjs        # 独立编译 /internal/store-official/ 产物至 web-store/out-internal/
├── src/
│   ├── app/                      # 【公开供给面 App Router · 严禁出现 official/admin 目录】
│   │   ├── layout.tsx            # 根 HTML/Head（强制 robots: noindex,nofollow + 双模防闪烁脚本）
│   │   ├── (zh)/                 # 默认简体中文路由组（映射 /store/...）
│   │   │   ├── layout.tsx        # 挂载 5 支柱毛玻璃顶栏、⌘K、吸底栏避让容器、法定 ICP 页脚
│   │   │   ├── page.tsx          # 支柱① 发现目录 (/store/)
│   │   │   ├── detail/
│   │   │   │   ├── page.tsx      # 方案详情查询入口 (/store/detail/?slug=...)
│   │   │   │   └── [slug]/page.tsx # 编译期预渲染全部已知资产与别名 (/store/detail/<slug>/)
│   │   │   ├── trial/page.tsx    # 支柱② 合成样例与受控试用 (/store/trial/)
│   │   │   ├── remote/page.tsx   # 支柱② 远程运行与内联上传/报价/72h验收抽屉 (/store/remote/)
│   │   │   ├── run/page.tsx      # 支柱② 网页运行 6 步独立深链页 (/store/run/?run=R...)
│   │   │   ├── confirm/page.tsx  # 支柱② 超单次上限网页确认页 (/store/confirm/?quote=Q...)
│   │   │   ├── (governance)/     # 支柱③ 我的能力治理中心（共享横向 5 子页二级导航条）
│   │   │   │   ├── layout.tsx    # GovernanceSubNav 横条
│   │   │   │   ├── owned/page.tsx        # 已拥有能力 (/store/owned/)
│   │   │   │   ├── access/page.tsx       # 接入计划与桌面配对 (/store/access/)
│   │   │   │   ├── entitlements/page.tsx # 权益与配额 (/store/entitlements/)
│   │   │   │   ├── version/page.tsx      # 版本与更新策略 (/store/version/)
│   │   │   │   └── exit/page.tsx         # 退出影响与 6 步卸载 (/store/exit/)
│   │   │   ├── gap/page.tsx      # 支柱④ 缺口反馈与三态公开台账 (/store/gap/)
│   │   │   ├── device/page.tsx   # 支柱⑤ OAuth 设备码四步核验 (/store/device/?code=XXXX-9999)
│   │   │   └── console/          # 支柱⑤ 控制台
│   │   │       ├── page.tsx      # 默认落点：运行记录总览 (/store/console/)
│   │   │       ├── runs/page.tsx # 运行记录 (/store/console/runs/)
│   │   │       ├── review/page.tsx # 72h 待验收与申诉 (/store/console/review/)
│   │   │       ├── usage/page.tsx  # 用量明细 (/store/console/usage/)
│   │   │       └── keys/page.tsx   # API Key 与月预算管理 (/store/console/keys/)
│   │   └── en/                   # 【英文 1:1 对称路由树 (/store/en/...) · 复用同一套视图组件】
│   │       ├── layout.tsx        # locale="en" + 法定中文主体与粤 ICP 备页脚保留 lang="zh-CN"
│   │       ├── page.tsx
│   │       ├── detail/ (page.tsx & [slug]/page.tsx)
│   │       ├── trial/page.tsx
│   │       ├── remote/page.tsx
│   │       ├── run/page.tsx
│   │       ├── confirm/page.tsx
│   │       ├── (governance)/ (layout.tsx + owned/ access/ entitlements/ version/ exit/)
│   │       ├── gap/page.tsx
│   │       ├── device/page.tsx
│   │       └── console/ (page.tsx + runs/ review/ usage/ keys/)
│   ├── components/
│   │   ├── shell/                # LiquidGlassHeader, PillarNav, GovernanceSubNav, MobileBottomBar, LegalIcpFooter
│   │   ├── funnel/               # FirstViewportFunnel, SourcingContextBanner, TabbedFacetNavigator, ZeroResultGapCard
│   │   ├── catalog/              # CapabilityCard, DualGateBadge, SevenDimGateList, DeliverableAnatomyTabs, StickyCompareDock, CompareDiffModal
│   │   ├── execution/            # RunDrawer6Step, UploadStep, QuoteLockStep, ProgressStep, Acceptance72hPanel, AppealModal, D0808StopReleaseBanner, MatterBindDialog
│   │   ├── access/               # OperatingScopeForm6D, ReuseDiffPanel, DesktopLaunchCard, ReceiptFourStateTracker
│   │   ├── gap/                  # GapFeedbackGuard, TriageRouteSelector, SanitizationBanner, PublicGapRegistryTable
│   │   ├── cmdk/                 # CmdKPalette
│   │   └── ui/                   # Numeric, CreditsAmount, HairlineCard, SegmentedControl, AppleSwitch, StatusBadge
│   ├── stores/                   # Zustand 状态切片
│   │   ├── useSessionAccountStore.ts
│   │   ├── useSourcingFunnelStore.ts
│   │   ├── useCompareDockStore.ts
│   │   ├── useGapFeedbackStore.ts
│   │   └── useAccessPairingStore.ts
│   ├── lib/
│   │   ├── api-client.ts         # 同源 Session + CSRF + X-Billing-Account + 409 ACCOUNT_CHANGED 统一拦截器
│   │   ├── operating-scope.ts    # 与 backend/store_operating_scope.py 100% 同构的 6 维校验与 SHA-256
│   │   ├── sanitization.ts       # 前端实时 ASIN/PII/密钥检测与一键脱敏替换纯函数
│   │   └── i18n.ts               # 编译期双语强类型词典
│   └── styles/
│       └── tokens.css            # Stitch node_9272404092578935415 双模 CSS 变量与全局 tabular-nums
└── src-internal/                 # 【物理隔离内部评审构建源 · 仅 build-internal.mjs 挂载】
    ├── app/
    │   ├── layout.tsx            # basePath: /internal/store-official + BlueprintInspector 32px 顶部胶囊条
    │   └── page.tsx              # store-official 三权分离与五道硬门评审工作台 (2.5.9 / 2.6.10)
    └── components/
        └── BlueprintInspector.tsx # 仅存在于 src-internal/，公开 src/ 零引用
```

### 1.2 `package.json` 核心依赖精确版本锁定

```json
{
  "name": "@sage/web-store",
  "version": "2.0.0",
  "private": true,
  "engines": { "node": ">=22.0.0 <23.0.0" },
  "scripts": {
    "dev": "next dev --port 3100",
    "typecheck": "tsc --project tsconfig.public.json --noEmit",
    "build:public": "node scripts/build-public.mjs",
    "build:internal": "node scripts/build-internal.mjs",
    "build": "npm run typecheck && npm run build:public && npm run build:internal"
  },
  "dependencies": {
    "next": "15.2.4",
    "react": "19.0.0",
    "react-dom": "19.0.0",
    "zustand": "5.0.3"
  },
  "devDependencies": {
    "@types/node": "22.13.10",
    "@types/react": "19.0.10",
    "@types/react-dom": "19.0.4",
    "autoprefixer": "10.4.20",
    "postcss": "8.5.3",
    "tailwindcss": "3.4.17",
    "typescript": "5.8.2"
  }
}
```

- **TypeScript 严格契约（`tsconfig.json`）**: `"strict": true`, `"noUncheckedIndexedAccess": true`, `"exactOptionalPropertyTypes": true`, `"noImplicitOverride": true`。

### 1.3 `next.config.ts` 静态导出与开发态代理精确配置

```typescript
import type { NextConfig } from 'next';

const isDev = process.env.NODE_ENV === 'development';
const buildTarget = process.env.STORE_BUILD_TARGET === 'internal' ? 'internal' : 'public';

const nextConfig: NextConfig = {
  // 生产构建强制纯静态导出；开发态开启同源 API rewrites 联调 :8000 Django
  ...(isDev ? {} : { output: 'export' }),
  basePath: buildTarget === 'internal' ? '/internal/store-official' : '/store',
  distDir: buildTarget === 'internal' ? 'out-internal' : 'out',
  trailingSlash: true,
  images: { unoptimized: true },
  poweredByHeader: false,
  reactStrictMode: true,
  env: {
    NEXT_PUBLIC_STORE_BUILD_TARGET: buildTarget,
    NEXT_PUBLIC_ENABLE_BLUEPRINT_INSPECTOR: buildTarget === 'internal' ? 'true' : 'false',
  },
  ...(isDev
    ? {
        async rewrites() {
          const backend = process.env.SAGE_BACKEND_ORIGIN ?? 'http://127.0.0.1:8000';
          return [
            { source: '/api/:path*', destination: `${backend}/api/:path*`, basePath: false },
            { source: '/oauth/:path*', destination: `${backend}/oauth/:path*`, basePath: false },
            { source: '/mcp/:path*', destination: `${backend}/mcp/:path*`, basePath: false },
            { source: '/pages/:path*', destination: `${backend}/pages/:path*`, basePath: false },
            { source: '/assets/:path*', destination: `${backend}/assets/:path*`, basePath: false },
            { source: '/install/:path*', destination: `${backend}/install/:path*`, basePath: false },
          ];
        },
      }
    : {}),
};

export default nextConfig;
```

> [!IMPORTANT]
> **内部评审页物理隔离构建机制（`scripts/build-internal.mjs`）**：
> `web-store/src/app/` 中绝不包含 `store-official`。`build-public.mjs` 直接以 `STORE_BUILD_TARGET=public` 编译 `src/app/` 产出 `web-store/out/`；随后 `build-internal.mjs` 在隔离临时构建目录将 `src-internal/app/` 软链/复制为独立 App 根，以 `STORE_BUILD_TARGET=internal` 编译产出 `web-store/out-internal/`，从物理源头确保公开 bundle、5 支柱顶栏、页脚与 `⌘K` 索引对 `store-official` 的字符串命中数恒等于 **`0`**。

---

## 2. 公开 5 大导航支柱路由矩阵与 Stitch 92 屏全量精确映射表

### 2.1 公开路由对称总表（中 / 英双轨共 `26 + 26 = 52` 个静态导出入口 + 1 个物理隔离内部入口）

| 一级导航支柱 | 中文公开路径（`trailingSlash: true`） | 英文对称路径 | 页面/子导航职责 |
| :--- | :--- | :--- | :--- |
| **① 发现目录** | `/store/` | `/store/en/` | 首屏寻源漏斗、六类资产分面检索、组合整包预览、吸底对比坞 |
| *(详情深链)* | `/store/detail/`（支持 `?slug=`）<br>`/store/detail/[slug]/`（预渲染 8 工作流 + 扩展资产） | `/store/en/detail/`<br>`/store/en/detail/[slug]/` | L1-L4 图谱、三层版本号、依赖树、双态+7 维门禁、`DeliverableAnatomy` 三态基准、筹备登记 |
| **② 试用与远程** | `/store/trial/`<br>`/store/remote/`<br>`/store/run/`（`?run=R...`）<br>`/store/confirm/`（`?quote=Q...`） | `/store/en/trial/`<br>`/store/en/remote/`<br>`/store/en/run/`<br>`/store/en/confirm/` | `D-64` 合成样例沙盒；`standalone` 默认态远程执行；内联上传/30m报价/运行/72h验收申诉 6 步抽屉；`D08-08` 停跑释额分核；交付后 `#M-204` 事项引用绑定；MCP 一句话接入提示词 |
| **③ 我的能力**<br>*(共享二级横条)* | `/store/owned/`<br>`/store/access/`<br>`/store/entitlements/`<br>`/store/version/`<br>`/store/exit/` | `/store/en/owned/`<br>`/store/en/access/`<br>`/store/en/entitlements/`<br>`/store/en/version/`<br>`/store/en/exit/` | 横向 5 页签切换：已拥有能力投影、6 维范围与签名 `AccessPlan` 桌面唤起/四态回执、权益配额只读透明卡、`FOLLOW/EXTEND/INDEPENDENT` 扩权拦截、6 步安全退出与共享依赖锁 |
| **④ 缺口反馈** | `/store/gap/` | `/store/en/gap/` | 未供给/未接入/缺输入三路分流、实时脱敏一键替换、24h 幂等与弱网回执核验、三态公开台账 |
| **⑤ 控制台** | `/store/console/`<br>`/store/console/runs/`<br>`/store/console/review/`<br>`/store/console/usage/`<br>`/store/console/keys/`<br>`/store/device/`（`?code=XXXX-9999`） | `/store/en/console/`<br>`/store/en/console/runs/`<br>`/store/en/console/review/`<br>`/store/en/console/usage/`<br>`/store/en/console/keys/`<br>`/store/en/device/` | 运行记录、72h 待验收与申诉、按工作流/Key/来源用量聚合、API Key 20 把生命周期与月预算、RFC 8628 设备码四步授权、企业管理/账单双向跳链 |
| **内部隔离面** | `/internal/store-official/` | —（内部评审台） | 独立 `out-internal/` 构建，受网关 Basic Auth + Django `is_staff` 双锁保护 |

---

### 2.2 Stitch 92 屏全量节点精确映射清单（实时核验自 `projects/15574316014728000822`）

#### A. Sage Store 专属 70 屏（`2.1.1` ～ `2.9.6`）→ `web-store/` 路由与状态精确落点

| Stitch 编号与标题 | Stitch 节点 ID | 视口尺寸 | 映射 Next.js 路由与组件状态 |
| :--- | :--- | :--- | :--- |
| `2.1.1` Store · 市场首页 | `node_3593876552723957516` | `1280x1252` | `/store/`（默认亮/暗自适应） |
| `2.1.2` Store · 工作流详情 (工业级内容审核) | `node_18380317895649150694` | `1280x2837` | `/store/detail/content-review/` & `/store/detail/?slug=content-review` |
| `2.1.3` Store · 市场首页 (EN) | `node_2179069482745603611` | `1280x1314` | `/store/en/` |
| `2.1.4` Store · 市场首页 (移动端 390px) | `node_3720732244042541701` | `390x1397` | `/store/`（`<=760px` 响应式 + 对比坞/吸底栏） |
| `2.1.5` Store · Capability Detail (EN) | `node_7280405964795454071` | `1280x2605` | `/store/en/detail/[slug]/` |
| `2.1.6` Store · Gap Feedback (EN) | `node_3153278114752330239` | `1280x1819` | `/store/en/gap/` |
| `2.1.7` Store · Sample Trial (EN) | `node_9117143193364056157` | `1280x1777` | `/store/en/trial/` |
| `2.1.8` Store · Remote Run (EN) | `node_4914561868396900314` | `1280x1207` | `/store/en/remote/` |
| `2.1.9` Store · My Capabilities (EN) | `node_15203483230213433555` | `1280x1327` | `/store/en/owned/` |
| `2.1.10` Store · Access Plan (EN) | `node_13932751931241422649` | `1280x1024` | `/store/en/access/` |
| `2.1.11` Store · Entitlements & Quota (EN) | `node_12325957275852871923` | `1280x1207` | `/store/en/entitlements/` |
| `2.1.12` Store · Version & Updates (EN) | `node_12823749386657015436` | `1280x1107` | `/store/en/version/` |
| `2.1.13` Store · Exit & Uninstall (EN) | `node_9825165617330759699` | `1280x1024` | `/store/en/exit/` |
| `2.2.1` 运行 ① 上传资料 | `node_5717105393200410382` | `1280x1135` | `/store/remote/` 内联抽屉 `step=upload` 及 `/store/run/?workflow=...` |
| `2.2.2` 运行 ② 确认报价 | `node_625765204588022876` | `1280x1082` | `/store/remote/` 内联抽屉 `step=quote` 及 `/store/confirm/?quote=Q...` |
| `2.2.3` 运行 ③ 审核中 | `node_16226848595786205388` | `1280x1077` | `/store/remote/` 内联抽屉 `step=running` 及 `/store/run/?run=R...` (`queued\|running`) |
| `2.2.4` 交付与验收 (申诉期内) | `node_13311145809298669551` | `1280x1274` | `/store/run/?run=R...` (`state=delivered`, `can_accept=true`) |
| `2.2.5` 申诉弹窗 | `node_15587904443134416631` | `1280x1024` | `AppealModal`（挂载于 `/store/run/?run=R...&appeal=1` 与 `/store/console/review/`） |
| `2.2.6` 申诉中 | `node_10472717348079543413` | `1280x1104` | `/store/run/?run=R...` (`appeal.state='open'`，支持补充材料 ≤10 次) |
| `2.3.1` 开发者接入文档 | `node_1325816266148525497` | `1280x2440` | `/store/remote/#mcp-guide`（一句话 MCP 接入与 11 工具清单面板） |
| `2.3.2` 设备授权 ① 核对设备码 | `node_3214981111848448956` | `1280x1024` | `/store/device/` (`step=verify_code`) |
| `2.3.3` 设备授权 ② 选择计费账户 | `node_5208218493935049614` | `1280x1024` | `/store/device/?code=...` (`step=select_account`) |
| `2.3.4` 设备授权 ② 企业账户 · 非所有者 | `node_16647578318133225949` | `1280x1024` | `/store/device/?code=...` (`error=OWNER_REQUIRED` 受阻态) |
| `2.3.5` 设备授权 ③ 设置 Key | `node_11649462689269453601` | `1280x1515` | `/store/device/?code=...` (`step=configure_key`，范围/月预算/单次上限/替换旧 Key) |
| `2.3.6` 设备授权 ④ 已授权 | `node_14947746545768971685` | `1280x1024` | `/store/device/?code=...` (`step=approved`) |
| `2.3.7` 设备授权 · 码已过期 | `node_4351820339374155050` | `1280x1024` | `/store/device/?code=...` (`error=DEVICE_CODE_EXPIRED` `410`) |
| `2.4.1` 控制台 · 运行记录 | `node_5103800850556373183` | `1280x1149` | `/store/console/` & `/store/console/runs/` |
| `2.4.2` 控制台 · 待验收与申诉 | `node_1425348391531426190` | `1280x1024` | `/store/console/review/` |
| `2.4.3` 控制台 · 用量明细 | `node_13292393175143280685` | `1280x1024` | `/store/console/usage/` |
| `2.4.4` 控制台 · API Key 管理 | `node_12696607915519660855` | `1280x1387` | `/store/console/keys/` |
| `2.4.5` 控制台 · 新建 Key 弹窗 | `node_8476313131193903214` | `1280x1024` | `/store/console/keys/` (`CreateKeyDialog` 单次明文展示) |
| `2.4.6` 控制台 · 企业管理 | `node_7547130953566586063` | `1280x1024` | `/store/console/` 账户信息卡 + 直跳 `/pages/profile.html#organization` |
| `2.5.1` `store-trial` · 样例与试用 | `node_3620204614145150338` | `1280x2006` | `/store/trial/` |
| `2.5.2` `store-access` · 接入计划 | `node_12431960646765899718` | `1280x2434` | `/store/access/` |
| `2.5.3` `store-entitlements` · 权益开通 | `node_13777911459597661612` | `1280x2065` | `/store/entitlements/` |
| `2.5.4` `store-remote` · 远程使用 | `node_16424339082227409211` | `1280x2164` | `/store/remote/` |
| `2.5.5` `store-owned` · 我的能力 | `node_9743036761231973138` | `1280x2424` | `/store/owned/` |
| `2.5.6` `store-version` · 版本与更新 | `node_15728465630112959228` | `1280x2278` | `/store/version/` |
| `2.5.7` `store-exit` · 退出影响 | `node_13505060493365857553` | `1280x2293` | `/store/exit/` |
| `2.5.8` `store-gap` · 缺口反馈 | `node_4023334966908370644` | `1280x2327` | `/store/gap/` |
| `2.5.9` `store-official` · 官方供给 (内部面) | `node_794248752281900137` | `1280x1590` | `/internal/store-official/`（**物理隔离出公开路由树**） |
| `2.6.1` `store-detail` · 能力方案 (移动端) | `node_6994593642988504424` | `390x2840` | `/store/detail/[slug]/` (390px + 44px 拇指吸底操作栏) |
| `2.6.2` `store-trial` · 样例与试用 (移动端) | `node_9960583993159389358` | `390x1848` | `/store/trial/` (390px) |
| `2.6.3` `store-access` · 接入计划 (移动端) | `node_18391698734518007481` | `390x2295` | `/store/access/` (390px + 吸底生成计划栏 + 默认展开离线短码/JSON 面板) |
| `2.6.4` `store-entitlements` · 权益开通 (移动端) | `node_15937505893343949342` | `390x1650` | `/store/entitlements/` (390px) |
| `2.6.5` `store-remote` · 远程使用 (移动端) | `node_4946657659157621646` | `390x2245` | `/store/remote/` (390px) |
| `2.6.6` `store-owned` · 我的能力 (移动端) | `node_8961240567004045183` | `390x1946` | `/store/owned/` (390px 横向滚动二级治理条) |
| `2.6.7` `store-version` · 版本与更新 (移动端) | `node_17577920465713313677` | `390x2090` | `/store/version/` (390px) |
| `2.6.8` `store-exit` · 退出影响 (移动端) | `node_11059506266339108246` | `390x2159` | `/store/exit/` (390px) |
| `2.6.9` `store-gap` · 缺口反馈 (移动端) | `node_4936107916488365458` | `390x2205` | `/store/gap/` (390px) |
| `2.6.10` `store-official` · 官方供给 (移动端) | `node_7101020093327288615` | `390x2253` | `/internal/store-official/` (390px · **物理隔离**) |
| `2.7.1`～`2.7.7` 设备授权与开发文档 7 态 (移动端) | `node_15823371358721737770`, `node_5014538921752653703`, `node_6403454172338562169`, `node_11270207020566623200`, `node_1204042789199161274`, `node_17696404166485825199`, `node_7054845166261778087` | `390x884..1136` | `/store/device/` & `/store/remote/#mcp-guide` (390px 响应式全覆盖) |
| `2.8.1`～`2.8.6` 运行上传/报价/审核/验收/申诉 6 步 (移动端) | `node_5139460122637838734`, `node_6030778350613385281`, `node_12613847476012668859`, `node_2673378495878893062`, `node_7200061578299614498`, `node_6581333705300469814` | `390x884..1469` | `/store/remote/` 底部 Sheet & `/store/run/` (390px + 吸底报价确认栏) |
| `2.9.1`～`2.9.6` 控制台 6 视图 (移动端) | `node_7672467442179093401`, `node_2454797747443113355`, `node_2922990641429454965`, `node_6546317085545334034`, `node_16934396443114854619`, `node_16522815405095528935` | `390x884..1023` | `/store/console/{runs,review,usage,keys}/` (390px 堆叠卡片表格 `role="table"`) |

#### B. 官网共享主站 22 屏（`1.1.1` ～ `1.4.7` · 保持既有 `build.py` 静态壳层原位托管，与 `/store/*` 双向互通）
- **Desktop ZH (10 屏)**: `1.1.1` `node_2818039912460843207` (`/index.html`), `1.1.2` `node_4396619248205814105` (`/pages/team.html`), `1.1.3` `node_4453309046580800326` (`/pages/enterprise.html`), `1.1.4` `node_10293531691745388267` (`/pages/pricing.html`), `1.1.5` `node_5517264966469528010` (`/pages/docs.html`), `1.2.1` `node_5610393009465964101` (`/pages/trial.html`), `1.2.2` `node_4868402874532984520` (`/pages/download.html`), `1.2.3` `node_5816510622496463195` (`/pages/auth.html`), `1.2.4` `node_4108939948850161907` (`/pages/checkout.html`), `1.2.5` `node_969599350351113369` (`/pages/billing.html`)。
- **Desktop EN (5 屏)**: `1.3.1` `node_15098118275337936482` (`/index-en.html`), `1.3.2` `node_15643674613716468630` (`/pages/team-en.html`), `1.3.3` `node_7841376181990895794` (`/pages/enterprise-en.html`), `1.3.4` `node_5844554797216881451` (`/pages/pricing-en.html`), `1.3.5` `node_18355779203433676182` (`/pages/docs-en.html`)。
- **Mobile 390px (7 屏)**: `1.4.1` `node_6090429794434050305`, `1.4.2` `node_2224436144068317887`, `1.4.3` `node_8336890730218610343`, `1.4.4` `node_4144122570536564353`, `1.4.5` `node_9503470530267815887`, `1.4.6` `node_5802999327897996946`, `1.4.7` `node_2007434363224437422`。
- **总计核验**: `70 (Store 2.x) + 22 (Website 1.x) = 92 屏`（100% 闭合，零遗漏）。

---

## 3. Design Tokens 与 Apple HIG 零瑕疵工艺硬契约

### 3.1 `web-store/src/styles/tokens.css` 完整双模 CSS 变量表（提取自 `node_9272404092578935415`）

```css
:root {
  color-scheme: light;
  /* Brand & Interactive */
  --color-primary: #396397;
  --color-primary-hover: #2F5585;
  --color-primary-text: #396397;
  --color-on-primary: #FFFFFF;

  /* Surfaces & Hairlines */
  --color-surface: #FFFFFF;
  --color-surface-soft: #F5F5F7;
  --color-surface-tint: #EDF3F9;
  --color-on-surface: #1D1D1F;
  --color-on-surface-muted: #6E6E73;
  --color-border: #E5E5EA;

  /* Polarity-Locked Dark Hero Band */
  --color-hero-surface: #141820;
  --color-on-hero: #F5F5F7;
  --color-on-hero-muted: #B9BDC6;

  /* Semantic Status */
  --color-success: #15803D;
  --color-success-soft: #DCFCE7;
  --color-warning: #B45309;
  --color-warning-soft: #FEF3C7;
  --color-error: #963D32;
  --color-on-error: #FFFFFF;
  --color-error-soft: #FDF2F1;

  /* Liquid Glass Materials (Pure Translucent Tint, ZERO Gradients) */
  --glass-surface-bg: rgba(255, 255, 255, 0.78);
  --glass-dock-bg: rgba(245, 245, 247, 0.86);
  --glass-backdrop-filter: saturate(180%) blur(20px);

  /* Ambient Apple Elevation */
  --shadow-apple-sm: 0 1px 2px rgba(0, 0, 0, 0.04), 0 1px 3px rgba(0, 0, 0, 0.03);
  --shadow-apple-md: 0 4px 12px rgba(0, 0, 0, 0.06), 0 1px 3px rgba(0, 0, 0, 0.04);
  --shadow-apple-sheet: 0 16px 40px rgba(0, 0, 0, 0.14), 0 2px 8px rgba(0, 0, 0, 0.06);

  /* Concentric Radii & Spacing */
  --radius-sm: 4px;
  --radius-default: 8px;
  --radius-md: 12px;
  --radius-lg: 16px;
  --radius-xl: 20px;
  --radius-full: 9999px;

  --space-xs: 4px;
  --space-sm: 8px;
  --space-md: 12px;
  --space-lg: 16px;
  --space-xl: 24px;
  --space-2xl: 32px;
  --space-3xl: 40px;
  --space-page-x: 56px;

  /* Motion */
  --ease-spring: cubic-bezier(0.22, 1, 0.36, 1);
  --ease-exit: cubic-bezier(0.3, 0, 1, 1);
  --duration-state: 150ms;
  --duration-enter: 240ms;
  --duration-exit: 160ms;

  /* Dynamic Bottom Bar Collision Offset */
  --mobile-action-bar-offset: 0px;
}

html.dark {
  color-scheme: dark;
  --color-primary: #396397;
  --color-primary-hover: #2F5585;
  --color-primary-text: #80A8DA;
  --color-on-primary: #FFFFFF;

  --color-surface: #1C1C1E;
  --color-surface-soft: #2C2C2E;
  --color-surface-tint: #223044;
  --color-on-surface: #F5F5F7;
  --color-on-surface-muted: #A1A1A6;
  --color-border: #38383A;

  --color-success: #30D158;
  --color-success-soft: #143A20;
  --color-warning: #FFB340;
  --color-warning-soft: #422E10;
  --color-error: #FF6961;
  --color-error-soft: #441C1A;

  --glass-surface-bg: rgba(28, 28, 30, 0.78);
  --glass-dock-bg: rgba(44, 44, 46, 0.86);
  --shadow-apple-sm: 0 1px 2px rgba(0, 0, 0, 0.28);
  --shadow-apple-md: 0 6px 16px rgba(0, 0, 0, 0.36);
  --shadow-apple-sheet: 0 20px 48px rgba(0, 0, 0, 0.56);
}
```

### 3.2 四条前端工艺硬门禁（违反即阻断 CI）

1. **硬门禁 ① · 全站零渐变（Zero-Gradient）**：
   - `tailwind.config.ts` 中显式锁定 `theme: { extend: {}, backgroundImage: {} }`；
   - `web-store/` 下所有 `.css`、`.tsx`、`.ts` 与自建内联 `<svg>` **严禁出现 `linear-gradient`、`radial-gradient`、`conic-gradient`、`repeating-linear-gradient`、`bg-gradient-to-*`、`<linearGradient>`、`<radialGradient>`**（官网冻结商标仅通过 `<img src="/assets/brand/sage-logo-product.svg" width="112" height="49" alt="Sage" />` 引用）。
2. **硬门禁 ② · 全量数值 `tabular-nums`**：
   - `tokens.css` 全局声明 `.tabular-nums, [data-numeric="true"], time, code { font-variant-numeric: tabular-nums lining-nums; }`；
   - 所有价格、小写 `credits`（0 时写 `0 credit`，其余写 `N credits`，绝不大写 `Credits`）、预算、配额、版本号（`1.3.0`）、倒计时（`29:58` / `71h 42m`）、统计计数（`共 20 项`）、分页偏移统一使用 `<Numeric>` / `<CreditsAmount>` 原语组件。
3. **硬门禁 ③ · 390px 移动端 Safe-Area 44px 拇指热区吸底毛玻璃操作栏与对比坞自动避让**：
   - 在 390px/移动端视口（`<=760px`）下，三大高频长页——**方案详情页（`/store/detail/*`）**、**接入计划页（`/store/access/`）**、**试用/远程上传与报价确认页（`/store/trial/`、`/store/remote/`、`/store/run/`）**——底部固定挂载 `MobileStickyActionBar`：
     - 样式：`position: fixed; inset-inline: 0; bottom: 0; z-index: 40; background: var(--glass-dock-bg); backdrop-filter: var(--glass-backdrop-filter); border-top: 1px solid var(--color-border); padding: 10px 16px max(10px, env(safe-area-inset-bottom));`；
     - 触控热区：所有主次操作按钮强制 `min-height: 44px; min-width: 44px;`；
     - **与发现目录 `StickyCompareDock` 自动避让机制**：`MobileStickyActionBar` 挂载时通过 `ResizeObserver` 向 `document.documentElement` 写入 `--mobile-action-bar-offset: <barHeight>px`；`StickyCompareDock` 的底部定位统一声明为 `bottom: calc(var(--mobile-action-bar-offset, 0px) + max(12px, env(safe-area-inset-bottom)))`，且当视口同时存在吸底操作栏时，`StickyCompareDock` 自动收缩为单行 `44px` 胶囊浮条，物理杜绝遮挡与点击穿透。
4. **硬门禁 ④ · 全页 `noindex, nofollow` 与法定主体 ICP 页脚**：
   - `src/app/layout.tsx` 导出静态 `metadata: Metadata = { robots: { index: false, follow: false } }`，确保导出的全部 52 张 HTML `<head>` 均包含 `<meta name="robots" content="noindex, nofollow"/>`；
   - `LegalIcpFooter.tsx` 在中英文全部路由底部固定输出与 `build.py:31-36` 完全同构的法定备案行：
     ```tsx
     <p className="sage-legal text-label-sm text-on-surface-muted flex flex-wrap items-center gap-md">
       <a href={locale === 'en' ? '/pages/privacy-en.html' : '/pages/privacy.html'}>
         {locale === 'en' ? 'Privacy Policy' : '隐私政策'}
       </a>
       <a href={locale === 'en' ? '/pages/terms-en.html' : '/pages/terms.html'}>
         {locale === 'en' ? 'Terms of Service' : '服务条款'}
       </a>
       <span lang="zh-CN">© 2026 深圳市众妙之门科技有限公司</span>
       <a href="https://beian.miit.gov.cn/" target="_blank" rel="noopener noreferrer" lang="zh-CN">
         粤ICP备2026173751号
       </a>
     </p>
     ```

---

## 4. 核心交互组件与 Zustand 状态机规格

> [!NOTE]
> **多租户防串户全局准则**：所有 Zustand Store 均订阅 `useSessionAccountStore` 的 `activeAccountId`；一旦 API 客户端收到 `409 ACCOUNT_CHANGED` 或用户退出登录，立即触发 `resetAllAccountScopedStores()` 清空对比坞、接入计划草稿与运行抽屉状态，绝不跨租户残留缓存。

### 4.1 `CmdKPalette`（`⌘K / Ctrl+K / /` 全局快速寻源面板）
- **快捷键守卫**: 监听全局 `keydown`：`Meta+K` / `Ctrl+K` 随时开关；单键 `/` 仅在 `event.target` 非 `INPUT / TEXTAREA / SELECT / [contenteditable="true"]` 时触发打开；`Escape` 关闭并把焦点精准还给触发前元素。
- **索引源安全边界**: 编译期静态注入 5 大公开支柱导航快捷动作 + 运行时合并 `GET /api/store/v1/catalog` 公开条目；**物理不含 `/internal/store-official/`**。
- **零结果兜底**: 当面板内输入关键词无匹配资产时，列表首项直接渲染「未找到“{query}”？带此关键词前往缺口反馈 → `/store/gap/?q={encoded}`」，回车一键直达。

### 4.2 `FirstViewportFunnel`（发现目录首屏寻源漏斗与 `useSourcingFunnelStore`）

```typescript
export type FacetTabKey = 'domain' | 'asset_kind' | 'operating_scope' | 'supply_gate';

export interface SourcingFunnelState {
  matterContextRef: string | null;       // URL ?matter=M-204 传入的最小事项引用号（正则 ^#?M-\d{3,8}$），不拉取私密正文
  contextScopeOverride: Partial<OperatingScopeInput> | null;
  isContextDismissed: boolean;
  query: string;
  activeFacetTab: FacetTabKey | null;    // null 表示四维导购面板折叠，保证首屏直接露出首排资产卡片
  selectedDomains: string[];
  selectedAssetKinds: AssetKind[];
  scopeFilter: { market: string[]; channel: string[] };
  supplyStateFilter: ('runnable' | 'preparing' | 'explicit_gap')[];
  setMatterContext: (rawRef: string | null) => void;
  applyScopeOverride: (patch: Partial<OperatingScopeInput>) => void;
  resetFilters: () => void;
}
```

- **首屏三段式紧凑高度预算（1280×800 桌面首屏必须直接露出至少首排 3 张能力卡上半部）**：
  1. **`SourcingContextBanner`（高 `40px` 单行可折叠条）**：当 URL 携带 `?matter=M-204`（从桌面端或工作台跳入寻源）时，仅展示脱敏引用标签 `正在为事项 #M-204 寻源` + 当前关联的 6 维范围胶囊摘要 + `[手动修正范围]` 弹出抽屉与 `[退出事项上下文]` 按钮；若无 `?matter=` 则隐藏，零占位。
  2. **置顶主搜索框**：内嵌 `/` 快捷键提示徽标与实时结果计数（`<Numeric>`）。
  3. **`TabbedFacetNavigator`（四维折叠导购条）**：提供「按业务域（8 域）」「按资产类型（6 类 + 整包）」「按适用渠道/站点」「按就绪状态（可即跑 / 筹备中 / 显式缺口）」4 个水平胶囊切换器，点击任一展开对应单行/双行筛选芯片面板，再次点击收起。
  4. **搜索 0 结果智能承接卡（`ZeroResultGapCard`）**：当筛选/搜索结果为 `0` 时，不展示空白死胡同，立即呈现：
     - 一键放宽当前筛选条件按钮（显示放宽后可命中的近似项数）；
     - 「向 Sage 提报“{query}”能力缺口」主按钮（自动将当前 `query` 与已选 `scopeFilter` 带入 `/store/gap/` 草稿态）。

### 4.3 `StickyCompareDock` 与 `CON-01` 禁跨层混比守卫（`useCompareDockStore`）

```typescript
export type CompareLayerGroup = 'atomic_asset' | 'solution_bundle' | 'role_template';

export interface CompareCandidate {
  slug: string;
  name: string;
  assetKind: AssetKind | 'bundle' | 'role_template';
  layerGroup: CompareLayerGroup; // 6类基础资产归 'atomic_asset'；3套场景整包归 'solution_bundle'；3+50专家归 'role_template'
}

export interface CompareDockState {
  items: CompareCandidate[];     // 容量 0..4，对比按钮在 items.length >= 2 时激活
  diffOnlyMode: boolean;         // 对比弹窗「仅高亮差异项」开关
  isModalOpen: boolean;
  rejectionNotice: { code: 'CON_01_CROSS_LAYER_FORBIDDEN' | 'MAX_4_REACHED'; message: string } | null;
  toggleItem: (candidate: CompareCandidate) => void;
  setDiffOnlyMode: (enabled: boolean) => void;
  clearAll: () => void;
}
```

- **`CON-01` 禁跨层混比确定性守卫**：
  - 当 `items.length > 0` 且新加入项 `candidate.layerGroup !== items[0].layerGroup`（例如已选 `workflow` 基础资产，又勾选 `bundle-new-product-launch` 场景整包或专家职责模板）时，`toggleItem` **拒绝入列**，写入 `rejectionNotice = { code: 'CON_01_CROSS_LAYER_FORBIDDEN', message: '基础能力资产与场景整包/职责模板层级不同，不支持跨层混比；请先清空当前对比栏后再对比整包。' }` 并以无障碍 `role="alert"` 提示 4 秒。
  - 当 `items.length >= 4` 再尝试新增时，返回 `MAX_4_REACHED`（最多并排对比 4 项）。
- **对比弹窗「仅高亮差异项」计算规则**：
  - 对比矩阵固定比较 8 行结构化属性：资产类型、适用渠道/站点、结果计费单价、不收费豁免条款、`declared_supply_state`、`runtime_gate_state`、必需前置依赖（`dependencies.all`）、当前工作区可复用组件数。
  - 开启 `diffOnlyMode === true` 时，对所选 2～4 项序列化值完全一致的行自动折叠/置灰，对存在差异的单元格附加 `bg-surface-tint border-l-2 border-primary` 高亮标记。

### 4.4 `GapFeedbackGuard`（三路分流、实时脱敏一键替换与弱网 `UNKNOWN` 锁状态机）

```typescript
export type GapTriageRoute = 'unsupplied' | 'unconnected' | 'missing_input';
export type GapSubmitPhase =
  | 'EDITING'
  | 'SUBMITTING'
  | 'UNKNOWN_PENDING_VERIFY'   // 弱网超时/断网：锁死重新生成新 ID，仅允许凭原 clientRequestId 核验回执
  | 'CONFIRMED_SUBMITTED';

export interface SanitizationHit {
  field: 'scenarioTitle' | 'expectedOutcome' | 'expectedDeliverable' | 'productScope';
  rule: 'REAL_AMAZON_ASIN' | 'API_SECRET_OR_TOKEN' | 'EMAIL_ADDRESS' | 'PHONE_NUMBER';
  matchText: string;
  placeholder: '[REDACTED_ASIN]' | '[REDACTED_KEY]' | '[REDACTED_EMAIL]' | '[REDACTED_PHONE]';
}

export interface GapFeedbackState {
  triageRoute: GapTriageRoute;
  clientRequestId: string;     // 进入表单时生成 UUID v4；在 UNKNOWN_PENDING_VERIFY 态严格冻结禁止重置！
  draftPayloadHash: string;
  phase: GapSubmitPhase;
  hits: SanitizationHit[];
  receipt: GapReceiptDTO | null;
  setTriageRoute: (route: GapTriageRoute) => void;
  applyOneClickRedaction: () => void; // 一键将所有命中片段替换为对应 [REDACTED_*] 占位符
  submitFeedback: () => Promise<void>;
  verifyPendingReceipt: () => Promise<void>;
}
```

1. **三路分流动态折叠提交按钮**：
   - 顶部首问采用 `SegmentedControl` 三选一：
     - `unsupplied`（「目录中尚无此能力」）：展开完整结构化缺口表单与底部提交按钮；
     - `unconnected`（「目录已有该能力，但我的桌面端/工作区未接通」）：**物理卸载缺口提交按钮**，平滑切换为「前往生成桌面接入计划 (`/store/access/`)」引导卡；
     - `missing_input`（「目录已有该能力，但我暂时缺少真实报表/图片输入」）：**物理卸载缺口提交按钮**，平滑切换为「使用 `D-64` 标准合成样例零配置试跑 (`/store/trial/`)」引导卡。
2. **前端实时敏感检测与 `[一键替换为脱敏占位符]` 快捷修复**：
   - 用户输入期间以 `150ms` 防抖运行与后端 `SPEC-01` §4.2 完全一致的 4 类正则（`B0[A-Z0-9]{8}`、`sk-` / `Bearer` / `AKIA`、邮箱、手机号）。
   - 一旦 `hits.length > 0`：提交按钮禁用，紧贴输入框上方显示琥珀色 `warning-soft` 提示条列出命中类型与原片段脱敏预览，并呈现高对比度按钮 **`[一键替换为脱敏占位符]`**；点击即调用 `applyOneClickRedaction()` 一次性将全部命中文本替换为 `[REDACTED_ASIN]` / `[REDACTED_EMAIL]` / `[REDACTED_PHONE]` / `[REDACTED_KEY]`，替换后 `hits` 归零，提交按钮立即恢复可用。
3. **弱网超时 `UNKNOWN_PENDING_VERIFY` 防重锁**：
   - 当 `POST /api/store/v1/gaps/feedback` 发生客户端超时（`AbortError` / `10s`）、网络中断（`TypeError: Failed to fetch`）或网关 `502/504` 时，状态机进入 **`UNKNOWN_PENDING_VERIFY`**：
     - **锁死表单编辑与新请求生成**，界面诚实提示：「网络响应超时，服务端可能已收到本次反馈（请求号 `{clientRequestId.slice(0,8)}`），已锁定重复提报以防产生重复工单。」
     - 提供 **`[查询回执状态]`** 主按钮（调用只读 `GET /api/store/v1/gaps/feedback/<clientRequestId>`）：
       - 若返回 `200` → 无缝跃迁至 `CONFIRMED_SUBMITTED` 展示真实 `GAP-...` 单号；
       - 若返回 `404 GAP_RECEIPT_NOT_FOUND`（确认服务端未落库）→ 允许以**同一 `clientRequestId`** 安全幂等重发 `POST`。

### 4.5 `BlueprintInspector`（生产编译期物理移除 vs 内部评审 32px 顶部胶囊条）

1. **公开生产构建（`STORE_BUILD_TARGET=public`）**：
   - `BlueprintInspector.tsx` 物理存放在 `web-store/src-internal/components/BlueprintInspector.tsx`，公开目录 `web-store/src/` 下零导入、零环境变量分支引用；编译产物 `web-store/out/` 中不存在任何 `BlueprintInspector` 组件代码、DOM 节点或 CSS 类名。
2. **内部评审构建（`STORE_BUILD_TARGET=internal`，部署于 `/internal/store-official/`）**：
   - 挂载于内部布局顶层，**默认收起为高 `32px` 的顶部紧凑胶囊状态条**（显示当前评审单绑定的 `capability_standard_version`、`D04-05` 扫描状态与 `D-64` 夹具摘要），不挤压主评审画布；
   - 右侧内置一键切换开关 **`[纯净卖家终态预览]`**：开启后立即隐藏全部内部契约角标与 `trace_meta` 对照列，以 100% 卖家端真实渲染组件预览待发布卡片与详情页。
