# Sage Store 前后端现代化重构总体工程方案（Stage 1 定稿）

- **文档编号**: `STORE-REFACTOR-00-MASTER-PLAN`
- **状态**: 已冻结基线 · 架构定稿（Stage 1 Architecture Frozen）
- **灵魂仓追认**：ADR-001～006（逐条标注）、SPEC-01～04 与本目录 12 张 TKT 均为实现记录，已由 `Sage-Native-soul` D-66 追认清单（Q66-1）追认（2026-12-18）；条件见灵魂仓 D-66。
- **日期**: 2026-12-17
- **基线仓库**: `Sage-2.0`（分支 `main`，HEAD `6892bd2`）
- **设计真源**: Google Stitch 项目 `projects/15574316014728000822`（`SageWeb_Store`，92 张屏幕 + 1 个 Design System 画布节点 `node_9272404092578935415`）
- **配套架构决策集（ADR）**:
  - [ADR-001: Next.js 15 静态导出与同源挂载架构](adr/ADR-001-nextjs-static-export-same-origin.md)
  - [ADR-002: 公开供给面与内部官方评审台物理路由隔离](adr/ADR-002-public-vs-internal-route-isolation.md)
  - [ADR-003: 既有 Django 工作流、静态壳层与双态门禁平滑共存](adr/ADR-003-legacy-workflows-and-shell-coexistence.md)
  - [ADR-004: Stitch Apple HIG 设计系统、零渐变契约与 D04-05 命名隔离](adr/ADR-004-stitch-hig-design-system-and-d04-05-isolation.md)
  - [ADR-005: Clean-Room 六维 OperatingScope 与控制面事件账本分域边界](adr/ADR-005-clean-room-operating-scope-and-entity-ledger-boundary.md)
  - [ADR-006: AccessPlan 最小引用传递（Claim-Check）与宿主回执四态契约](adr/ADR-006-access-plan-claim-check-and-host-receipt.md)

---

## 1. 强制前置约束：5 项已冻结业务与工程铁律（不可推翻）

本工程所有前后端模块、数据库迁移、API 序列化、网关规则与自动化门禁，均以以下 5 项已确认决策作为最高优先级硬约束：

| 编号 | 决策标识 | 硬约束内容 | 架构落点与守卫机制 |
| :--- | :--- | :--- | :--- |
| **F-01** | **P0 · WP-D01-06 Clean-Room 铁律** | 多维经营范围模型（`OperatingScope`）必须严格依据 PRD 总纲 **6 维元组**（`brand × market × channel × product × period × campaign`）原生新建数据结构与校验器；**严禁查看、引用或复制任何 `BOS` / `SRC-015` 代码、表结构或常量**。 | 新建 `backend/store_operating_scope.py` 与前端 `web-store/src/lib/scope-validator.ts`；CI 增加静态标识符禁词扫描守卫（详见 [ADR-005](adr/ADR-005-clean-room-operating-scope-and-entity-ledger-boundary.md)）。 |
| **F-02** | **P0 · UD-29 技术与状态机验收先行** | 首批交付**仅验收技术功能与确定性状态机流转**（供给态/运行门禁双层拆分、三态/四态流转、7 维门禁灯、幂等重放、D04-05 脱敏阻断、公私路由物理隔离），**不将未冻结的商业经营收益数值（VAL-01～04）作为上线门禁**。 | 后端单测与 Playwright E2E 仅断言状态机确定性跃迁与 HTTP 契约，剥离任何 GMV/ROAS 收益承诺断言。 |
| **F-03** | **P0 · D-64 合成 JSON Fixture 先行** | 本地构建与测试统一采用标准合成测试夹具（**2 个合成租户、3 个测试实例，显式携带 `"synthetic": true`**），严禁使用任何真实客户数据或真实 Amazon 商品 ASIN（如 `B0...` 格式真实编码）跑单测。 | 统一收敛至 `tests/fixtures/store-synthetic/`，测试加载器强制校验 `synthetic === true` 且正则拦截 `^B0[A-Z0-9]{8}$`（详见 [ADR-005](adr/ADR-005-clean-room-operating-scope-and-entity-ledger-boundary.md)）。 |
| **F-04** | **P1 · UD-04 新增 3 核心实体分域边界** | `DutySlot`、`CapabilityCandidate`、`CompetencyEvidence`（22→25 实体）的权威 append-only 事件溯源账本随 `WP-D03-01` 在控制面统一建模；必须划清**「控制面权威事件账本」**与**「Store 只读供给投影」**边界，**严守「Store 不建第二企业经营状态账本」**。 | 3 实体事件账本归属控制面治理域（`backend/desktop_governance/` 或 `backend/control_ledger/`），Store 仅消费脱敏只读供给目录投影，禁止直接 UPDATE 企业经营态（详见 [ADR-005](adr/ADR-005-clean-room-operating-scope-and-entity-ledger-boundary.md)）。 |
| **F-05** | **P1 · UD-14/17 Store 首批重构业务边界** | 锁定**「只读发现 + 方案对比 + 缺口反馈 + 受控试用 + 声明式接入计划导出」**五大闭环；完整平移保留现有 Django 已实现的线上可执行工作流、报价、验收与申诉能力；**严格关闭线上真实人民币资金实扣与外部电商店铺高危写穿透**。 | 保持 `backend/settings.py` 中 `BILLING_SALES_ENABLED=False`、`BILLING_CREDITS_PURCHASE_ENABLED=False`、`BILLING_ALIPAY_LIVE_ENABLED=False`、`BILLING_WECHAT_LIVE_ENABLED=False` 默认关闭；所有连接器权限层在 Store 侧上限锁定 `read_only` / 声明式草案。 |

---

## 2. 第一步实态深度盘点基线快照（Read-Only Reconnaissance Snapshot）

