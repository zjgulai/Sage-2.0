# Sage 2.0

面向出海品牌的独立官网与能力市场平台（`sagegogo.com`），包含 `web-homepage` Next.js 15 双语静态首页、26 个 v2 双语公开与账户/法律二级页、Sage Store V2 能力市场（`/store/`）、Django 5.2 + PostgreSQL 16 商业账务与账户后端、`egress` 白名单出站代理、macOS `Sage.app`（Apple Silicon）分发与自动更新源，以及对齐 `Sage-Native-soul` Contract Epoch 1.6（`51/51 pinned`）的契约门禁。仓库保留 WorldPilot 数字员工素材与历史记录，不替代已有 Sage 资产。

线上主站：`https://sagegogo.com/`（中文首页 `/`，英文首页 `/index-en.html`）；Sage Store：`https://sagegogo.com/store/`。`store.sagegogo.com` 仅承接 AI 工具与 MCP 接入所需的四条路径（`/install/market.md`、`/oauth/device`、`/oauth/token`、`/mcp/v1`），其余路径 `301` 回到主站对应网页。
运营主体与备案信息（由 `build.py` 自动注入全站静态页脚）：深圳市众妙之门科技有限公司 · 粤ICP备2026173751号。

## 架构总览

### 1. 静态官网（`web-homepage/` + `src/` + `build.py` -> `index.html`、`index-en.html`、`pages/`、`dist/`）

- `web-homepage/` 基于 Next.js 15（`next@^15.5.3`、React 19、`output: 'export'`、`trailingSlash: false`、Node `>=22.0.0 <23.0.0`）构建双语静态首页，导出根目录 `index.html`、`index-en.html` 与 `_next/static/` 静态资源树（配置确定性 `generateBuildId` 保证重复干净构建字节级一致），零 Google Fonts / 外链依赖，由 `build.py` 校验页脚、体积上限与洁净度后同步至根目录与 `dist/`。
- `src/` 为可维护二级页与共享源码：员工目录 `src/data/sage-catalog.js`、法律文本 `src/legal/`、桌面版本单一源 `src/desktop-release.json`，以及 `src/pages/` 下重构的 **26 个 v2 双语二级页**（13 对中英路由：5 对公开页 `team`/`enterprise`/`docs`/`pricing`/`download` + 8 对 Layer B 法律与账户页 `privacy`/`terms`/`auth`/`billing`/`checkout`/`profile`/`notifications`/`trial`，共享 `homepage-v2-pages.css`、`homepage-v2-account.css` 与 `homepage-v2-shell.js`）、**32 个 `/pages/store*.html` 保参跳转桥** 与 1 个已退役 `pages/product.html` 重定向页。
- `build.py` 仅使用 Python 3 标准库，输出根目录 `index.html`、`index-en.html`、`pages/*.html`、`robots.txt` 与 `sitemap.xml`；干净检出执行 `build.py` / `build.py --release` 时自动检查 `web-homepage/out` 新鲜度并在需要时自动执行 `npm --prefix web-homepage ci`、`typecheck` 与 `build`（Docker 第二阶段自动复用第一阶段预构建导出）；加 `--release` 时同步资源（`assets/people`、`assets/app`、`assets/video`、`assets/brand`、`assets/og` 等）、`install/market.md`、`web-homepage` 导出与 `web-store` 导出产物到 `dist/`。
- 仅 `index`、`team`、`enterprise`、`docs`、`privacy`、`terms` 输出 `index,follow` 并进入 `sitemap.xml`（共 12 条中英 URL）；其余公开页 `noindex,follow`，账户与 Store 页 `noindex,nofollow`。
- 本地 CSS/JS 与媒体引用自动追加内容哈希 `?v=<sha256[:12]>`，配合网关长期 `immutable` 缓存；头像（53 位数字员工：8 个专业域 50 位专家 + CEO/CGO/CGOV 三位管理）、地球贴图与演示视频均为外链 WebP/MP4。
- `install/market.md` 为外部 AI 工具的设备码授权与远程 MCP（`/mcp/v1`）接入说明，发布至 `/install/market.md` 与 `store.sagegogo.com/install/market.md`（`text/markdown`）。

### 2. Sage Store V2 能力市场（`web-store`，`/store/`）

