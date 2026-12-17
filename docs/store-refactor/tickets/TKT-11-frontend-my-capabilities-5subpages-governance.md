# TKT-11：前端「我的能力」5 子页生命周期治理中心全视口双语交付

- **工单编号**: `TKT-11`
- **并行波次 / 泳道**: `Wave 4`（M3 前端合龙波）· `Frontend Sub-Lane B`（可与 `TKT-10` 100% 并行）
- **规模**: `large`

---

## ① 目标与 Spec / ADR 锚点

1. 交付支柱 ③「我的能力」全部 5 张横向治理子页（`store-owned`、`store-access`、`store-entitlements`、`store-version`、`store-exit` 的中/英/390px 全视口版本）。
2. 完整闭环：7 维门禁灯展开式可执行修复条、计费主体前置核验、`sage://store/access-plan?code=...` 唤起与 `3.5s` 超时平滑降级（离线短码 `AP-...` 复制 / `.sage-plan.json` 下载，**URL 与文件零凭据夹带**）、宿主 `AccessReceipt` 分项四态与 `partial_blocked` 诚实核验展示、4 维版本升级 Diff 扩权自动引导生成升级 `AccessPlan`、以及带 `#WO-108` 跨工单共享依赖锁与**企业接续人必填守卫**的 6 步安全退出矩阵。
- **权威锚点**: [SPEC-02 §3, §4](../specs/SPEC-02-BACKEND-TRIAL-ACCESS-AND-OFFICIAL.md) · [SPEC-03 §2, §3](../specs/SPEC-03-FRONTEND-WEB-STORE.md) · [ADR-005](../adr/ADR-005-clean-room-operating-scope-and-entity-ledger-boundary.md) · [ADR-006](../adr/ADR-006-access-plan-claim-check-and-host-receipt.md)

---

## ② 前置依赖（DAG Prerequisites）

```text
PREREQUISITES: TKT-04,TKT-07,TKT-09
```

---

## ③ 独占写入白名单与禁碰红线

### 独占写入文件白名单（Exclusive File Write Scope）
- `web-store/src/app/(zh)/(governance)/{owned,access,entitlements,version,exit}/page.tsx`
- `web-store/src/app/en/(governance)/{owned,access,entitlements,version,exit}/page.tsx`
- `web-store/src/components/access/{BillingEntityVerifyBar,OperatingScopeForm6D,ReuseDiffPanel,DesktopClaimCheckLauncher,ReceiptFourStateMatrix}.tsx`
- `web-store/src/components/governance/{OwnedCapabilitiesBoard,ExpandableGateRemediationRow,EntitlementsQuotaCards,VersionStrategyFourDimDiff,ExitSixStepMatrix,HandoverMemberRequiredSelect}.tsx`
- `web-store/src/stores/{useAccessPairingStore,useLifecycleGovernanceStore}.ts`
- `web-store/src/locales/governance.messages.ts`
- `web-store/tests/governance-5subpages.test.mts`

### 禁碰红线（No-Touch Redlines）
- **严禁**修改 `web-store/package.json`、`web-store/src/app/{(zh),en}/{trial,remote,run,confirm,device,console}/**`（由 `TKT-10` 独占）或任何 `backend/**` 文件。
- **严禁**在前端点击「唤起桌面端」或「下载 `.sage-plan.json`」时本地乐观篡改 `receipt_overall_state` 为 `'succeeded'`（必须严格以服务端回传的宿主 `AccessReceipt` 为唯一真源）。

---

## ④ 核心实现契约

1. **`store-owned`（已拥有能力）**：
   - 消费 `GET /api/store/v1/governance/owned` 只读聚合投影；每张能力卡底部展示 7 维门禁灯（`mounted..available`），点击任意未过门灯展开 `ExpandableGateRemediationRow`（显示 `blocker_reason`、责任角色徽标 `owner_role` 及一键跳转 `remediation_action.target_route` 修复按钮）。
2. **`store-access`（接入计划与桌面配对）**：
   - 顶部挂载 `BillingEntityVerifyBar`：强制显式核对当前激活的 `BillingAccount` 名称、账户类型（企业/个人）与 `account_id` 尾号，确认无误后方可签发 `POST /api/store/v1/access-plans`。
   - `ReuseDiffPanel` 四栏清晰对比「工作区直接复用组件」「本次新增挂载组件」「新增只读连接器权限要求」「按结果计费单价影响」。
   - `DesktopClaimCheckLauncher`：桌面视口点击「在 Sage 桌面端打开」触发 `sage://store/access-plan?code=...&ticket=...` 并启动 `3500ms` 认领轮询；若 `3.5s` 内未进入 `claimed_pending`（或当前为 390px 移动端视口，移动端默认不自动触发 `sage://`），自动展开受控离线降级面板（一键复制短码 `AP-YYYYMMDD-XXXX`、下载 `{plan_code}.sage-plan.json`、或跳 `/pages/download(-en).html`）。
   - `ReceiptFourStateMatrix`：逐组件展示 `succeeded | failed | pending | unknown` 四态与整单 `partial_blocked` 状态（明确提示“已成功的安全组件已保留，仅需修复受阻项”）。