### 2.1 仓库 Git 与构建容器基线
- **当前分支与 HEAD**: `main` @ `6892bd2`（`Merge pull request #4 from zjgulai/feat/wave4-store-and-mcp`）。近期提交已完成 v1.3 8 条工作流与别名对齐（`d61ade0`、`4f9d660`）、新工作流任务态持久化与配额/取消修复（`f0d2be7`）、桌面治理角色与范围鉴权收紧（`6350761`）及 `/releases` 隐藏文件规则收紧（`55031df`）。
- **静态构建器 `build.py`（240 行）**:
  - 纯 Python 3 标准库构建，将 `src/index.template.html` 与 `src/pages/*` 编译输出至根目录 `index(-en).html`、`pages/*`，并在 `--release` 模式下打包至 `dist/`（`build.py:219-236`）。
  - **SEO 与索引门禁**（`build.py:27, 77-85, 141-147`）：仅 `INDEXED_PAGES = ('index', 'team', 'enterprise', 'docs', 'privacy', 'terms')` 输出 `index,follow` 并写入 `sitemap.xml`；**全部 `store*` 页面均输出 `<meta name="robots" content="noindex,nofollow">`**，不生成 OpenGraph/Twitter 分享卡片，不进入 `sitemap.xml`。
  - **法定主体与 ICP 页脚注入**（`build.py:28-36, 102-106`）：`add_legal_line()` 向所有包含 `</footer>` 的静态页自动注入 `<p class="sage-legal">...<span>© 2026 深圳市众妙之门科技有限公司</span><a href="https://beian.miit.gov.cn/" ...>粤ICP备2026173751号</a></p>`（中英双语页均保留中文法定主体名称与备案号）。
  - **资产内容哈希版本化**（`build.py:175-181`）：自动为二级页引用的本地 `.css`、`.js` 及 `icons/`、`assets/` 媒体追加 `?v=<sha256前12位>`，配合容器 Nginx 实现一年 `immutable` 长缓存。
- **三阶段容器构建 `Dockerfile`（33 行）**:
  - Stage 1 `build`（`python:3.12-slim-bookworm`）：安装 `backend/requirements.txt`，执行 `python build.py --release` 与 `manage.py collectstatic --noinput`。
  - Stage 2 `app`（UID `10001:10001`，只读根文件系统）：创建 `/app/media` 与 `/app/store-files`（`0700`），通过 `/app/deploy/docker-entrypoint.py` 启动 `gunicorn backend.wsgi:application`。
  - Stage 3 `web`（`nginx:1.28-alpine`，UID `101:101`，只读根文件系统）：挂载 `/srv/sage/dist` 与 `/srv/sage/static`，使用 `drafts/restricted-deploy/docker-nginx.conf` 及隐私日志过滤入口 `/usr/local/bin/sage-nginx-entrypoint`。

### 2.2 Django 后端 Store 与桌面治理模型基线
- **迁移基线**:
  - `backend` 主应用最新迁移为 **`0023_store_v13_voc_workflows.py`**（Store 专项迁移序列：`0017_store_workflows` → `0018_store_keys` → `0019_store_runs` → `0020_store_app_source` → `0021_store_sentiment_analysis` → `0022_store_drafts` → `0023_store_v13_voc_workflows`）。
  - `backend.commerce` 最新迁移为 `0035_protect_enterprise_change_history.py`。
  - `backend.desktop_governance` 最新迁移为 `0001_initial.py`（已包含 `ConnectorConnection`、`KnowledgeBase`、`KnowledgeResource`、`GovernanceDepartment`、`DepartmentMember`、`DepartmentDomainMember`、`BusinessScenarioMember`、`WorkflowRef`、`OperationRecord`、`OperationStep` 共 10 个桌面治理模型，`backend/desktop_governance/models.py:59-256`）。
- **已落库的 20 个 Store 域模型清单（`backend/models.py:561-921`）**:

| 序号 | 模型类名 | 代码行号 | 核心职责与关键约束 |
| :--- | :--- | :--- | :--- |
| 1 | `StoreWorkflow` | `models.py:561` | 工作流主表：`slug`（PK）、`status`（`preparing` \| `listed` CheckConstraint）、`name_zh`、`name_en`。 |
| 2 | `StoreDemandSignup` | `models.py:575` | 筹备期需求登记：`(workflow, user)` 唯一约束，`notify` 布尔开关。 |
| 3 | `StoreWorkflowAudit` | `models.py:587` | 上下架状态变更审计（仅由 `manage.py store_workflow_status` 写入）。 |
| 4 | `StoreLaunchNotice` | `models.py:596` | 上架通知发送台账（`email` \| `sms`，状态 `sending` \| `sent` \| `failed`，不存明文手机/邮箱）。 |
| 5 | `StoreApiKey` | `models.py:614` | 外部 AI 工具 Key：仅存 `key_hash`（SHA-256），格式 `sk-sage-<acct4>-<32b32>`，每账户上限 20 把，支持 24h 轮换宽限期 `rotation_ends_at`、月预算 `monthly_budget` 与单次上限 `per_run_cap`。 |
| 6 | `StoreAccountBudget` | `models.py:640` | 账户级 Store 月度总预算上限（OneToOne `BillingAccount`）。 |
| 7 | `StoreDeviceAuth` | `models.py:648` | RFC 8628 OAuth 设备码授权记录：8 位 `user_code`（`XXXX-9999`），状态 `pending` \| `approved` \| `denied` \| `consumed` \| `unclaimed`，15 分钟有效 + 10 分钟取码窗口，完整 Key 仅在 `/oauth/token` 消费瞬间拼装一次。 |
| 8 | `StoreKeyCall` | `models.py:668` | MCP 工具调用流水（`tool`、`run_id`、`ip`、`outcome`、`credits`），支持 CSV 导出。 |
| 9 | `StoreBetaAccess` | `models.py:680` | 内测白名单账户：`(workflow, account)` 唯一，白名单账户在 `preparing` 期即可按 `listed` 视图免费（0 credit）报价与运行。 |
| 10 | `StoreBetaAudit` | `models.py:690` | 内测白名单增删审计（由 `manage.py store_beta` 维护）。 |
| 11 | `StoreQuote` | `models.py:699` | 运行前固定报价单：`code`（`Q`+5位）、`source`（`web` \| `app` \| `agent`）、`input_json`、`trial_units`、`max_credits`、`needs_confirm`、`decision`（超单次上限需网页确认），30 分钟过期。 |
| 12 | `StoreRun` | `models.py:727` | 工作流运行主表：`number`（`R`+9位）、`state`（`queued` \| `running` \| `delivered` \| `failed` \| `cancelled`）、`reservation_id`（对接 `commerce.billing.reserve_credits`）、`(key, idempotency_key)` 幂等唯一约束、30 天留存期 `retain_until`、3 天申诉窗口 `appeal_deadline`。 |
| 13 | `StoreFile` | `models.py:780` | 输入图（≤20MB）与申诉附图（≤5MB）元数据，魔数校验 `png/jpeg/webp`，存储于 `STORE_FILE_ROOT`。 |
| 14 | `StoreRunUnit` | `models.py:801` | 按结果计费单元明细（如逐张图片审核状态、规则覆盖率、标注图文件）。 |
| 15 | `ExecutionLedger` | `models.py:824` | 内部供应商/执行引擎调用成本与耗时台账（`cost_micros`），**严禁序列化至卖家响应**。 |
| 16 | `StoreDeliverable` | `models.py:842` | 卖家交付文件（`report` Markdown / `reviews` CSV / `topics` CSV），防 CSV 公式注入。 |
| 17 | `StoreDraft` | `models.py:859` | 五类洞察外发文案草稿（`assortment` / `narrative` / `competitor` / `echo` / `market`），受 A6 律衡（`AGT-043`）复核门禁保护，仅 `reviewed_ready` 允许 `copy`/`export`（`store_drafts.py:74-84`）。 |
| 18 | `StoreTrialUse` | `models.py:877` | 账户×工作流首次免费试用核销记录（`content-review` 首次免费 5 张图）。 |
| 19 | `StoreAppeal` | `models.py:888` | 交付后 3 天内申诉单：`number`、状态 `open` \| `decided`、判定退回 `refund_credits`（12 个月有效期）。 |
| 20 | `StoreAppealMaterial` | `models.py:915` | 申诉开启期间的补充说明与附图记录（最多 10 次）。 |