- `web-store/` 基于 Next.js 15（`next@15.2.4`、React 19、`output: 'export'`、`basePath: '/store'`、`trailingSlash: true`、Node `>=22.0.0 <23.0.0`）构建，源码分公开面 `web-store/src/` 与内部面 `web-store/src-internal/`，承接六大能力支柱共 `914` 项目录资产（`908 runnable` / `0 preparing` / `6 explicit_gap`）：`852` 款 Bedrock MECE Skill + `40` 条云端工作流（8 原生 + 32 数据驱动 `workflow_pack.v1`，内置 104 个纯 `Decimal` 算子、8 积木声明式 UI `sage.deliverable_view.v1` 与 `.xlsx` 表格直传）+ `8` 连接器 + `4` 知识库 + `2` 工作台 + `2` 扩展包。
- 准入与按需装机：累计沉淀 `904` 条三权评审与 `1,808` 份胜任证据（`0` 筹备占位），并提供三轴 `20+53+5` 按需装机包（`GET /api/store/v1/catalog/starter-packs`：20 套场景包 + 53 位数字员工角色 + 5 大品类包）。
- 公开面：`npm --prefix web-store run build` 输出至 `web-store/out/`，共 **72 个静态 HTML 页面**（52 条中英核心公开路由——五大支柱、18 条控制台子路由、8 条标准工作流详情——连同 Wave 2 与桌面兼容别名预渲染），经 `build.py --release` 同步至 `dist/store/`。
- 内部评审台（`store-official`）：`npm --prefix web-store run build:internal` 独立输出至 `web-store/out-internal/`，发布至 `dist/internal/store-official/` 并挂载在 `/internal/store-official/`，受 Nginx Basic Auth 与 Django `is_staff` + 三权分立（提报 / 复核 / 裁决互斥）双重保护。
- 既有 32 个 `/pages/store*.html` 旧路由作为同源保参（`?query` 与 `#hash`）跳转桥。
- 发布校验（`build.py` `verify_store_static_tree`）：至少 52 个 `/store/` HTML 页与非空内部评审页；全部固定 `noindex,nofollow` 并含法定主体与 ICP 页脚；公开产物树零内部标识泄漏（`store-official`、`/internal/store-official`、`/api/store/internal`、`BlueprintInspector`）；`sitemap.xml` 永不含 `store` 或 `internal`。
- 接口面：同源会话轨 `/api/store/v1/catalog*`、`/api/store/v1/gaps/*`、`/api/store/v1/trials/synthetic`、`/api/store/v1/runs/<number>/*`、`/api/store/v1/access-plans*`、`/api/store/v1/governance/*`；桌面 Bearer 轨 `/api/desktop/store/*`；远程 MCP `/mcp/v1` 与设备码授权 `/oauth/device`、`/oauth/token`；内部评审轨 `/api/store/internal/official/reviews*`。

### 3. Django 5.2 + PostgreSQL 16 商业账务与账户后端

- 后端运行于 Python 3.12，使用 Django `5.2.17`（`backend/requirements.txt`）与 PostgreSQL 16（`drafts/restricted-deploy/compose.yaml` 的 `db` 服务）；应用分为 `backend/`（账户、认证、咨询、Store、桌面鉴权与治理、公开静态回退）、`backend/commerce/`（商品版本、报价/订单/支付尝试/资金事实/Credits/订阅/退款台账）与 `backend/desktop_governance/`（控制面 append-only 事件账本）。
- 正式商业目录：`purchase-2026-12` 共 **12 档正式商业套餐**（`backend/commerce/fixtures/billing_products_2026_12.json`，`terms_version = "purchase-2026-12"`），已在生产发布（`published = 12`、`draft = 0`）；早期 ¥0.01 验证 SKU `credits_verify_1c:1` 已置为 `retired`（保留历史记录，不物理删除）：
  - 个人固定期限订阅（6 档）：`pro:1`（月付 ¥199 / 2000 Credits）、`pro:2`（年付 ¥1990 / 单服务月 2000 Credits × 12 期）、`pro_plus:1`（月付 ¥499 / 6000 Credits）、`pro_plus:2`（年付 ¥4990 / 单服务月 6000 Credits × 12 期）、`ultra:1`（月付 ¥1990 / 26000 Credits）、`ultra:2`（年付 ¥19900 / 单服务月 26000 Credits × 12 期）
  - 企业固定期限订阅（2 档）：`teams:1`（月付 ¥699/席 / 8000 Credits/席）、`teams:2`（年付 ¥6990/席 / 单服务月 8000 Credits/席 × 12 期）
  - 一次性点数包（4 档）：`credits_pack_1k:1`（个人 ¥119 / 1000 点）、`credits_pack_5k:1`（个人 ¥549 / 5000 点）、`credits_pack_10k_biz:1`（企业 ¥990 / 10000 点）、`credits_pack_50k_biz:1`（企业 ¥4690 / 50000 点）
