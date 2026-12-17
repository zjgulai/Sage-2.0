# ADR-002: 公开供给目录与内部官方评审台（`store-official`）物理路由隔离及合规门禁

- **状态**: 已采纳 (Accepted)
- **灵魂仓追认**：已由 `Sage-Native-soul` D-66 追认清单（Q66-1）追认（2026-12-18）；语义权威在灵魂仓，本 ADR 为实现记录。
- **日期**: 2026-12-17
- **关联总纲**: [00-MASTER-PLAN.md](../00-MASTER-PLAN.md)
- **关联 Stitch 屏幕**: `2.5.9 store-official · 官方供给 (内部面)` (`node_794248752281900137`)、`2.6.10 store-official · 官方供给 (移动端)` (`node_7101020093327288615`)

---

## 1. 背景与安全风险

在 Stitch `SageWeb_Store` 设计稿中，包含专门面向官方供给准入治理的后台工作台 `store-official`（`2.5.9` 桌面端与 `2.6.10` 移动端），用于执行官方能力资产上架前的**三权分离评审**与**五道准入硬门核验**。

若将该视图与公开的五大支柱（发现目录、试用与远程、我的能力、缺口反馈、控制台）混编在同一公开路由树 `/store/*` 下，仅靠前端菜单隐藏或客户端 JS 角色判断拦截，将导致严重的架构与合规隐患：
1. **静态产物信息泄露**：由于 `web-store/` 采用 `output: 'export'`（[ADR-001](ADR-001-nextjs-static-export-same-origin.md)），任何位于 `/store/*` 下的路由都会在 `/srv/sage/dist/store/` 中生成公开可读的 `.html`、`.txt`（RSC payload）与 `.js` chunk，外部爬虫或攻击者可直接探测 `/store/official/` 获取内部准入规则、评审角色定义甚至内部研发编码。
2. **`⌘K` 命令面板与站内索引污染**：全局快速寻源索引若扫描同一路由表，极易在模糊搜索中暴露内部评审台入口。
3. **现网后台保护基线要求**：`Sage-2.0` 对内部销售与运营管理台 `/sales/` 已确立了「网关 HTTP Basic Auth 第二道门（`/run/secrets/preview_htpasswd`）+ Django `is_staff` 与细粒度 Model Permission」的双重纵深防御基线（`drafts/restricted-deploy/docker-nginx.conf:104-109`、`tests/docker-audit.py:725-726`）。
4. **搜索引擎隔离与法定备案合规**：`build.py:27-36, 78` 与 `tests/store-ui.cjs:166-170`、`tests/release-audit.cjs:171` 要求所有 Store 页面强制 `noindex,nofollow`、不进入 `sitemap.xml`，且所有页面页脚必须完整呈现法定运营主体与工信部 ICP 备案号。

---

## 2. 核心架构裁决

### 2.1 `store-official` 物理剥离出公开路由树（Zero Public Tree Presence）
1. **源码与构建产物物理分离**：
   - `web-store/src/app/` 公开路由树下**严禁存在 `official`、`store-official` 或 `admin` 目录**。
   - `store-official` 评审台具备两条受控落地路径（按构建隔离严格执行）：
     - **主路径（独立内部导出前缀）**：通过独立内部构建入口输出至 `/srv/sage/dist/internal/store-official/`（或直接挂载在 Django 受保护的 `/sales/store-official/` 内部模板视图下），在物理目录层级与公开 `/srv/sage/dist/store/` 完全隔离。
     - **构建期断路器**：CI/构建后置脚本扫描 `/srv/sage/dist/store/` 下全部 `.html`、`.js`、`.txt`、`.json`，一旦匹配到 `store-official`、`/internal/store-official` 或内部评审专用 API 路径 `/api/internal/store-official/`，构建立即失败退出（Exit 1）。
2. **公开触点四零原则（零引用契约）**：
   - **公开顶部 5 支柱导航与移动端 390px 吸底栏**：零引用；
   - **`⌘K` 全局命令面板静态/动态索引源**：零引用；
   - **全站页脚（Footer）与帮助文档外链**：零引用；
   - **`sitemap.xml` 与 `robots.txt`**：`sitemap.xml` 零收录；同时不在 `robots.txt` 中明文写出 `Disallow: /internal/store-official/`（避免通过 `robots.txt` 向攻击者暴露隐藏后台路径，统一以 `Disallow: /internal/` 或网关 `401/404` 保护）。

### 2.2 网关层 + Django 应用层双重纵深鉴权
所有 `store-official` 页面资源与配套后端接口（`/api/internal/store-official/*`）必须同时穿过两道独立门禁：

```mermaid
sequenceDiagram
  participant Staff as 内部评审员浏览器
  participant Nginx as 容器网关 (docker-nginx.conf)
  participant Django as Django 后端 (is_staff + 三权分离校验)
  participant DB as PostgreSQL (StoreSupplyReview / Audit)

  Staff->>Nginx: GET /internal/store-official/ (或 POST /api/internal/store-official/*)
  alt 未携带有效网关 Basic Auth (/run/secrets/preview_htpasswd)
    Nginx-->>Staff: 401 Unauthorized (WWW-Authenticate: Basic)
  else 网关口令通过
    Nginx->>Django: 反代请求 (或校验内部静态资源访问权限)
    alt 未登录 Django Session 或 user.is_staff == False 或无对应评审 Permission
      Django-->>Staff: 403 Forbidden (STAFF_PERMISSION_REQUIRED)
    else 角色与互斥权限校验通过
      Django->>DB: 写入不可篡改评审记录与操作审计
      Django-->>Staff: 200 OK (Cache-Control: private, no-store)
    end
  end
```