- **8 条 `StoreWorkflow` 实态矩阵（`backend/store.py:16-31`、`store_catalog.py:160-165`、`store_runs.py:26-31`）**:

| 序号 | 标准 `slug` | 桌面端兼容别名 (`WORKFLOW_SLUG_ALIASES`) | 中文名称 | 占位单价 (`PRICES`) | DB 默认 `status` | 代码执行器接入态 (`RUNNABLE`) | 执行引擎模块与门禁实态 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `content-review` | `industrial-content-audit` | 工业级内容审核 | `10 credits / 图` (`placeholder=True`) | `preparing` | **已接入 (`RUNNABLE`)** | `store_review.py`（远程审核台 MCP，支持首单 5 张免费试用 `TRIAL_UNITS=5`） |
| 2 | `storyboard` | `product-storyboard` | 商品分镜 | `300 credits / 套` (`placeholder=True`) | `preparing` | **未接入**（仅需求登记） | 无执行器，`QUOTABLE` 拒绝报价 |
| 3 | `data-collect` | `external-data-collection` | 外部数据采集 | `1 credit / 条` (`placeholder=True`) | `preparing` | **已接入 (`V13_SLUGS`)** | `store_v13_executors.py`（依赖 `STORE_V13_DATA_COLLECT_CORPUS/JSONL`，0 有效记录不计费） |
| 4 | `ad-diagnosis` | — | 广告诊断 | `200 credits / 份` (`placeholder=True`) | `preparing` | **已接入 (`V13_SLUGS`)** | `store_v13_executors.py` + MCP `sage_ad_diagnosis`（只读建议，绝不改出价/预算） |
| 5 | `viral-remake` | `viral-video-replication` | 爆款复刻 | `300 credits / 条视频` (`placeholder=True`) | `preparing` | **未接入**（仅需求登记） | 无执行器，`QUOTABLE` 拒绝报价 |
| 6 | `user-sentiment-analysis` | — | 用户情绪分析 | `200 credits / 份` (`placeholder=True`) | `preparing` | **已接入 (`RUNNABLE`)** | `store_sentiment.py`（近 30/90 天公开评论编码，少于 30 条自动未计费解冻） |
| 7 | `voc-opportunity-insight` | — | VOC 机会点洞察 | `200 credits / 份` (`placeholder=True`) | `preparing` | **已接入 (`V13_SLUGS`)** | `store_v13_executors.py`（LLM + 评论语料，少于 5 条 `MIN_VOC_SAMPLES` 自动不计费） |
| 8 | `voc-nps-estimation` | — | VOC NPS 测算 | `150 credits / 份` (`placeholder=True`) | `preparing` | **已接入 (`V13_SLUGS`)** | `store_v13_executors.py`（95% 置信区间代理 NPS + 归因，明示非问卷直采） |

> [!IMPORTANT]
> **实态关键洞察**：代码层 `RUNNABLE` 集合共包含 **6 条**可执行工作流（早期已接入的 `content-review`、`user-sentiment-analysis` + Wave 4 新增接入的 **4 条 v1.3 工作流** `voc-opportunity-insight`、`voc-nps-estimation`、`ad-diagnosis`、`data-collect`），其余 2 条（`storyboard`、`viral-remake`）无执行器。且所有 8 条工作流在数据库中默认 `status='preparing'`、`price_placeholder=True`（阻止 `store_workflow_status` 直接切 `listed`，内测期通过 `StoreBetaAccess` 放行）。