- 支付与商业开关：已接入支付宝与微信支付 Native 回调（`/api/payments/webhooks/alipay`、`/api/payments/webhooks/wechat`）；`SAGE_BILLING_PUBLIC_CHECKOUT_ENABLED` 为公开结账总闸（代码默认 `'0'`，其余 `BILLING_SALES_ENABLED`、`BILLING_CREDITS_PURCHASE_ENABLED`、`BILLING_ALIPAY_LIVE_ENABLED`、`BILLING_WECHAT_LIVE_ENABLED` 默认均为 `False`），仅在总闸、售卖开关、已批渠道、已批条款、渠道凭据全部齐备时，`/api/billing/catalog` 才返回 `checkout_enabled=true` 且 `mode="production"`（生产已开启公开售卖）；外部店铺高危写穿透保持关闭。
- 账务治理、退单与对账：通过 `bootstrap_sq4_roles` 维护 S-Q4 三权分立角色组（`sage_ops`、`sage_risk`、`sage_finance`，互斥校验与审计落盘）；线上已批退款与线下商户后台手工退单分别由 `execute_approved_refund` 与 `reconcile_manual_refund` 幂等承接；每日北京时间三表余额 + 9 项全账本异常探针只读财务对账由 `reconcile_daily_billing` 执行；官方售后、多席位扩容与发票开具通道为 `support@sagegogo.com`。
- 账户、鉴权与运维：Django 会话 + CSRF、Logto OIDC（`/api/auth/oidc/*`）、桌面 Bearer 令牌（`/api/desktop/*`，支持即时吊销）、Store API Key（`sk-sage-...`，库内仅存 SHA-256）与 RFC 8628 设备码流；健康探针 `/health/live`、`/health/ready`；管理命令位于 `backend/management/commands/` 与 `backend/commerce/management/commands/`（如 `bootstrap_sq4_roles`、`publish_billing_products`、`import_billing_products`、`check_billing_integrity`、`close_unpaid_orders`、`execute_approved_refund`、`reconcile_manual_refund`、`reconcile_daily_billing`、`report_billing_facts`、`store_workflow_status` 等）。

### 4. `egress` 白名单出站代理

- 定义于 `drafts/restricted-deploy/compose.egress.yaml` 与 `drafts/restricted-deploy/egress_proxy.py`。
- 只有独立的 `egress` 容器（UID `10001:10001`、只读根文件系统、`cap_drop: [ALL]`、无端口/卷/secrets 挂载）加入外部网络 `egress_external`；`app`、`db` 等其余服务仅驻留内部网络，无直接出网路由。`app` 通过 `HTTPS_PROXY=http://egress:3128` 发起所有外部供应商调用。
- 代理仅接受目标端口 443 的 HTTP `CONNECT` 隧道，且目标必须精确命中 DNS 白名单（`SAGE_EGRESS_ALLOW`：`auth.sagegogo.com`、`ses.tencentcloudapi.com`、`captcha.tencentcloudapi.com`、`sms.tencentcloudapi.com`、`openapi.alipay.com`、`api.mch.weixin.qq.com`，以及可选的 `SAGE_STORE_EGRESS_HOSTS`）；Google 端点（`SAGE_EGRESS_UPSTREAM_HOSTS`：`oauth2.googleapis.com`、`www.googleapis.com`）按配置经 `SAGE_EGRESS_UPSTREAM` 中转，未配置即拒绝。
- 直连解析结果仅放行全局可路由（`is_global`）且非多播地址，防止 DNS 指向私网；TLS 端到端透传，代理不解密或观察请求体与凭据。对应审计脚本：`tests/egress-config-audit.py` 与 `tests/egress-proxy-test.py`。

