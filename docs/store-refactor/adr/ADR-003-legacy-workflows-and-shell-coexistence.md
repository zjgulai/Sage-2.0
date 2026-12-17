# ADR-003: 既有 Django 20 模型、可执行工作流、旧静态壳层平滑共存与双态门禁拆分

- **状态**: 已采纳 (Accepted)
- **灵魂仓追认**：已由 `Sage-Native-soul` D-66 追认清单（Q66-1）追认（2026-12-18）；语义权威在灵魂仓，本 ADR 为实现记录。
- **日期**: 2026-12-17
- **关联总纲**: [00-MASTER-PLAN.md](../00-MASTER-PLAN.md)
- **前置硬约束**: `UD-14/17`（平移保留现有工作流执行/报价/验收/申诉能力，关闭真实资金实扣与高危写穿透）、`UD-29`（确定性状态机验收先行）

---

## 1. 背景与现存架构耦合点

经对 `backend/` 与 `src/pages/` 的逐行盘点，Sage Store 并非从零新建的空白系统，而是已经拥有一套经过隔离 PostgreSQL 与 Playwright 严苛验证的生产级交易与执行底座：
1. **后端 20 个已落库 Store 模型与完整接口链**（迁移至 `0023_store_v13_voc_workflows`）：
   - 涵盖目录与需求登记（`StoreWorkflow`、`StoreDemandSignup`、`StoreLaunchNotice`）、API Key 与设备码（`StoreApiKey`、`StoreAccountBudget`、`StoreDeviceAuth`、`StoreKeyCall`）、内测白名单（`StoreBetaAccess`）、运行闭环（`StoreQuote`、`StoreRun`、`StoreFile`、`StoreRunUnit`、`ExecutionLedger`、`StoreDeliverable`、`StoreDraft`、`StoreTrialUse`、`StoreAppeal`、`StoreAppealMaterial`）。
   - 涵盖 8 条注册工作流，其中 `RUNNABLE` 已接入 6 条执行器（`content-review`、`user-sentiment-analysis` 及 4 条 v1.3 工作流 `voc-opportunity-insight`、`voc-nps-estimation`、`ad-diagnosis`、`data-collect`），2 条（`storyboard`、`viral-remake`）处于纯筹备态。
   - 涵盖外部 AI 工具正在调用的 `/oauth/device`、`/oauth/token`、`/mcp/v1`（11 个 MCP 工具）以及桌面客户端调用的 `/api/desktop/store/*`。
2. **与旧官网静态页壳层的深度交叉引用**：
   - `src/pages/site-shell.js:175-186`：官网所有页面的顶部主导航「产品」切换器硬编码指向 `pages/store(-en).html`。
   - `src/pages/profile.html:12`、`src/pages/profile.js:781`、`src/pages/billing.js:759, 1147`：个人设置与账单中心左栏固定展示 `profile.html#api-keys`、`#runs`、`#review`，账单页申诉判定通知（`store_appeal_decided`）点击直达 `profile(-en).html#review`，用量明细包含「全部明细 / 按工作流 / 按 Key」三个 `.usage-tab`。
   - 服务端生成的外部跳链硬编码了旧静态页路径：
     - `store_keys.py:663`：`verification_uri` → `/pages/store-device.html`
     - `store_runs.py:449`：超单次上限 `confirm_url` → `/pages/store-confirm(-en).html?quote=<code>`
     - `store.py:203` & `store_mcp.py:135, 139`：上架通知与 MCP 返回的 `detail_url` → `/pages/store-<slug>(-en).html`，`keys_url` → `/pages/profile(-en).html#api-keys`
3. **单一 `status` 导致的「假亮绿灯」风险**：
   - 在现有 `backend/store.py:96-100` 中：
     ```python
     status = 'listed' if row.slug in beta else row.status
     runnable = status == 'listed' and row.slug in RUNNABLE
     ```
   - 若某个工作流（例如 `storyboard`）在数据库或内测白名单中被标为 `listed`/`beta`，但 `slug not in RUNNABLE`；或者虽然在 `RUNNABLE` 中（如 `voc-opportunity-insight`、`content-review`），但当前环境的底层执行引擎凭据/语料尚未挂载（`store_v13_executors.configured() == False` 或 `store_review.configured() == False`），若前端仅凭 `status === 'listed'` 渲染绿色「可立即运行」状态灯，用户点击运行后必将在 `advance()` 阶段撞上 `ENGINE_UNAVAILABLE` 失败，违背 `UD-29` 确定性状态机诚实披露原则。

---

## 2. 核心架构裁决