### 2.3 认证鉴权四轨体系与 API 路由全景
1. **Web 浏览器同源会话轨（`sagegogo.com`）**:
   - 登录认证：Logto OIDC RP（`backend/oidc_rp.py`，`/api/auth/oidc/start|callback|logout`，授权回调在同一事务自动落库 `AccountProfile.agreement_version`）+ Google OAuth（`google_auth.py`，网关层 `/api/auth/google/callback` 当前保持 403 独立发布门禁）+ 受 `AUTH_LEGACY_LOGIN_ENABLED` 控制的密码/验证码维护轨。
   - 会话与防伪：`sessionid`（`HttpOnly`, `Secure`, `SameSite=Lax`, 7 天）+ `csrftoken`（`HttpOnly`, `Secure`, `SameSite=Lax`，前端从 `GET /api/auth/session` 获取 `csrf_token` 并通过 `X-CSRFToken` 发送）；所有账户绑定写接口强制校验 `X-Billing-Account` 请求头与 `request.session['active_account_id']` 一致，不一致立即返回 `409 ACCOUNT_CHANGED`（`store_web.py:30-32`、`store_keys.py:277-279`）。
2. **桌面端原生 Bearer Token 轨（`Sanbao` / Electron Main → `/api/desktop/*`）**:
   - `backend/desktop_auth.py` + `backend/desktop_store.py`：仅接受 `Authorization: Bearer <Logto JWT>`（RS256/384/512, ES256/384/512），基于内存缓存 JWKS 验签并校验 `iss`、`aud`（默认 `https://api.sagegogo.com`）、`client_id`（`sage-desktop`）及 `scope`（Store 路由要求 `SAGE_DESKTOP_STORE_SCOPE`，默认 `desktop.store`），映射 `ExternalIdentity(issuer, subject)` 至 Django `User`。**绝不读取 Django Session/Cookie**；通过 `X-Billing-Account` 指定企业或个人计费账户，复用 `store.py` 与 `store_web.dispatch(..., source='app')`。
3. **外部 AI 工具远程 MCP / OAuth 设备码轨（`store.sagegogo.com` & `sagegogo.com`）**:
   - 设备码发放与轮询（`store_keys.py:628-728`）：`POST /oauth/device`、`POST /oauth/token`（`@csrf_exempt`，校验 `Origin` 仅允许 `SITE_URL` 或 `STORE_PUBLIC_URL`）。
   - 远程 MCP（`store_mcp.py:409-491`）：`POST /mcp/v1`（`@csrf_exempt`，`Authorization: Bearer sk-sage-...`，每 Key 60 次/分钟限流，提供 11 个标准 MCP 工具）。
4. **签名临时文件下载轨**:
   - `GET|HEAD /api/store/inputs/<uuid:file_id>?exp=&sig=`（24h HMAC）与 `GET|HEAD /api/store/downloads/<str:number>/<str:name>?exp=&sig=`（7d HMAC），响应强制 `Cache-Control: private, no-store` 与 `Content-Security-Policy: default-src 'none'`。

### 2.4 现有静态前端页、网关规则与自动化门禁耦合清单
- **现有 Store 静态页（`src/pages/store*`，共 12 个 HTML 源 + 构建生成的 12 个 `-en.html` + 7 个 JS/CSS）**:
  - 目录页：`store.html` + `store.js` + `store.css`
  - 8 个工作流详情页：`store-content-review.html`、`store-storyboard.html`、`store-data-collect.html`、`store-ad-diagnosis.html`、`store-viral-remake.html`、`store-user-sentiment-analysis.html`、`store-voc-opportunity-insight.html`、`store-voc-nps-estimation.html`
  - 3 个功能交互页：`store-run.html`（+ `store-run.js`、`store-run.css`）、`store-device.html`（+ `store-device.js`、`store-keys.css`）、`store-confirm.html`（+ `store-confirm.js`）
- **跨页壳层耦合点**:
  - `src/pages/site-shell.js:175-186`：顶部主导航「产品」切换器通过 `document.body.classList.contains('store')` 判断当前是否处于 Sage Store，并生成指向 `pageURL('store')`（即 `pages/store(-en).html`）的切换链接。
  - `src/pages/profile.html:12`、`src/pages/profile.js:44, 781-782`、`src/pages/billing.js:759, 1147`：账户中心侧栏固定挂载 `profile.html#api-keys`、`profile.html#runs`、`profile.html#review` 三项入口及 `profile.html#usage` 下的「全部明细 / 按工作流 / 按 Key」页签；账单通知流中 `store_appeal_decided` 事件直接跳往 `profile(-en).html#review`；`store_mcp.py:138-139` 返回的 `keys_url` 亦指向 `/pages/profile(-en).html#api-keys`；`store_keys.py:663` 返回的 `verification_uri` 指向 `/pages/store-device.html`；`store_runs.py:447-449` 返回的 `confirm_url` 指向 `/pages/store-confirm(-en).html?quote=<code>`。