### 5. `Sage.app` macOS Apple Silicon（`arm64`）分发与自动更新源 `/releases/`

- 当前版本 `0.4.4`（macOS 13 及以上，仅 Apple Silicon `arm64`），提供 `Sage-0.4.4-arm64.dmg`（`430.2 MB`）与 `Sage-0.4.4-mac.zip`，DMG 与 ZIP 均经 Apple 双公证（Developer ID: `KUCMBTLGS8`）；下载页为 `pages/download.html` / `pages/download-en.html`（源码 `src/pages/download.html`）。
- 分发与自动更新源挂载于 `/releases/`（网关配置见 `drafts/restricted-deploy/docker-nginx.conf`）：
  - `GET /releases` 返回 `302` 跳转至 `/releases/latest-mac.json`（响应头 `Cache-Control: no-cache`）；
  - `/releases/` 目录索引返回 `404`；
  - 其余文件按静态资源提供已通过 Apple 双公证的 DMG（`Sage-0.4.4-arm64.dmg`，`430.2 MB`）与 ZIP（`Sage-0.4.4-mac.zip`），支持 HTTP `Range`（`206 Partial Content`）分段与断点续传，供 Squirrel.Mac 自动更新及手动下载使用。

### 6. 契约对齐（Contract Epoch 1.6）

- `contracts-pin.json` 锁定来自 `Sage-Native-soul` 提交 `028c592d33ce38a5acac14a30cf54d27b2302c96`（`028c592d`、`soul_pin_sha256=35424efddcb97ceb1bd9668a1c50cd0902b08e2c0da9f3112403bca766dab50d`）的 Contract Epoch `1.6`，消费方为 `Store`，共 **51 份受锁跨端契约（51/51 pinned，其中 `27` 份 Schema）**，覆盖 `schema`、`fixture`、`validation`、`ruleset`、`binding`、`prose`、`registry`、`catalog` 八类（注册接入、桌面 Bearer、能力绑定与 trace、AccessPlan / Receipt、确定性计算器、D04-05 脱敏、商业目录 `purchase-2026-12`、兼容矩阵、错误码、治理签核、验收账本、经营范围、53 专家与 117 卖家分类及 138 工作包目录、SDP-01 数据底座与 `D-69.1` 桌面静默建档 v2 契约簇等）。
- Epoch 1.6 新增索引 `[48..50]` 共 3 份「`D-69.1` 桌面静默建档 v2 契约簇」（含 D-72 撤销补强；前 48 份契约 SHA-256 零漂移）：
  - `docs/contracts/schemas/sage-identity-provisioning-v2.schema.json`：手机号/邮箱无感建档与桌面令牌吊销（v2）Schema。
  - `docs/contracts/fixtures/identity-provisioning/contract-v2.fixtures.json`：身份自动建档 v2 跨端夹具。
  - `docs/contracts/desktop-identity-provisioning-v2.md`：桌面身份自动建档与激活闭环 v2 规范。
- Epoch 1.5 新增 4 份数据底座（SDP-01）受锁 Schema 契约（前 44 份契约 SHA-256 零漂移）：
  - `docs/contracts/schemas/sage-data-resolve-or-collect-v1.schema.json`：SDP-01 数据切片解析与按需采集（resolve-or-collect）请求/响应 Schema。
  - `docs/contracts/schemas/sage-gold-dataset-slice-v1.schema.json`：SDP-01 标准金数据集切片（Gold Dataset Slice，含 K5–K8 切片类型）Schema。
  - `docs/contracts/schemas/sage-inbound-signal-envelope-v1.schema.json`：SDP-01 入站外部信号信封（Inbound Signal Envelope）Schema。
  - `docs/contracts/schemas/sage-outcome-feedback-v1.schema.json`：SDP-01 业务结果回流与反馈（Outcome Feedback）Schema。
