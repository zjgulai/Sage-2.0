# TKT-07：前端发现目录（`store-discover`）与能力详情页（`store-detail`）全视口双语交付

- **工单编号**: `TKT-07`
- **并行波次 / 泳道**: `Wave 3`（M2 并行波）· `Frontend Sub-Lane A`（可与 `TKT-04`、`TKT-08`、`TKT-09` 100% 并行）
- **规模**: `large`

---

## ① 目标与 Spec / ADR 锚点

1. 交付中/英/390px 发现目录页（`/store/` & `/store/en/`）：实现 `#M-204` 寻源上下文最小胶囊条与范围手动修正、置顶主搜索框、四维折叠导购条（`TabbedFacetNavigator`）、组合层预览（`3+50` 专家职责模板 + 3 套场景整包）、0 结果带参智能跳缺口卡、客户端分页，以及 2～4 项吸底毛玻璃对比坞（含 **`CON-01` 禁跨层混比守卫** 与对比弹窗 **「仅高亮差异项」** 开关）。
2. 交付中/英/390px 能力方案详情页（`/store/detail/` `?slug=` & `/store/detail/[slug]/` 及 `/store/en/detail/...`）：支持六类资产规格自适应渲染、显式负向边界（`不做什么` / `不计费条款`）、三层版本号、`all/one/optional` 依赖树与工作区复用标识、三阶零风险采用路径（看合成样例 → 受控试跑 → 生成接入计划）、`DeliverableAnatomy` 三态合成样本解剖、筹备期需求登记（复用 `POST /api/store/signups`）以及 390px Safe-Area 44px 吸底操作栏（与对比坞自动避让）。
- **权威锚点**: [SPEC-03 §2, §3.2, §4.2, §4.3](../specs/SPEC-03-FRONTEND-WEB-STORE.md) · [SPEC-01 §3](../specs/SPEC-01-BACKEND-CATALOG-GAPS-AND-FIXTURES.md) · [ADR-003 §2.2](../adr/ADR-003-legacy-workflows-and-shell-coexistence.md) · [ADR-004](../adr/ADR-004-stitch-hig-design-system-and-d04-05-isolation.md)

---

## ② 前置依赖（DAG Prerequisites）

```text
PREREQUISITES: TKT-03,TKT-05
```

---

## ③ 独占写入白名单与禁碰红线

### 独占写入文件白名单（Exclusive File Write Scope）
- `web-store/src/app/(zh)/page.tsx`、`web-store/src/app/en/page.tsx`
- `web-store/src/app/(zh)/detail/page.tsx`、`web-store/src/app/(zh)/detail/[slug]/page.tsx`
- `web-store/src/app/en/detail/page.tsx`、`web-store/src/app/en/detail/[slug]/page.tsx`
- `web-store/src/components/funnel/{FirstViewportFunnel,SourcingContextBanner,TabbedFacetNavigator,ZeroResultGapCard}.tsx`
- `web-store/src/components/catalog/{CapabilityCard,CompositionPreviewSection,DualGateBadge,SevenDimGateList,DependencyReuseTree,ThreeStageZeroRiskPath,DeliverableAnatomyTabs,DemandSignupBox,StickyCompareDock,CompareDiffModal}.tsx`
- `web-store/src/stores/{useSourcingFunnelStore,useCompareDockStore}.ts`
- `web-store/src/locales/discover.messages.ts`
- `web-store/tests/discover-detail.test.mts`

### 禁碰红线（No-Touch Redlines）
- **严禁**修改 `web-store/package.json`、`web-store/src/app/{(zh),en}/gap/**`（`TKT-08` 独占）、`web-store/src-internal/**`（`TKT-08` 独占）或 `backend/**`。
- **严禁**使用任何 CSS 渐变或遗漏数值 `tabular-nums`；严禁在前端硬编码任何 `D04-05` 内部代号。

---

## ④ 核心实现契约

1. **首屏寻源漏斗（`FirstViewportFunnel`）高度与交互**：
   - `SourcingContextBanner`：仅当 URL 携带合法 `?matter=M-204`（匹配 `^#?M-\d{3,8}$`）时渲染 `40px` 单行胶囊，绝不请求私密事项正文；支持展开抽屉手动覆写 `market / channel` 范围或一键清除上下文。
   - `TabbedFacetNavigator`：默认四维面板收起（保证 1280×800 首屏直接露出首排能力卡片），点击「业务域 / 资产类型 / 适用渠道站点 / 就绪状态」任一标签展开单面板，支持键盘方向键与 `Escape` 收起。
   - `ZeroResultGapCard`：筛选命中 0 条时，提供「一键清除过滤（恢复 N 项）」与「携带关键词 `{q}` 与当前范围前往缺口反馈 → `/store/(en/)gap/?q=...&domain=...&kind=...`」。