- **网关与现网测试门禁硬断言**:
  - `drafts/restricted-deploy/docker-nginx.conf`：
    - `Authorization` 请求头在 server 级被默认清空（第 89 行 `proxy_set_header Authorization '';`），仅在 `location ^~ /api/desktop/`（第 124 行）与 `location = /mcp/v1`（第 142 行）显式透传！
    - 缓存映射 `$sage_cache_control`（第 16-23 行）：仅当 URL 同时携带 `?v=<非空>` 且后缀为 `css|js|webp|png|jpe?g|svg|ico|mp4` 时才返回 `public, max-age=31536000, immutable`；未带 `?v=` 的 `.html/.css/.js/.txt/.xml/.json` 返回 `no-cache`（注意：Next.js 默认输出的 `/_next/static/chunks/abc123.js` 若不带 `?v=` 或不增补 `/_next/static/` 规则，在现有正则下会落入 `no-cache`，详见 [ADR-001](adr/ADR-001-nextjs-static-export-same-origin.md)）。
  - `drafts/restricted-deploy/prod-20261107/nginx-sagegogo.conf:104-173`（受 `tests/deployment-artifact-audit.py:35-43` 静态强校验）：`store.sagegogo.com` 仅放行 `/mcp/v1`、`/oauth/device`、`/oauth/token`、`/install/market.md` 四个路径并强制改写 `Host: sagegogo.com`，其余一切路径 `return 301 https://sagegogo.com$request_uri;`。
  - `tests/docker-audit.py`：强校验三容器拓扑（`set(running) == {'app', 'web', 'db'}`，第 637 行，**严禁新增 Node SSR 容器**）、只读根文件系统、Nginx 隐私错误日志 FIFO 过滤、静态 HTML gzip + `Cache-Control: no-cache` + ETag `304`、带 `?v=` 资源 `immutable` 缓存头、`sessionid`/`csrftoken` 安全属性及 PostgreSQL `sage_runtime` 无 DDL 权限。
  - `tests/release-audit.cjs` & `tests/content-pages-audit.cjs`：强校验官网首页与 20 个共享二级路由（含 `profile(-en).html`、`billing(-en).html`）的键盘导航焦点环、无横向滚动溢出（320px～1920px）、`粤ICP备2026173751号` 页脚存在性、`sitemap.xml` 纯净度。
  - `tests/store-ui.cjs`：强校验 `dist/pages/store*.html` 不得包含内部 Agent 源名称（`SV-Agent`、`AD Agent`、`<h2>来源</h2>`）、必须包含 `<meta name="robots" content="noindex,nofollow">`，且 `sitemap.xml` 不含 `store`。

---

## 3. 三仓协同架构与物理隔离契约

Sage Store 处于三仓协同体系的「只读供给发现、受控试用与声明式接入编排层」，三仓职责与数据传递边界严格物理隔离：

```mermaid
flowchart LR
  subgraph Soul["Sage-Native-soul（标准与契约真源仓）"]
    S1["6 类供给资产元数据 Schema"]
    S2["WP-D01-06 6维 OperatingScope 规范"]
    S3["UD-04 25实体定义 & D04-05 命名隔离规范"]
  end

  subgraph Sage2["Sage-2.0（官网 + Store 供给端 + 商业账务控制面）"]
    W1["web-store/ (Next.js 15 Static Export)\nsagegogo.com/store/*"]
    B1["Django Store 只读供给目录 & 缺口反馈\n受控试用 / 报价 / 运行 / 验收 / 申诉"]
    B2["AccessPlan 签名快照签发器\n(Claim-Check 最小引用 + 一次性短效票据)"]
    B3["控制面治理与商业账本\nBillingAccount / Credits / WP-D03-01 权威事件账本"]
  end

  subgraph Sanbao["Sanbao（桌面经营主端 / Electron 宿主）"]
    D1["本地企业经营状态 & 专家编排运行时"]
    D2["Logto OIDC Bearer (scope: desktop.store)\n+ X-Billing-Account"]
    D3["拉取并验签 AccessPlan 快照\n本地执行挂载并回传签名 AccessReceipt"]
  end

  Soul -->|"JSON Schema / OpenAPI 编译期契约同步"| Sage2
  Soul -->|"宿主协议与实体契约同步"| Sanbao
  W1 <-->|"同源 Session + CSRF + X-Billing-Account"| B1
  B1 -->|"只读投影 / Credits 预占结算"| B3
  W1 -->|"sage://store/access-plan?plan_id=...&ticket=...\n或离线下载 .sage-plan.json (零凭据夹带)"| D1
  D2 <-->|"HTTPS /api/desktop/store/*"| B2
  D3 -->|"POST /api/desktop/store/access-plans/{id}/receipts\n宿主签名回执 (成功/失败/待决/未知)"| B2
```

### 3.1 三仓硬边界准则
1. **`Sage-Native-soul`（标准真源仓）**：拥有六类资产 Schema（数字员工 `expert`、技能 `skill`、工作流 `workflow`、连接器 `connector`、知识包 `knowledge_pack`、行业策略包 `policy_pack`）、`OperatingScope` 6 维定义与 `D04-05` 脱敏词表的上游规范定义权；`Sage-2.0` 通过编译期版本化 JSON Schema 对齐，不私自发明冲突枚举。
2. **`Sage-2.0`（Store 供给与云端控制面仓）**：
   - 承载公开供给目录、方案对比、缺口登记（`StoreDemandSignup` + 结构化 `StoreCapabilityGap`）、线上受控样例试用（保留并平移既有 Django 可执行工作流、`quotes/runs/files/appeals/drafts`）、远程 MCP（`/mcp/v1`）与 API Key 预算治理。
   - **绝不越权持有企业本地经营过程态**，**绝不自签宿主接入成功回执**，**绝不开启线上真实人民币实扣与外部电商店铺写穿透**。
3. **`Sanbao`（桌面经营主端仓）**：
   - 拥有本地工作空间、真实连接器凭据落地、知识库范围绑定与多专家日常经营执行的宿主权威。
   - 与 `Sage-2.0` 之间**数据库物理隔离**，仅通过 `HTTPS /api/desktop/store/*`（Logto Bearer Token + `X-Billing-Account`）采用 **Claim-Check（最小引用传递）** 拉取经 Store 服务端签名的 `AccessPlan` 快照，并在本地完成预检/挂载后回传由宿主签名的四态 `AccessReceipt`（详见 [ADR-006](adr/ADR-006-access-plan-claim-check-and-host-receipt.md)）。

---

## 4. Stitch 92 页最新 UI/UX 契约总表（实时核验自 `projects/15574316014728000822`）

经 Stitch MCP 实时读取核实，项目 `15574316014728000822`（`SageWeb_Store`，最后更新时间 `2026-12-17T14:55:49Z`）共包含 **1 个 Design System 实例**（`node_9272404092578935415`：`Sage Store Web — Design System`）与 **92 张屏幕**（其中 `1.x` 官网关联屏幕 22 张，`2.x` Sage Store 专属屏幕 **70 张**，覆盖桌面端 1280px 中英文双语及移动端 390px 全流程）。

