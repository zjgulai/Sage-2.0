# TKT-10：前端受控试用、远程运行与 72h 验收申诉流、设备码授权及控制台全量合龙

- **工单编号**: `TKT-10`
- **并行波次 / 泳道**: `Wave 4`（M3 前端合龙波）· `Frontend Sub-Lane A`（可与 `TKT-11` 100% 并行）
- **规模**: `large`

---

## ① 目标与 Spec / ADR 锚点

1. 交付支柱 ②「试用与远程」全套页面（`store-trial`、`store-remote`、网页运行 6 步流 `/store/run/`、超限费用确认页 `/store/confirm/` 及中英/390px 对偶稿）：打通 `D-64` 合成样例沙盒试跑、既有 6 条可执行工作流（上传→30m 锁定报价→预占运行→交付物与 A6 律衡 `StoreDraft` 门禁→72h 验收/申诉/补件）、`standalone` 独立运行默认态、**`D08-08` 停止执行与释放预留分核提示条**、交付后绑定 `#M-204` 事项引用弹窗以及一句话 MCP 接入文档面板。
2. 交付 RFC 8628 设备码授权 7 态流（`/store/device/` & `/store/en/device/`）：强制实施只读范围与 `per_run_cap <= monthly_budget` 预算封顶护栏、非所有者受阻提示与 24h 旧 Key 轮换宽限替换。
3. 交付支柱 ⑤「控制台」全部子页（`/store/console/{runs,review,usage,keys}/`）：对齐企业身份标识（如 `众妙之门 · 企业` / 活跃计费主体徽标）、**试跑预留非人民币实扣边界提示条**、`tabular-nums` 用量与调用日志 CSV 导出，并与 `/pages/profile(-en).html#organization`、`/pages/billing(-en).html` 建立双向无损深链。
- **权威锚点**: [SPEC-02 §2](../specs/SPEC-02-BACKEND-TRIAL-ACCESS-AND-OFFICIAL.md) · [SPEC-03 §2, §3](../specs/SPEC-03-FRONTEND-WEB-STORE.md) · [ADR-001](../adr/ADR-001-nextjs-static-export-same-origin.md) · [ADR-003](../adr/ADR-003-legacy-workflows-and-shell-coexistence.md) · [ADR-004](../adr/ADR-004-stitch-hig-design-system-and-d04-05-isolation.md)

---

## ② 前置依赖（DAG Prerequisites）

```text
PREREQUISITES: TKT-04,TKT-07,TKT-09
```

---

## ③ 独占写入白名单与禁碰红线

### 独占写入文件白名单（Exclusive File Write Scope）
- `web-store/src/app/(zh)/{trial,remote,run,confirm,device}/page.tsx`
- `web-store/src/app/(zh)/console/{page,runs/page,review/page,usage/page,keys/page}.tsx`
- `web-store/src/app/en/{trial,remote,run,confirm,device}/page.tsx`
- `web-store/src/app/en/console/{page,runs/page,review/page,usage/page,keys/page}.tsx`
- `web-store/src/components/execution/{SyntheticSandboxPlayer,RunDrawer6Step,UploadStep,QuoteLockStep,RunningProgressStep,D0808StopReleaseBanner,Acceptance72hPanel,AppealModal,DraftA6ReviewPanel,MatterBindDialog,McpDeveloperPanel,DeviceAuthFlow7State}.tsx`
- `web-store/src/components/console/{ConsoleEntityHeader,NonLiveDeductionBanner,RunsTable,ReviewAppealsTable,UsageBreakdownTabs,ApiKeysManager,CreateKeyModal}.tsx`
- `web-store/src/stores/useExecutionRunStore.ts`
- `web-store/src/locales/execution.messages.ts`
- `web-store/tests/execution-device-console.test.mts`

### 禁碰红线（No-Touch Redlines）
- **严禁**修改 `web-store/package.json`、`web-store/src/app/{(zh),en}/(governance)/**`（由 `TKT-11` 独占）或任何 `backend/**`、`src/pages/**` 文件。
- **严禁**在客户端 `localStorage` / `sessionStorage` 持久化创建 Key 时返回的单次明文 `sk-sage-...`。

---

## ④ 核心实现契约

1. **受控试用与远程运行 6 步闭环（100% 复用存量 + V2 治理接口）**：
   - `store-trial` 默认加载 `GET /api/store/v1/trials/synthetic` 展示 `SYN0000101`～`SYN0000103` 三套合成实例交互推演；当 `GET /api/store/funding?workflow=<slug>` 返回 `runnable === true` 时提供一键转入真实受控试跑（明示首单免费 5 张或内测 0 credit 或预留上限）。
   - `store-remote` / `store-run` 顶栏默认展示 `standalone` 徽标（`独立远程运行 · 不直接回写业务工作台`）；点击停止运行时调用 `POST /api/store/v1/runs/<number>/stop` 并在 `D0808StopReleaseBanner` **左右分栏独立展示**「引擎停止状态」与「预占 credits 释放状态」（`reconciliation_pending` 或 `held` 时严禁显示“额度已退回”）。
   - 交付态（`state === 'delivered'`）完整支持：① 72h 倒计时内确认验收（`/accept`）或提交逐单元申诉（`/appeal`）与补充材料（`/materials`，上限 10 次）；② `StoreDraft` 外发文案仅在 `state === 'reviewed_ready'`（通过 A6 律衡复核）时开放复制与导出；③ 绑定获准事项脱敏引用 `#M-204`（`MatterBindDialog`，明确标注“绑定不重跑、不额外扣费，须由非发起人的独立接收人确认验收”）。