- Epoch 1.4 新增 8 份受锁跨界契约：
  - `docs/contracts/registries/sage-error-codes-v1.schema.json`：全域错误码注册表 Schema（约束 131 条 HTTP 拒绝码闭表、4 个非 HTTP 核算结果码与卖家安全文案字段）。
  - `docs/contracts/registries/sage-mcp-tools-v1.json`：`/mcp/v1` 远程 MCP 工具注册表（单源锁定 11 个真实工具名、入参摘要、错误信封与长任务/幂等语义）。
  - `docs/contracts/schemas/sage-mcp-tools-v1.schema.json`：`sage-mcp-tools-v1.json` 的 Draft 2020-12 Schema 校验规范。
  - `docs/contracts/schemas/sage-artifact-bundle-v1.schema.json`：`.sagepack` 制品容器与信任链契约（Ed25519 官方公钥环 `kid` 钉扎、canonical digest 与 fail-closed 验签，严禁带内公钥）。
  - `docs/contracts/schemas/sage-capability-binding-v2.schema.json`：`capability-binding.v2.json` 六类扩展资产绑定的 Draft 2020-12 Schema。
  - `docs/contracts/schemas/sage-deeplink-uri-v1.schema.json`：桌面深链 URI 契约（仅放行 `sage://store/access-plan?code=<plan_code>`，限制编码与长度且未知路由零副作用拒绝）。
  - `docs/contracts/schemas/sage-desktop-update-feed-v1.schema.json`：`latest-mac.json` 双制品（zip + dmg）更新源、SHA-256、缓存头与最多 3 跳安全重定向契约。
  - `docs/contracts/schemas/sage-ingress-routing-contract-v1.schema.json`：部署无关入站路由契约（主机类与路径/方法、`Authorization` 透传/剥离边界、去 query 访问日志与缓存策略）。
- 门禁通过 `Sage-Native-soul/scripts/dev/verify-pin.mjs` 校验 `contracts-pin.json` 及全部 51 份契约哈希；当 `CI=true` 或 `SAGE_REQUIRE_CONTRACTS=1` 时由 `scripts/gate.sh` 自动执行（契约目录默认 `../Sage-Native-soul/docs/contracts`，可用 `SAGE_CONTRACTS_DIR` 覆盖）。

### 7. 容器与部署结构

- `Dockerfile` 采用多阶段构建：`store-build`（Node 22 同时构建 `web-store` 公开面/内部面与 `web-homepage` 静态首页并执行 `typecheck`）→ `build`（Python 3.12 安装依赖、复制预构建导出、执行 `build.py --release` 与 `collectstatic`）→ `app`（UID `10001`，Gunicorn 运行 Django）→ `web`（Nginx 1.28，UID `101`，静态托管与反代，错误日志经 `sage-nginx-entrypoint.sh` 过滤）。
- 运行时由 `drafts/restricted-deploy/compose.yaml` 与叠加文件编排 `db`（PostgreSQL 16）、`egress`、`app`、`web` 四个长期服务及一次性 `migrate` 任务；宿主机入口 Nginx 终止 TLS 后反代至容器入口。
- 安全边界：`/sales/`、`/internal/store-official/`、`/api/store/internal/*` 保留 Nginx Basic Auth 第二道门；Nginx 仅在 `/api/desktop/*` 与 `/mcp/v1` 透传 `Authorization` 头，其余 `/api/` 路由剥离该头；`/media/`、`/avatars/` 外部路径返回 `404`。

## 本地开发、构建与测试

### 环境要求

- Python 3.12（静态官网 `build.py` 仅需 Python 3 标准库；后端依赖见 `backend/requirements.txt` / `backend/requirements-dev.txt`）
- Node.js 22（`web-store/package.json` 与 `web-homepage/package.json` 均要求 `>=22.0.0 <23.0.0`）
- PostgreSQL 16（本地集成测试可选；`SAGE_ENV=test` 或 `development` 且未设 `SAGE_DB_NAME` 时默认使用 `tmp/sage-local.sqlite3`）
- Ego Lite（`SAGE_BROWSER_APP=ego-lite`）或 Playwright Chromium（本地浏览器与端到端审计默认使用 `SAGE_BROWSER_APP=ego-lite`，零 Chrome 依赖；若 Playwright 安装在非默认位置，通过 `PLAYWRIGHT_MODULE` 指定）

### 静态官网与 `web-homepage` 构建与本地预览