### 4.1 五大公开导航支柱 + 全局壳层 + 内部物理隔离面收敛架构
Store 重构前端将 10 张核心公开业务视图与既有运行/设备码/控制台流，严格收敛至 **5 大公开顶部二级导航支柱** + **`⌘K` 全局快速寻源面板** + **物理隔离的内部官方供给评审台**：

| 导航域 / 支柱 | 对应 Stitch 视图族（桌面中文 / 桌面英文 / 移动 390px） | Next.js 目标路由（同源 `/store/*`） | 核心交互契约与状态边界 |
| :--- | :--- | :--- | :--- |
| **支柱 1：发现目录**<br>*(Discover)* | • `2.1.1` 市场首页 (`node_3593876552723957516`)<br>• `2.1.3` Market Home EN (`node_2179069482745603611`)<br>• `2.1.4` 市场首页 390px (`node_3720732244042541701`)<br>• `2.1.2` 工作流/能力详情 (`node_18380317895649150694`)<br>• `2.1.5` Capability Detail EN (`node_7280405964795454071`)<br>• `2.6.1` store-detail 移动 (`node_6994593642988504424`) | `/store/`<br>`/store/en/`<br>`/store/catalog/[slug]/`<br>`/store/en/catalog/[slug]/` | 六类供给资产分面筛选、多方案并排对比抽屉、结果计费单位与不收费条款透明披露、双层状态徽标（`declared_supply_state` vs `runtime_gate_state`）。 |
| **支柱 2：试用与远程**<br>*(Trial & Remote)* | • `2.5.1` store-trial 样例与试用 (`node_3620204614145150338`) / EN `2.1.7` / 移动 `2.6.2`<br>• `2.5.4` store-remote 远程使用 (`node_16424339082227409211`) / EN `2.1.8` / 移动 `2.6.5`<br>• `2.2.1~2.2.6` 网页运行 6 步流 & 移动 `2.8.1~2.8.6`<br>• `2.3.1~2.3.7` 开发者文档与设备码授权 7 态 & 移动 `2.7.1~2.7.7` | `/store/trial/`<br>`/store/run/`<br>`/store/remote/`<br>`/store/device/`<br>`/store/confirm/`<br>*(均含 `/store/en/*` 对偶路由)* | 合成样例零配置沙盒试跑 + 平移既有可执行工作流（上传→30m锁定报价→预占运行→交付验收/3天申诉）+ 一句话 MCP 提示词复制 + RFC 8628 设备码四步核验。 |
| **支柱 3：我的能力**<br>*(My Capabilities · 含 5 子页横条)* | **5 子页水平切换横条**：<br>① `2.5.5` `store-owned` 已拥有能力 (`node_9743036761231973138`) / EN `2.1.9` / 移动 `2.6.6`<br>② `2.5.2` `store-access` 接入计划 (`node_12431960646765899718`) / EN `2.1.10` / 移动 `2.6.3`<br>③ `2.5.3` `store-entitlements` 权益开通 (`node_13777911459597661612`) / EN `2.1.11` / 移动 `2.6.4`<br>④ `2.5.6` `store-version` 版本与更新 (`node_15728465630112959228`) / EN `2.1.12` / 移动 `2.6.7`<br>⑤ `2.5.7` `store-exit` 退出影响 (`node_13505060493365857553`) / EN `2.1.13` / 移动 `2.6.8` | `/store/my/`<br>`/store/my/access-plan/`<br>`/store/my/entitlements/`<br>`/store/my/versions/`<br>`/store/my/exit-impact/`<br>*(均含 `/store/en/my/*`)* | 6 维 `OperatingScope` 声明式配置、7 维门禁灯实时预检、签名 `AccessPlan` 唤起桌面端/受控离线导入、宿主 `AccessReceipt` 四态展示、版本差异对比与退出影响面评估（连接器/知识库解绑级联预演）。 |
| **支柱 4：缺口反馈**<br>*(Gap Feedback)* | • `2.5.8` `store-gap` 缺口反馈 (`node_4023334966908370644`)<br>• `2.1.6` Gap Feedback EN (`node_3153278114752330239`)<br>• `2.6.9` store-gap 移动 (`node_4936107916488365458`) | `/store/gap/`<br>`/store/en/gap/` | 承接筹备中工作流「登记需求 + 上架通知」（复用 `StoreDemandSignup`）与新场景结构化缺口提报（绑定 `OperatingScope` 期望维度，不承诺自动排期）。 |
| **支柱 5：控制台**<br>*(Console)* | • `2.4.1` 运行记录 (`node_5103800850556373183`) / 移动 `2.9.1`<br>• `2.4.2` 待验收与申诉 (`node_1425348391531426190`) / 移动 `2.9.2`<br>• `2.4.3` 用量明细 (`node_13292393175143280685`) / 移动 `2.9.3`<br>• `2.4.4` API Key 管理 (`node_12696607915519660855`) / 移动 `2.9.4`<br>• `2.4.5` 新建 Key 弹窗 (`node_8476313131193903214`) / 移动 `2.9.5`<br>• `2.4.6` 企业管理 (`node_7547130953566586063`) / 移动 `2.9.6` | `/store/console/runs/`<br>`/store/console/review/`<br>`/store/console/usage/`<br>`/store/console/keys/`<br>*(企业管理与账单深链回 `/pages/profile.html#organization` 与 `/pages/billing.html`)* | 完整复用 `/api/store/runs|usage|keys|budget`，保持与 `profile.html#api-keys/#runs/#review` 双向深链兼容，统一 `tabular-nums` 对齐。 |
| **全局组件层** | • `⌘K` / `Ctrl+K` 全局命令寻源面板<br>• 390px 移动端拇指热区吸底栏（Bottom Thumb Bar）<br>• `Blueprint Inspector`（32px 右侧折叠式架构检视器） | 全局 Layout 挂载（`Blueprint Inspector` 生产构建默认物理剔除/隐藏） | `⌘K` 仅检索公开目录与五大支柱路由（零内部路由泄露）；390px 吸底栏承载高频支柱切换与主 CTA（安全区 `env(safe-area-inset-bottom)` 适配）。 |
| **内部物理隔离面**<br>*(Internal Only)* | • `2.5.9` `store-official` 官方供给内部评审台 (`node_794248752281900137`)<br>• `2.6.10` `store-official` 移动端 (`node_7101020093327288615`) | **移出 `/store/*` 公开树**<br>独立内部路径 `/internal/store-official/`（受网关 Basic Auth + Django `is_staff` 双重鉴权） | **三权分离**（提报人 / 独立复核人 / 准入签发人互斥）+ **五道准入硬门**（契约完备、Clean-Room 合规、合成夹具通过、成本与退费边界清晰、D04-05 脱敏洁净）。公开导航、`⌘K`、页脚、`sitemap.xml` **零引用**（详见 [ADR-002](adr/ADR-002-public-vs-internal-route-isolation.md)）。 |