2. **设备码授权 7 态流只读封顶护栏（`/store/device/`）**：
   - 自动归一化 8 位设备码 `XXXX-9999`；选择企业账户时若 `role !== 'owner'` 呈现 `2.3.4 / 2.7.5` 非所有者受阻态；配置 Key 时强校验 `1 <= per_run_cap <= monthly_budget <= 10_000_000`、有效期 `90 | 180 | 365` 天、仅允许勾选已上架/内测工作流（只读建议上限），满 20 把 Key 时强制引导选择替换旧 Key（享 24h 轮换宽限期）。
3. **控制台主体标识与非实扣边界条（`/store/console/*`）**：
   - `ConsoleEntityHeader` 醒目渲染当前计费主体徽标（格式 `${account.name} · 企业` / `个人`，对齐 Stitch `2.4.6` `众妙之门 · 企业` 样式）及角色权限标签；
   - `NonLiveDeductionBanner` 常驻披露：`试跑与任务执行仅对账户现有受控 credits 进行预留与按合格结果核销（不合格/0 有效样本自动解冻）；线上人民币实扣与外部店铺写穿透当前关闭`。

---

## ⑤ Stitch Node ID 索引

- **试用与远程主视图**：`2.5.1` `node_3620204614145150338`, `2.1.7` `node_9117143193364056157`, `2.6.2` `node_9960583993159389358`, `2.5.4` `node_16424339082227409211`, `2.1.8` `node_4914561868396900314`, `2.6.5` `node_4946657659157621646`。
- **运行与 72h 验收申诉 6 步流（1280px & 390px 共 12 屏）**：`2.2.1`～`2.2.6`（`node_5717105393200410382`, `node_625765204588022876`, `node_16226848595786205388`, `node_13311145809298669551`, `node_15587904443134416631`, `node_10472717348079543413`）及 `2.8.1`～`2.8.6`（`node_5139460122637838734`, `node_6030778350613385281`, `node_12613847476012668859`, `node_2673378495878893062`, `node_7200061578299614498`, `node_6581333705300469814`）。
- **开发者文档与设备码 7 态流（1280px & 390px 共 14 屏）**：`2.3.1`～`2.3.7`（`node_1325816266148525497`, `node_3214981111848448956`, `node_5208218493935049614`, `node_16647578318133225949`, `node_11649462689269453601`, `node_14947746545768971685`, `node_4351820339374155050`）及 `2.7.1`～`2.7.7`（`node_15823371358721737770`, `node_5014538921752653703`, `node_6403454172338562169`, `node_11270207020566623200`, `node_1204042789199161274`, `node_17696404166485825199`, `node_7054845166261778087`）。
- **控制台 6 视图（1280px & 390px 共 12 屏）**：`2.4.1`～`2.4.6`（`node_5103800850556373183`, `node_1425348391531426190`, `node_13292393175143280685`, `node_12696607915519660855`, `node_8476313131193903214`, `node_7547130953566586063`）及 `2.9.1`～`2.9.6`（`node_7672467442179093401`, `node_2454797747443113355`, `node_2922990641429454965`, `node_6546317085545334034`, `node_16934396443114854619`, `node_16522815405095528935`）。

---

## ⑥ 自动化测试命令与必测负例断言（DoD）

```bash
# 1. 类型检查、状态机单测与静态导出完整性验证
npm --prefix web-store run typecheck
node --test web-store/tests/execution-device-console.test.mts
npm --prefix web-store run build

# 2. Kander 交付洁净度、同波次零重叠与秘密扫描
kander check delivery --base "$BASE_SHA" --json
kander check overlap --source develop --json
```

### 必测负例断言（全部写入 `web-store/tests/execution-device-console.test.mts`）
- [ ] **`D08-08` 禁止谎报释额负例**：喂入 `{ execution_stop_state: 'stopped', reservation_release_state: 'reconciliation_pending' }`，断言 UI 呈现琥珀色「任务已停止 · 预留额度待账本对账确认」且绝不出现“已退回”绿色文案。
- [ ] **A6 律衡外发草稿门禁负例**：当 `StoreDraft.state` 为 `'drafting'` 或 `'lvh_reviewing'` 时，断言复制与导出按钮处于禁用态且触发函数不执行剪切板写入。
- [ ] **设备码预算倒挂与单次明文 Key 不落存储负例**：当 `per_run_cap > monthly_budget` 时表单拒绝提交；新建 Key 弹窗关闭后断言内存与 `sessionStorage/localStorage` 中完整 `sk-sage-...` 字符串残留为 `0`。

---

## ⑦ 确定性回滚命令（Rollback）

```bash
git revert --no-edit <TKT-10-merge-commit-sha>
```