1. **网关第一道门（`docker-nginx.conf`）**：
   - 与 `/sales/`（`docker-nginx.conf:104-109`）同级保护，`location ^~ /internal/store-official/` 与 `location ^~ /api/internal/store-official/` 强制启用 `auth_basic "Sage internal"; auth_basic_user_file /run/secrets/preview_htpasswd; gzip off;`。未经网关口令认证的公网探测直接在 Nginx 边缘被 `401` 拦截，无法触达静态文件或 Gunicorn 工作进程。
2. **Django 第二道门（`is_staff` + 三权分离 + 五道准入硬门）**：
   - 后端接口拒绝匿名用户与任何普通租户 `owner`/`billing_admin`（即便其拥有企业最高账单权限，`user.is_staff` 为 `False` 时一律 `403`）。
   - **三权分离服务端硬约束**：同一供给候选版本（`candidate_id` + `version`）的以下三个角色必须在服务端校验 `user_id` 互不相同，任一重合直接返回 `409 SEPARATION_OF_DUTIES_VIOLATION`：
     1. **提报人（Submitter）**：`submitted_by_id`（权限 `backend.submit_official_supply`）
     2. **独立复核人（Technical & Compliance Reviewer）**：`reviewed_by_id`（权限 `backend.review_official_supply`，要求 `reviewed_by_id != submitted_by_id`）
     3. **准入签发人（Release Approver）**：`approved_by_id`（权限 `backend.approve_official_supply`，要求 `approved_by_id not in {submitted_by_id, reviewed_by_id}`）
   - **五道准入硬门服务端状态机校验**（任一未达 `passed` 禁止签发上架）：
     1. **Gate 1 · 元数据与 Schema 契约门**：输入/交付物/结果计费单位/不收费边界/中英文双语文案齐全，且正式单价已解除 `price_placeholder=True`（与现有 `store_tests.py:133-137` `PRICE_PLACEHOLDER` 门禁保持一致）；
     2. **Gate 2 · Clean-Room 与来源合规门**：无 `BOS / SRC-015` 污染，第三方依赖与公开数据源边界已核验；
     3. **Gate 3 · D-64 合成夹具回归门**：基于 `synthetic: true` 标准合成夹具的确定性执行与幂等重放测试通过证据哈希已登记；
     4. **Gate 4 · 成本、配额与退费申诉门**：`ExecutionLedger` 成本上限、日限额、0 有效样本自动免计费释放预占及 3 天申诉规则已就绪；
     5. **Gate 5 · D04-05 卖家命名隔离门**：公开序列化快照经正则扫描确认零 `ST-* / D01-D10 / SCN-* / BVS-* / K0-K8` 内部研发编码残留（详见 [ADR-004](ADR-004-stitch-hig-design-system-and-d04-05-isolation.md)）。

### 2.3 全量 Store 路由 `noindex, nofollow` 与法定主体 ICP 页脚硬契约
1. **全量 `noindex, nofollow` 双重加固**：
   - **HTML Meta 层**：Next.js `web-store/src/app/layout.tsx` 顶层 `metadata` 写死 `robots: { index: false, follow: false, nocache: true }`，确保导出的每一张 `/store/**/*.html` 均内嵌 `<meta name="robots" content="noindex, nofollow"/>`（兼容 `tests/store-ui.cjs:168` 断言）。
   - **HTTP 响应头层**：在 `docker-nginx.conf` 的 `location ^~ /store/` 与 `location ^~ /internal/` 中统一附加 `add_header X-Robots-Tag "noindex, nofollow, noarchive" always;`。
   - **`sitemap.xml` 隔离**：`build.py:27, 141-147` 的 `INDEXED_PAGES` 保持仅含 `('index', 'team', 'enterprise', 'docs', 'privacy', 'terms')`，`tests/store-ui.cjs:170` 的 `!sitemap.includes('store')` 断言持续生效。
2. **法定运营主体与 ICP 备案页脚统一注入**：
   - `web-store/` 全局共享 `<StoreFooter />` 组件必须与 `build.py:28-36` 及 `src/pages/billing.js:246` 逐字对齐：
     - 中文与英文页面底部均固定渲染 `.sage-legal` 法定合规行：
       - 隐私政策链接：`/pages/privacy.html`（英文页 `/pages/privacy-en.html`）
       - 服务条款链接：`/pages/terms.html`（英文页 `/pages/terms-en.html`）
       - 法定主体声明：`<span lang="zh-CN">© 2026 深圳市众妙之门科技有限公司</span>`
       - 工信部备案外链：`<a href="https://beian.miit.gov.cn/" target="_blank" rel="noopener noreferrer" lang="zh-CN">粤ICP备2026173751号</a>`（注意：即使在 `/store/en/*` 英文路由下，法定主体与粤 ICP 备号亦保留简体中文原文并标注 `lang="zh-CN"`，与 `README.md:41` 现网合规规范完全一致）。

---

## 3. 验证与门禁断言

1. **构建产物隔离测试**：断言 `dist/store/**/*` 中不包含 `store-official` 字样，`dist/sitemap.xml` 不包含 `/store`。
2. **网关未授权阻断测试**：在 `docker-audit.py` 扩展探测中，不带 Basic Auth 请求 `/internal/store-official/` 与 `/api/internal/store-official/candidates` 必须返回 `401`；携带普通租户 Owner Session 但 `is_staff=False` 访问内部 API 必须返回 `403`。
3. **三权分离负向单测**：同一 `staff` 用户尝试同时担任提报人与复核人、或复核人与签发人，以及五道准入门任一为 `pending/failed` 时尝试执行 `approve`，服务端必须返回 `409` 且 `StoreWorkflow.status` 保持 `preparing` 不变。