### 4.2 Stitch 92 屏分类核对统计表

| 屏幕分组编号 | 业务归属模块 | 视口与语种 | 屏幕数量 | Stitch 节点核验状态 |
| :--- | :--- | :--- | :--- | :--- |
| `1.1.1` – `1.1.5` | 官网核心营销与文档页（首页 / AI团队 / 企业服务 / 定价 / 文档） | Desktop 1280px · ZH | 5 | 已实时核验 |
| `1.2.1` – `1.2.5` | 官网转化与账单页（免费体验 / 下载 / 登录 / 结账 / 我的账单） | Desktop 1280px · ZH | 5 | 已实时核验 |
| `1.3.1` – `1.3.5` | 官网英文对偶页（Home / AI Team / Enterprise / Pricing / Docs） | Desktop 1280px · EN | 5 | 已实时核验 |
| `1.4.1` – `1.4.7` | 官网移动端响应式页（首页 / 团队 / 企业 / 定价 / 下载 / 登录 / 结账） | Mobile 390px · ZH | 7 | 已实时核验 |
| `2.1.1` – `2.1.4` | Store 市场首页（ZH / EN / 390px）与工作流详情页（ZH） | Desktop 1280px & Mobile 390px | 4 | 已实时核验 |
| `2.1.5` – `2.1.13` | Store 英文对偶核心业务视图（Detail / Gap / Trial / Remote / Owned / Access / Entitlements / Version / Exit） | Desktop 1280px · EN | 9 | 已实时核验 |
| `2.2.1` – `2.2.6` | Store 网页运行与验收申诉 6 步流（上传 / 报价 / 审核中 / 交付验收 / 申诉弹窗 / 申诉中） | Desktop 1280px · ZH | 6 | 已实时核验 |
| `2.3.1` – `2.3.7` | Store 开发者接入文档与 OAuth 设备码授权 7 态流 | Desktop 1280px · ZH | 7 | 已实时核验 |
| `2.4.1` – `2.4.6` | Store 控制台 6 视图（运行记录 / 待验收申诉 / 用量明细 / Key 管理 / 新建 Key / 企业管理） | Desktop 1280px · ZH | 6 | 已实时核验 |
| `2.5.1` – `2.5.9` | Store 现代化扩展 9 视图（`store-trial` / `access` / `entitlements` / `remote` / `owned` / `version` / `exit` / `gap` + 内部 `store-official`） | Desktop 1280px · ZH | 9 | 已实时核验 |
| `2.6.1` – `2.6.10` | Store 现代化扩展 10 视图移动端（`detail` + `2.5.1~2.5.9` 全部 390px 对偶稿） | Mobile 390px · ZH | 10 | 已实时核验 |
| `2.7.1` – `2.7.7` | Store 开发者接入与设备码授权 7 态移动端 | Mobile 390px · ZH | 7 | 已实时核验 |
| `2.8.1` – `2.8.6` | Store 网页运行与验收申诉 6 步流移动端 | Mobile 390px · ZH | 6 | 已实时核验 |
| `2.9.1` – `2.9.6` | Store 控制台 6 视图移动端 | Mobile 390px · ZH | 6 | 已实时核验 |
| **合计** | **全项目屏幕总数（另含 1 个 Design System 节点 `node_9272404092578935415`）** | **1280px / 390px · ZH / EN** | **92** | **`STITCH_MCP_STATUS: ONLINE_VERIFIED`** |

---

## 5. 分三批里程碑交付路径（M1 → M2 → M3）与零停机切换策略

### 5.1 三阶段里程碑拆解

```mermaid
flowchart TD
  M1["M1：脚手架、同源构建集成与双模 HIG 壳层\n(web-store/ Next.js 15 Export + Nginx 缓存适配 + 公私路由物理隔离)"]
  M2["M2：六类供给资产只读投影、双态门禁、D04-05 序列化脱敏与发现/缺口闭环\n(Clean-Room 6维 OperatingScope + D-64 合成夹具 + ⌘K 寻源 + store-gap)"]
  M3["M3：受控试用工作流平移、AccessPlan 签名快照与桌面宿主回执闭环\n(平移既有可执行工作流/报价/申诉 + Claim-Check 桌面配对 + 全量门禁切流)"]
  M1 --> M2 --> M3
```

#### 里程碑 M1：脚手架、同源静态导出与 HIG 壳层基座
- **交付范围**:
  1. 初始化 `web-store/`（Next.js 15 App Router + React 19 + TypeScript `strict: true` + Tailwind CSS + Zustand），锁定 `output: 'export'`、`basePath: '/store'`、`trailingSlash: true`、`images: { unoptimized: true }`。
  2. 落地 Stitch `Sage Store Web — Design System` 双模语义 CSS 变量（`:root` 亮色 / `.dark` 暗色）、Liquid Glass 半透明顶栏（64px/56px）、390px 拇指热区吸底栏、中英路由切换器、法定主体与 `粤ICP备2026173751号` 合规页脚、全量 `<meta name="robots" content="noindex,nofollow">`。
  3. 落地 **零 CSS 渐变 CI 守卫**、**`tabular-nums` 数值排版组件**、**`Blueprint Inspector` 编译期生产剥离门禁**（[ADR-004](adr/ADR-004-stitch-hig-design-system-and-d04-05-isolation.md)）及 **`store-official` 物理路由隔离**（[ADR-002](adr/ADR-002-public-vs-internal-route-isolation.md)）。
  4. 打通 `Dockerfile` 多阶段构建（新增纯编译期 `node:22-bookworm-slim AS store-build` 阶段，产物拷入 `/srv/sage/dist/store/`，**生产运行态仍严格维持 `db + app + web` 三容器**）与 `docker-nginx.conf` `/store/_next/static/` `immutable` 长缓存规则（[ADR-001](adr/ADR-001-nextjs-static-export-same-origin.md)）。
