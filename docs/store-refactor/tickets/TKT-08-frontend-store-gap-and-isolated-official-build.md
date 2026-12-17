# TKT-08：前端缺口反馈页（`store-gap`）与物理隔离内部评审台（`store-official`）独立构建

- **工单编号**: `TKT-08`
- **并行波次 / 泳道**: `Wave 3`（M2 并行波）· `Frontend Sub-Lane B`（可与 `TKT-04`、`TKT-07`、`TKT-09` 100% 并行）
- **规模**: `large`

---

## ① 目标与 Spec / ADR 锚点

1. 交付中/英/390px 缺口反馈页（`/store/gap/` & `/store/en/gap/`）：实现 URL 参数 `parseInt` 严格 `1..10` 边界回填、未供给/未接入/缺输入三路分流动态折叠提交按钮、前端实时 ASIN/密钥/PII 琥珀色预警与 **`[一键替换为脱敏占位符]`** 快捷修复、弱网超时 `UNKNOWN_PENDING_VERIFY` 冻结重交并查询回执，以及三态公开缺口台账（`accepted | evaluating | not_undertaken` 含拒因披露）。
2. 在 `web-store/src-internal/` 独立源码根交付官方供给内部评审台 `store-official`（三权分离工位、五道准入硬门核验单、三向终裁、默认收起为 `32px` 顶部胶囊条且支持一键「纯净卖家终态预览」的 `BlueprintInspector`），通过 `scripts/build-internal.mjs` 以独立 `basePath: '/internal/store-official'` 编译至 `web-store/out-internal/`，并强制断言公开产物 `web-store/out/` 中 **`store-official` 命中数恒为 `0`**。
- **权威锚点**: [SPEC-03 §1.1, §1.3, §4.4, §4.5](../specs/SPEC-03-FRONTEND-WEB-STORE.md) · [SPEC-01 §4](../specs/SPEC-01-BACKEND-CATALOG-GAPS-AND-FIXTURES.md) · [SPEC-02 §5](../specs/SPEC-02-BACKEND-TRIAL-ACCESS-AND-OFFICIAL.md) · [ADR-002](../adr/ADR-002-public-vs-internal-route-isolation.md) · [ADR-004 §2.4](../adr/ADR-004-stitch-hig-design-system-and-d04-05-isolation.md)

---

## ② 前置依赖（DAG Prerequisites）

```text
PREREQUISITES: TKT-03,TKT-05,TKT-06
```

---

## ③ 独占写入白名单与禁碰红线

### 独占写入文件白名单（Exclusive File Write Scope）
- `web-store/src/app/(zh)/gap/page.tsx`、`web-store/src/app/en/gap/page.tsx`
- `web-store/src/components/gap/{GapFeedbackGuard,TriageRouteSelector,SanitizationBanner,UnknownReceiptVerifier,PublicGapRegistryTable}.tsx`
- `web-store/src/stores/useGapFeedbackStore.ts`
- `web-store/src/locales/gap.messages.ts`
- `web-store/src-internal/tsconfig.internal.json`
- `web-store/src-internal/app/{layout,page}.tsx`
- `web-store/src-internal/components/{BlueprintInspector,OfficialReviewDesk,SeparationOfDutiesBar,FiveGatesChecklist}.tsx`
- `web-store/scripts/build-internal.mjs`
- `web-store/tests/gap-and-official-isolation.test.mts`

### 禁碰红线（No-Touch Redlines）
- **严禁**修改 `web-store/package.json`、`web-store/src/components/shell/**`、`web-store/src/components/cmdk/**` 或 `TKT-07` 的发现/详情目录。
- **严禁**在公开源码树 `web-store/src/**` 中 import 任何 `src-internal/**` 文件。

---

## ④ 核心实现契约