3. **`store-entitlements`（权益与配额）**：
   - 清晰拆分展示企业共享池 `business_shared` vs 个人席位 `seat` 可用 `credits`、月度总预算、活跃 API Key 配额占用及 `read_only` 权限封顶边界。
4. **`store-version`（版本与更新策略）**：
   - 支持 `FOLLOW / EXTEND / INDEPENDENT` 三档切换，并排展示 **4 维版本 Diff**（① 权限层级差异、② 连接器/知识包新增依赖、③ 6 维 `OperatingScope` 范围变化、④ 引擎接口版本兼容性）；当检测到扩权或服务端返回 `409 REQUIRES_UPGRADE_ACCESS_PLAN` 时，不弹生硬报错，直接展示扩权明细卡并一键带参跳往 `/store/(en/)access/?mode=upgrade&from=<plan_code>&slug=<slug>`。
5. **`store-exit`（退出影响与 6 步安全卸载）**：
   - 渲染 6 步状态矩阵（①撤权即时失效 → ②停在途与触发器 → ③未结义务对账 → ④工作区卸载引用 → ⑤终止许可绑定 → ⑥导出合法历史成果与数据清退申请）。
   - **跨工单共享依赖锁可视化**：对步骤 ④ 中命中 `SHARED_DEPENDENCY_LOCKED`（例如同时被 `#WO-108` 或其他在用工作流引用的连接器/知识库）标注钢蓝保护锁徽标 `共享占用保护中 · 本次退出保留不卸载`。
   - **企业接续人必填守卫（`HandoverMemberRequiredSelect`）**：当账户 `kind === 'business'` 时，表单强制要求从活跃企业成员列表中选定非空接续负责人 `handover_member_id`，未选定前最终「确认执行退出」按钮物理禁用。

---

## ⑤ Stitch Node ID 索引

- **`store-owned`**：`2.5.5` `node_9743036761231973138` (1280px ZH), `2.1.9` `node_15203483230213433555` (1280px EN), `2.6.6` `node_8961240567004045183` (390px Mobile)
- **`store-access`**：`2.5.2` `node_12431960646765899718` (1280px ZH), `2.1.10` `node_13932751931241422649` (1280px EN), `2.6.3` `node_18391698734518007481` (390px Mobile)
- **`store-entitlements`**：`2.5.3` `node_13777911459597661612` (1280px ZH), `2.1.11` `node_12325957275852871923` (1280px EN), `2.6.4` `node_15937505893343949342` (390px Mobile)
- **`store-version`**：`2.5.6` `node_15728465630112959228` (1280px ZH), `2.1.12` `node_12823749386657015436` (1280px EN), `2.6.7` `node_17577920465713313677` (390px Mobile)
- **`store-exit`**：`2.5.7` `node_13505060493365857553` (1280px ZH), `2.1.13` `node_9825165617330759699` (1280px EN), `2.6.8` `node_11059506266339108246` (390px Mobile)

---

## ⑥ 自动化测试命令与必测负例断言（DoD）

```bash
# 1. 类型检查、治理中心状态机单测与双目标静态导出验证
npm --prefix web-store run typecheck
node --test web-store/tests/governance-5subpages.test.mts
npm --prefix web-store run build

# 2. Kander 交付洁净度、同波次零重叠与秘密扫描
kander check delivery --base "$BASE_SHA" --json
kander check overlap --source develop --json
```

### 必测负例断言（全部写入 `web-store/tests/governance-5subpages.test.mts`）
- [ ] **前端绝不自签成功回执负例**：模拟点击「在桌面端打开」与「下载 `.sage-plan.json`」且服务端仍返回 `receipt_overall_state: 'unknown'`，断言 `useAccessPairingStore` 中 `receiptState` 始终保持 `'unknown'`（绝不乐观变成 `'succeeded'`），且 `3500ms` 后自动展开离线短码降级面板。
- [ ] **URL 与离线文件零凭据负例**：断言生成的 `sage://` URI 与导出的 `.sage-plan.json` 序列化文本不含 `csrf`、`sessionid`、`sk-sage-`、`Bearer`。
- [ ] **版本扩权阻断静默切换负例**：模拟后端返回 `409 REQUIRES_UPGRADE_ACCESS_PLAN`，断言状态机自动提取 `upgrade_plan_prefill` 并生成指向 `/store/access/?mode=upgrade&...` 的引导态。
- [ ] **企业退出缺接续人阻断与 `#WO-108` 共享锁断言**：在 `account.kind === 'business'` 且 `handoverMemberId === null` 时，断言 `executeExit()` 被前端守卫直接拒绝；当 `shared_dependency_locks` 含 `#WO-108` 时，断言步骤 ④ 渲染 `SHARED_DEPENDENCY_LOCKED` 保留标记。

---

## ⑦ 确定性回滚命令（Rollback）

```bash
git revert --no-edit <TKT-11-merge-commit-sha>
```