- **M1 准出门禁**: `tests/docker-audit.py`、`tests/deployment-artifact-audit.py`、`tests/release-audit.cjs` 100% 绿灯；旧 `/pages/store*.html` 仍保持原样在线，零业务中断。

#### 里程碑 M2：六类资产元数据、Clean-Room `OperatingScope` 与发现/缺口闭环
- **交付范围**:
  1. 原生 Clean-Room 实现 `WP-D01-06` 6 维 `OperatingScope`（`brand × market × channel × product × period × campaign`）前后端校验器与 CI `BOS/SRC-015` 禁词扫描守卫（[ADR-005](adr/ADR-005-clean-room-operating-scope-and-entity-ledger-boundary.md)）。
  2. 生成 `D-64` 标准合成 JSON 夹具（2 合成租户、3 测试实例，`synthetic: true`），严禁 `B0...` 真实 ASIN。
  3. 扩展 Django Store 只读供给目录接口（`GET /api/store/catalog` 及详情接口），实现后端默认序列化层 `D04-05` 研发编码剥离（`ST-* / D01-D10 / SCN-* / BVS-* / K0-K8`）与 `declared_supply_state` / `runtime_gate_state` 双状态拆分（[ADR-003](adr/ADR-003-legacy-workflows-and-shell-coexistence.md)、[ADR-004](adr/ADR-004-stitch-hig-design-system-and-d04-05-isolation.md)）。
  4. 前端交付支柱 1（发现目录、详情、多方案对比）、支柱 4（`store-gap` 缺口反馈，兼容 `POST /api/store/signups` 并支持结构化缺口提报）及 `⌘K` 快速寻源面板。
- **M2 准出门禁**: D04-05 序列化负向断言测试（响应 JSON 零内部编码残留）、Clean-Room 扫描测试、合成夹具单测、双语 1280px/390px Playwright 视觉与键盘无障碍审计全绿。

#### 里程碑 M3：受控试用平移、声明式 `AccessPlan` 与桌面端回执闭环 + 零停机切流
- **交付范围**:
  1. 前端交付支柱 2（`store-trial` 合成样例试跑 + 平移既有可执行工作流 `store-run` 6 步流、`store-remote`、`store-device` 7 态流、`store-confirm` 超限确认）与支柱 5（控制台运行记录、待验收申诉、用量明细、API Key 管理）。
  2. 前后端交付支柱 3「我的能力」5 子页（`store-owned`、`store-access`、`store-entitlements`、`store-version`、`store-exit`）：后端签发 HMAC/Ed25519 签名的不可变 `AccessPlan` 快照与短效 Claim-Check 票据，支持 `sage://` 桌面唤起与离线受控 `.sage-plan.json` 导入降级（URL 零凭据夹带）；`desktop_store.py` 新增宿主签名 `AccessReceipt`（`succeeded` / `failed` / `pending` / `unknown` 四态）验签回传接口（[ADR-006](adr/ADR-006-access-plan-claim-check-and-host-receipt.md)）。
  3. 完成 `site-shell.js`、`profile.html`、`billing.js`、后端通知/MCP/OAuth 链接的平滑桥接与旧 `/pages/store*.html` URL 兼容重定向（[ADR-003](adr/ADR-003-legacy-workflows-and-shell-coexistence.md)）。
- **M3 准出门禁**: `UD-29` 全状态机确定性验收（双层状态门禁、7 维门禁灯、幂等重放、宿主四态回执、退费/申诉闭环）+ 全套 Django PG 隔离测试 + Docker 容器集成审计全绿。

### 5.2 零停机双轨演进与一键回滚策略
1. **双轨同源并存期（M1～M2）**：新应用挂载于 `/store/*`（物理目录 `/srv/sage/dist/store/`），既有静态页保留于 `/pages/store*.html`；`site-shell.js` 产品切换器与后端邮件/MCP 链接仍指向 `/pages/store*.html`，线上用户在 M1/M2 部署期间无感知，架构与 QA 团队可直接在同源 `/store/` 验证真实 Session/CSRF 联通。
2. **原子指针切流期（M3 验收通过后）**：
   - 第一步：在 `docker-nginx.conf`（或兼容桥接 HTML）上线 `/pages/store*.html` → `/store/...` 参数无损映射（特别是保留 `/pages/store-device.html?code=XXXX-9999` 与 `/pages/store-confirm.html?quote=QXXXXX` 查询串），同时保留 `profile.html#api-keys/#runs/#review` 原地可用并提供跳往 `/store/console/*` 的双向入口。
   - 第二步：切换 `src/pages/site-shell.js` 中 `Sage Store` 入口至 `/store/`（英文至 `/store/en/`），同步更新 `store_keys.py`、`store_runs.py`、`store_mcp.py` 中的 `verification_uri`、`confirm_url`、`detail_url`。
3. **秒级无损回滚**：由于数据库仅做向后兼容的新增表/新增只读字段（不破坏既有 20 个 Store 模型的任何列约束），且生产构建产物为不可变 Docker 镜像标签（`package-deployment.sh` 离线归档），若切流后发现前端异常，仅需将宿主机 Compose 切回上一已验收镜像 Tag（或恢复 `site-shell.js` 导航指针），无需回滚数据库即可在 10 秒内无损回退。