1. **`store-gap` 参数回填、三路分流、实时脱敏与弱网回执核验**：
   - **精确整数回填防 `NaN` 守卫**：当从搜索 0 结果或外部链接带入 `?q=...&impact=7`（期望影响度/紧迫度 `1..10`）时，必须通过严格十进制校验：
     `const parsed = /^[0-9]{1,2}$/.test(raw) ? Number.parseInt(raw, 10) : NaN; const score = parsed >= 1 && parsed <= 10 ? parsed : 5;`（彻底杜绝 `parseInt('8px')`、`0`、`99`、负数或 `NaN` 污染受控表单状态）。
   - **三路分流动态卸载提交按钮**：切换至 `unconnected`（未接入）或 `missing_input`（缺输入）时，从 DOM 中卸载缺口提交按钮（而非仅视觉置灰），原位切换为跳转 `/store/(en/)access/` 或 `/store/(en/)trial/` 的操作卡。
   - **实时脱敏与一键替换**：输入防抖扫描 `B0[A-Z0-9]{8}`、`sk-` / `Bearer` / `AKIA`、邮箱、手机号；命中时渲染琥珀色提示条与 **`[一键替换为脱敏占位符]`** 按钮，点击后一次性替换为 `[REDACTED_ASIN]` / `[REDACTED_KEY]` / `[REDACTED_EMAIL]` / `[REDACTED_PHONE]` 并即时解除提交禁用。
   - **`UNKNOWN_PENDING_VERIFY` 防重锁**：提交请求超时或 `502/504` 时冻结 `clientRequestId` 与表单输入，仅展示 **`[查询回执状态]`** 按钮调用 `GET /api/store/v1/gaps/feedback/<clientRequestId>`（`200` 展示真实 `GAP-...` 单号，`404` 方允许复用原 `clientRequestId` 幂等重发）。
2. **`store-official` 独立 `basePath` 物理隔离构建（`scripts/build-internal.mjs`）**：
   - 在隔离临时工作目录中组装 `src-internal/app/` + 共享只读 UI 原语 `src/components/ui/` 与 `src/styles/tokens.css`，以环境变量 `STORE_BUILD_TARGET=internal` 调用 Next.js 构建，输出静态产物至 `web-store/out-internal/`（所有静态 chunk 路径前缀为 `/internal/store-official/_next/static/...`）。
   - `BlueprintInspector.tsx` 默认折叠为顶部 `32px` 胶囊状态条，点击 **`[纯净卖家终态预览]`** 立即隐藏全部内部契约角标与 `trace_meta` 对照列。
   - 构建结束前脚本强制递归扫描公开目录 `web-store/out/`，一旦发现 `store-official`、`/internal/store-official`、`/api/store/internal/official` 或 `BlueprintInspector` 字样，立即删除产物并以 `Exit 1` 失败退出。

---

## ⑤ Stitch Node ID 索引

- `2.5.8` `store-gap` · 缺口反馈（1280px ZH）：`node_4023334966908370644`
- `2.1.6` Store · Gap Feedback（1280px EN）：`node_3153278114752330239`
- `2.6.9` `store-gap` · 缺口反馈（390px Mobile）：`node_4936107916488365458`
- `2.5.9` `store-official` · 官方供给 内部面（1280px）：`node_794248752281900137`
- `2.6.10` `store-official` · 官方供给 内部面（390px Mobile）：`node_7101020093327288615`

---

## ⑥ 自动化测试命令与必测负例断言（DoD）

```bash
# 1. 公开与内部双目标完整隔离编译
npm --prefix web-store run build

# 2. store-gap 状态机、parseInt 1..10 边界、一键脱敏与公私产物零泄漏单测
node --test web-store/tests/gap-and-official-isolation.test.mts

# 3. Kander 交付洁净度、同波次零重叠与秘密扫描
kander check delivery --base "$BASE_SHA" --json
kander check overlap --source develop --json
```

### 必测负例断言（全部写入 `web-store/tests/gap-and-official-isolation.test.mts`）
- [ ] **`parseInt` `1..10` 畸形参数负例**：分别喂入 `""`, `"0"`, `"11"`, `"-3"`, `"5.5"`, `"7abc"`, `"NaN"`, `"Infinity"`，断言全部回落安全默认值 `5`；仅 `"1"`～`"10"` 精确回填 `1..10` 整数。
- [ ] **一键脱敏复合替换断言**：在同一段文本中混入真实格式测试串（拼接构造避免源码含真实 ASIN）、`sk-abc123456789`、`ops@vendor.com`、`13812345678`，调用 `applyOneClickRedaction()` 后断言 4 处全部被精确替换为对应 `[REDACTED_*]` 且 `hits.length === 0`。
- [ ] **三路分流提交阻断负例**：当 `triageRoute` 为 `'unconnected'` 或 `'missing_input'` 时，断言 `submitFeedback()` 调用被状态机直接拦截（0 次网络请求）。
- [ ] **公私构建物理隔离断路断言**：断言 `web-store/out-internal/index.html` 存在且资源前缀为 `/internal/store-official/_next/`，同时 `web-store/out/` 下全量文件对 `store-official` 与 `BlueprintInspector` 命中数为 `0`。

---

## ⑦ 确定性回滚命令（Rollback）

```bash
git revert --no-edit <TKT-08-merge-commit-sha>
```