2. **双态徽标防假绿灯契约（`DualGateBadge`）**：
   - **唯一绿灯条件**：仅当 `declared_supply_state === 'runnable'` 且 `runtime_gate_state === 'ready'` 时渲染 `bg-success-soft text-success`「可立即运行」徽标并开放实时报价入口；
   - `degraded_sample_only` 强制显示琥珀色「仅合成样例可试跑」，主 CTA 指向 `/store/(en/)trial/?slug=<slug>`；`preparing` 显示中性灰「筹备中」并挂载 `DemandSignupBox`（未登录跳 `/pages/auth(-en).html?return=/store/...`，已登录但 `product_updates=false` 展示直达 `/pages/profile(-en).html#notifications` 提示链，100% 兼容既有 `store-ui.cjs` 交互语义）。
3. **`StickyCompareDock` 与 `CON-01` 禁跨层混比守卫**：
   - 6 类基础资产归 `layerGroup = 'atomic_asset'`，3 套整包归 `'solution_bundle'`，专家职责模板归 `'role_template'`；跨 `layerGroup` 勾选时拒绝加入并以 `role="alert"` 明确提示 `CON-01` 不可跨层混比原因；上限 4 项，满 2 项可打开 `CompareDiffModal`，内置「仅高亮差异项」过滤开关。
4. **`store-detail` 完整决策信息架构与 390px 吸底避让**：
   - 完整呈现 L1～L4 图谱面包屑、三层版本号、`all/one/optional` 依赖与工作区已复用标识、显式负向边界红框（`不做什么` + `不收费豁免条件` + `72h 申诉机制`）、`DeliverableAnatomy` 三态合成基准页签（不符合引条款 / 符合 / 缺输入无法判断未计费）以及三阶零风险路径卡。
   - 390px 下底部挂载 44px `MobileStickyActionBar`；若对比坞同时非空，`StickyCompareDock` 读取 `--mobile-action-bar-offset` 自动上移并收缩为单行胶囊，零重叠遮挡。

---

## ⑤ Stitch Node ID 索引

- `2.1.1` Store · 市场首页（1280px ZH）：`node_3593876552723957516`
- `2.1.2` Store · 工作流详情（1280px ZH）：`node_18380317895649150694`
- `2.1.3` Store · 市场首页（1280px EN）：`node_2179069482745603611`
- `2.1.4` Store · 市场首页（390px Mobile）：`node_3720732244042541701`
- `2.1.5` Store · Capability Detail（1280px EN）：`node_7280405964795454071`
- `2.6.1` `store-detail` · 能力方案（390px Mobile）：`node_6994593642988504424`

---

## ⑥ 自动化测试命令与必测负例断言（DoD）

```bash
# 1. 状态机守卫（CON-01、双态防假绿灯、#M-204 参数消毒）与构建审计
npm --prefix web-store run typecheck
node --test web-store/tests/discover-detail.test.mts
npm --prefix web-store run build:public
node --test web-store/tests/shell-routes-audit.test.mts

# 2. Kander 交付洁净度、同波次零重叠与秘密扫描
kander check delivery --base "$BASE_SHA" --json
kander check overlap --source develop --json
```

### 必测负例断言（全部写入 `web-store/tests/discover-detail.test.mts`）
- [ ] **`CON-01` 跨层混比拦截负例**：已选 `content-review` (`atomic_asset`) 后尝试添加 `bundle-new-product-launch` (`solution_bundle`)，断言 `items.length` 保持 `1` 且 `rejectionNotice.code === 'CON_01_CROSS_LAYER_FORBIDDEN'`；添加第 5 个同层资产时返回 `MAX_4_REACHED`。
- [ ] **假绿灯前端阻断负例**：喂入 `{ declared_supply_state: 'runnable', runtime_gate_state: 'degraded_sample_only' }`，断言 `DualGateBadge` 不渲染 `success` 绿色运行态且实时计费运行按钮不激活。
- [ ] **非法 `?matter=` 注入负例**：URL 传入 `?matter=<script>alert(1)</script>` 或 `?matter=B08N5WRWNW`（不匹配 `^#?M-\d{3,8}$`），断言 `SourcingContextBanner` 直接忽略并隐藏（`matterContextRef === null`）。
- [ ] **别名无损解析断言**：访问 `/store/detail/?slug=industrial-content-audit` 自动归一展示 `content-review` 详情页。

---

## ⑦ 确定性回滚命令（Rollback）

```bash
git revert --no-edit <TKT-07-merge-commit-sha>
```