### 2.1 后端 20 模型与既有 API 契约「零破坏平移扩展」原则
1. **既有表与接口 100% 向后兼容保留**：
   - 严禁重命名或删除 `backend/models.py` 中现有的 20 个 Store 模型及任何已有列，严禁破坏 `/api/store/workflows|signups|keys|budget|device|files|quotes|runs|usage|funding|sentiment|drafts`、`/oauth/device|token`、`/mcp/v1` 与 `/api/desktop/store/*` 的现有请求/响应必填字段契约。
   - 现有的 4 条 v1.3 可执行工作流（`voc-opportunity-insight`、`voc-nps-estimation`、`ad-diagnosis`、`data-collect`）连同 `content-review`（含首次 5 张免费试用 `StoreTrialUse`）与 `user-sentiment-analysis` 的报价锁定（30m）、Credits 预占结算（`reserve_credits`）、0 有效样本自动免计费释放、律衡 `StoreDraft` A6 复核门禁、交付后 3 天申诉（`StoreAppeal`）能力，在新前端支柱 2（试用与远程）和支柱 5（控制台）中**原样复用同一套后端状态机**。
2. **增量只读/编排扩展采用独立新端点或兼容附加字段**：
   - 六类资产统一发现与详情投影新增 `GET /api/store/catalog` 与 `GET /api/store/catalog/<slug>`（同时在 `GET /api/store/workflows` 响应项中以向后兼容附加字段返回双态门禁，不破坏旧测试断言）。
   - 结构化缺口反馈新增 `POST /api/store/gaps`（旧筹备期一键「登记需求 + 上架通知」继续调用 `POST /api/store/signups`）。
   - 声明式接入计划与宿主回执新增 `/api/store/access-plans/*` 与 `/api/desktop/store/access-plans/*`（详见 [ADR-006](ADR-006-access-plan-claim-check-and-host-receipt.md)）。

### 2.2 供给声明态与运行时门禁态强制双层拆分（杜绝假亮绿灯）
前后端统一废除单一「上架=绿灯可跑」的隐式假设，在序列化契约与前端 UI 状态组件中强制拆分为两个正交维度：

| 状态字段维度 | 枚举值集合 | 权威数据来源与判定规则 | 前端 HIG 视觉表达（禁止假绿灯） |
| :--- | :--- | :--- | :--- |
| **`declared_supply_state`**<br>*(供给目录声明态)* | • `preparing`（筹备中）<br>• `beta`（受控内测）<br>• `listed`（正式上架）<br>• `deprecated`（停止新接入） | 由 `StoreWorkflow.status` 与当前计费账户 `StoreBetaAccess` 决定（注意：对公开目录区分显式 `beta` 与 `listed`，不再在内部状态层混淆）。 | 目录卡片右上角供给阶段徽标（`筹备中` 中性灰 / `受控内测` 钢蓝 `surface-tint` / `已上架` 标准态）。 |
| **`runtime_gate_state`**<br>*(运行时可执行门禁态)* | • `ready`（引擎与配额就绪）<br>• `degraded_sample_only`（仅离线合成样例可试跑，实时引擎未接通）<br>• `blocked_quota_or_key`（引擎就绪，但当前账户日配额/Key范围/Credits受阻）<br>• `not_executable`（无线上执行器或声明式资产） | 服务端实时交叉核验 4 项事实：<br>① `slug in RUNNABLE`；<br>② 对应引擎 `configured() == True`（如 `store_review.configured()` / `store_sentiment.configured()` / `store_v13_executors.configured(slug)`）；<br>③ 日限额 `_check_daily` 未满；<br>④ 登录态下账户 `funding` / `trial_available` 状态。 | **仅当 `declared_supply_state in ('listed', 'beta')` 且 `runtime_gate_state === 'ready'` 时才亮绿色 `success` 运行就绪灯并开放实时报价按钮**；当 `runnable=false` 或引擎未配置时，强制降级显示琥珀色/中性灰状态灯，主按钮切换为「查看合成样例 (`store-trial`)」或「生成桌面接入计划 (`store-access`)」或「登记需求」。 |

此外，在支柱 3「我的能力 → 接入计划 / 已拥有能力」视图中，针对宿主配对与企业治理条件展开为 **7 维门禁灯（7-Dimension Gate Indicators）**，每一盏灯均绑定后端可核验布尔/三态事实，未知或未探测时显式展示 `unknown`（绝不默认标绿）：
1. `supply_gate`（供给准入态已达 `listed`/`beta`）
2. `entitlement_gate`（当前 `BillingAccount` 席位/Credits 资格有效）
3. `scope_gate`（6 维 `OperatingScope` 校验合法且无越界冲突）
4. `connector_gate`（所需 `ConnectorConnection` 已授权且 `permission_tier` 满足只读/草案上限）
5. `knowledge_gate`（关联 `KnowledgeBase` 范围校验通过）
6. `compliance_gate`（A6 律衡外发复核 / 数据最小化策略就绪）
7. `host_receipt_gate`（`Sanbao` 桌面宿主最近一次 `AccessReceipt` 状态：`succeeded` 绿 / `pending` 蓝 / `failed` 红 / `unknown` 灰）