```sh
# 单独安装、类型检查并构建 Next.js 15 双语静态首页（输出至 web-homepage/out）
npm --prefix web-homepage ci
npm --prefix web-homepage run typecheck
npm --prefix web-homepage run build

# 首页开发预览模式
npm --prefix web-homepage run dev

# 生成根目录 index.html、index-en.html、pages/、robots.txt、sitemap.xml（缺失导出时自动构建 web-homepage）
python3 build.py

# 生成发布目录 dist/（自动校验并同步 web-homepage 与 web-store 导出，执行公私隔离、robots 与 ICP 校验）
python3 build.py --release

# 启动本地静态预览（默认 http://127.0.0.1:8896）
python3 -m http.server 8896 --bind 127.0.0.1
```

修改页面或样式时只改 `web-homepage/src/` 或 `src/`，经 `build.py` 重新生成，不直接手改生成页。

### web-store 构建与单测

```sh
npm --prefix web-store ci
npm --prefix web-store run typecheck
npm --prefix web-store test
npm --prefix web-store run build            # 公开面 -> web-store/out
npm --prefix web-store run build:internal   # 内部评审台 -> web-store/out-internal
npm --prefix web-store run verify:m1
npm --prefix web-store run verify:m2

# 开发模式（监听 :3100，/api、/oauth、/mcp、/pages、/assets、/install 代理至 SAGE_BACKEND_ORIGIN，默认 http://127.0.0.1:8000）
npm --prefix web-store run dev
```

### Django 后端与数据库

```sh
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt

# 本地检查与测试（未设 SAGE_DB_NAME 时使用 tmp/sage-local.sqlite3）
SAGE_ENV=test .venv/bin/python manage.py check
SAGE_ENV=test .venv/bin/python manage.py makemigrations --check --dry-run
SAGE_ENV=test .venv/bin/python -B manage.py test backend.store_tests

# 本地 PostgreSQL 16 联调（需先准备本地库与账号）
export SAGE_ENV=test
export SAGE_DB_NAME=sage_local SAGE_DB_USER=sage_local SAGE_DB_PASSWORD="<local-db-password>" \
       SAGE_DB_HOST=127.0.0.1 SAGE_DB_PORT=5432
.venv/bin/python manage.py migrate
.venv/bin/python -B manage.py test backend.store_tests backend.store_v2_m1_tests
```

### 统一门禁与回归审计

```sh
# 快速门禁（核心后端单测 + 契约/静态审计 + web-store 全构建校验 + build.py --release 含 web-homepage）
SAGE_BROWSER_APP=ego-lite ./scripts/gate.sh quick

# 全量门禁（全部 backend *_tests.py + 契约/静态/egress 审计 + web-store 全构建校验 + build.py --release）
SAGE_BROWSER_APP=ego-lite ./scripts/gate.sh full

# 同时校验 Contract Epoch 1.6 的 51 份契约 pin（CI 下自动开启）
SAGE_BROWSER_APP=ego-lite SAGE_REQUIRE_CONTRACTS=1 SAGE_CONTRACTS_DIR=../Sage-Native-soul/docs/contracts ./scripts/gate.sh quick
```

- 门禁报告写入 `tmp/gate-result.json`（可通过 `GATE_RESULT_PATH` 覆盖），Python 解释器可通过 `PYTHON_BIN` 指定。
- 浏览器与实库集成脚本（依赖本机 Ego Lite / Playwright 或本地服务/PostgreSQL，不在 CI 门禁内）：

```sh
# 静态页浏览器回归（需先启动本地静态服务）
SAGE_BROWSER_APP=ego-lite SAGE_URL=http://127.0.0.1:8896 node tests/release-audit.cjs

# Store V2 E2E 与 UI 审计（需先构建并提供本地服务）
SAGE_BROWSER_APP=ego-lite node tests/store-v2-e2e.cjs
SAGE_BROWSER_APP=ego-lite node tests/store-ui.cjs

# 隔离 PostgreSQL 16 + Ego Lite 全量审计
SAGE_BROWSER_APP=ego-lite PLAYWRIGHT_MODULE=<playwright-module-path> node tests/postgres-audit.cjs
```

- 本地容器构建与受限部署配置（Compose 叠加、只读根文件系统、secrets 挂载规范）见 `drafts/restricted-deploy/README.md`；不得提交 `.env`、密钥、数据库、`dist/` 或 `tmp/`。

## 仓库目录与文档入口

| 路径 | 说明 |
| --- | --- |
| `web-homepage/` | Next.js 15 双语静态官网首页源码（导出 `index.html`、`index-en.html`、`_next/static/`） |
| `src/`、`build.py`、`pages/`、`index*.html` | 26 个 v2 双语二级页、32 个 `/pages/store*.html` 跳转桥与全站构建装配（仅改源码，经 `build.py` 生成） |
| `web-store/` | Sage Store V2 Next.js 静态市场（公开 `src/` + 内部 `src-internal/`） |
| `backend/`、`backend/commerce/`、`backend/desktop_governance/` | Django 5.2 后端、商业账务与桌面治理 |
| `assets/people/`、`assets/brand/`、`assets/video/`、`assets/app/` | 当前官网头像（53 位）、品牌 SVG、演示视频与应用展示资源 |
| `digital-employees/` | 历史 102 位数字员工素材与溯源 |
| `install/market.md` | 外部 AI 工具 / MCP 接入说明 |
| `contracts-pin.json` | Contract Epoch 1.6 契约 pin（`Sage-Native-soul` 51 份受锁跨端契约） |
| `drafts/restricted-deploy/` | 容器编排、Nginx 网关、egress 代理与受限部署文档 |
| `scripts/gate.sh`、`tests/`、`.github/workflows/gate.yml` | 自动化门禁、静态/契约审计与浏览器回归 |
| [docs/WEBSITE_IMPLEMENTATION_AUDIT.md](docs/WEBSITE_IMPLEMENTATION_AUDIT.md) | 官网前后端实现审计与生产发布台账 |
| [docs/BILLING_DEVELOPMENT.md](docs/BILLING_DEVELOPMENT.md) | 计费、账户与上线开发记录 |
| [docs/WEBSITE_PAGE_DESIGN.md](docs/WEBSITE_PAGE_DESIGN.md) | 页面设计与中英文内容规范 |
| [docs/ENTERPRISE_AI_RESEARCH.md](docs/ENTERPRISE_AI_RESEARCH.md) | 企业服务与 AI 团队研究 |
| [docs/SAGE_APP_UI_HANDOFF.md](docs/SAGE_APP_UI_HANDOFF.md) | Sage.app UI 设计交付入口 |
| [docs/store-refactor/00-MASTER-PLAN.md](docs/store-refactor/00-MASTER-PLAN.md) | Store V2 现代化重构总体方案及 ADR/SPEC/TICKET |
| [design-qa.md](design-qa.md) | 视觉与交互 QA 记录 |
| [assets/brand/README.md](assets/brand/README.md) | 品牌 Logo 与视觉资源维护规范 |
| [assets/people/provenance.json](assets/people/provenance.json) | 53 位数字员工头像来源、ID 与 SHA-256 |
| [digital-employees/README.md](digital-employees/README.md) | 历史 102 位数字员工素材说明 |
| [tools/app-demo-video/README.md](tools/app-demo-video/README.md) | 官网演示视频渲染说明 |
| [drafts/restricted-deploy/README.md](drafts/restricted-deploy/README.md) | 容器化受限部署与 Compose 叠加说明 |
| [docs/WEBSITE_LAUNCH_READINESS.md](docs/WEBSITE_LAUNCH_READINESS.md) | 早期上线待办复盘（历史快照） |

## 维护约定

- 静态站点中英文功能边界保持一致；扩充词典或文案时同步检查动态交互，不把内部状态键当作展示文案翻译。
- 头像、员工目录与素材溯源以 `assets/people/` 及其 `provenance.json` 为准；品牌资源以 `assets/brand/README.md` 为准。
- 修改生成页之前先改 `web-homepage/`、`src/` 或 `web-store/` 源码并运行构建；发布部署须从确定提交重新构建并经独立门禁验收，不以本地 `dist/` 或文档提交推定生产已更新。
- 不将生产服务器地址、SSH 路径、凭据、密钥、环境变量值、数据库或临时证据写入仓库文档。