### 2.3 旧静态页 URL 与跨站壳层平滑桥接映射表
为确保书签、已发出的邮件/短信上架通知、AI 工具终端打印的 `verification_uri` / `confirm_url` / `keys_url` 以及官网账户中心侧边栏零断链，制定以下全量兼容映射契约：

| 既有入口 / 旧 URL | 触发源 | M1～M2 双轨并存期行为 | M3 正式切流期兼容映射目标（保留全部 Query & Hash） |
| :--- | :--- | :--- | :--- |
| `site-shell.js` 顶部「产品 → Sage Store」 | 全站导航下拉组件 | 维持跳 `/pages/store(-en).html` | 更新 `site-shell.js:182` 跳 `/store/`（英文页跳 `/store/en/`）；同时 `web-store` 顶栏内置同款「产品」切换器回跳官网 `/`（Sage App） |
| `/pages/store.html`<br>`/pages/store-en.html` | 旧书签、外部链接 | 旧静态页在线服务 | Nginx `302`（稳定一周后改 `301`）→ `/store/` 与 `/store/en/` |
| `/pages/store-<slug>.html`<br>`/pages/store-<slug>-en.html`<br>*(8 个工作流详情页)* | 上架通知邮件 (`store.py:203`)、MCP `detail_url` (`store_mcp.py:135`) | 旧详情页在线服务 | Nginx 无损映射 → `/store/catalog/<slug>/` 与 `/store/en/catalog/<slug>/`（同时支持 4 个桌面端别名自动归一） |
| `/pages/store-device(-en).html?code=XXXX-9999` | CLI / AI 工具 `/oauth/device` 返回的 `verification_uri_complete` (`store_keys.py:663-666`) | 旧设备授权页在线服务 | Nginx 保留 `$is_args$args` 跳转 → `/store/device/?code=XXXX-9999`（英文 `/store/en/device/?code=...`） |
| `/pages/store-confirm(-en).html?quote=QXXXXX` | MCP 超单次上限返回的 `confirm_url` (`store_runs.py:449`) | 旧费用确认页在线服务 | Nginx 保留 `$is_args$args` 跳转 → `/store/confirm/?quote=QXXXXX` |
| `/pages/store-run(-en).html?run=R...&appeal=1` | `profile.js:78` 运行记录与申诉深链 | 旧网页运行台在线服务 | Nginx 保留 `$is_args$args` 跳转 → `/store/run/?run=R...&appeal=1` |
| `/pages/profile(-en).html#api-keys`<br>`/pages/profile(-en).html#runs`<br>`/pages/profile(-en).html#review`<br>`/pages/profile(-en).html#usage` | `profile.html:12`、`billing.js:759, 1147`、MCP `keys_url` (`store_mcp.py:139`) | **原地完整保留**（确保 `tests/store-keys-ui.cjs`、`account-ui-audit.cjs` 零破坏） | **双端互通保留**：`profile.html` 侧栏原功能继续可用（不强跳破坏既有账户测试门禁），并在面板顶部提供「在 Sage Store 控制台中打开 (`/store/console/keys|runs|review|usage/`)」快捷入口；反之 `/store/console/*` 的「企业管理 / 我的账单 / 通知开关」深链精确回跳 `/pages/profile(-en).html#organization|#notifications` 与 `/pages/billing(-en).html#credits`。 |

---

## 3. 验证与门禁断言

1. **假绿灯阻断单测**：构造 `StoreWorkflow(slug='storyboard', status='listed')`（不在 `RUNNABLE`）以及 `StoreWorkflow(slug='voc-opportunity-insight', status='listed')`（未配置 LLM Key），断言 API 返回 `runtime_gate_state != 'ready'`，且前端渲染树中「立即运行/获取实时报价」按钮处于禁用或降级为「查看合成样例」，无绿色运行就绪徽标。
2. **旧链接参数无损重定向测试**：对 12 个旧 `store*.html`（中英共 24 个路径）发起含 `?code=BCDF-2345`、`?quote=Q23456`、`?run=R234567890&appeal=1` 的请求，断言重定向目标状态码、路径与查询参数 100% 精确保留，且不丢失网关隐私日志过滤保护（查询串不落入 Nginx 访问日志与错误日志）。
3. **既有套件回归**：`backend.store_tests`、`backend.store_key_tests`、`backend.store_run_tests`、`backend.store_sentiment_tests`、`backend.store_v13_executors_tests`、`backend.desktop_store_tests` 全量零修改通过。
