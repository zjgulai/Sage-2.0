# ADR-001: `web-store/` 采用 Next.js 15 静态导出并同源挂载于 `sagegogo.com/store/*`

- **状态**: 已采纳 (Accepted · 取代 [ADR-0542](../../adr/ADR-0542-STORE-AND-AUTH.md) 中 §2.2/§2.3 关于 Web UI 独立子站容器化的部分，保留 §2.1 OIDC 自动签署条款机制)
- **灵魂仓追认**：已由 `Sage-Native-soul` D-66 追认清单（Q66-1）追认（2026-12-18）；语义权威在灵魂仓，本 ADR 为实现记录。
- **日期**: 2026-12-17
- **关联总纲**: [00-MASTER-PLAN.md](../00-MASTER-PLAN.md)
- **前置硬约束**: `UD-14/17`（首批重构业务边界）、`UD-29`（技术与状态机验收先行）、三容器生产拓扑安全基线

---

## 1. 背景与架构张力

在启动 Sage Store 92 屏现代化重构（覆盖 5 大导航支柱、`⌘K` 快速寻源、6 维 `OperatingScope` 交互表单与桌面配对工作台）时，原有的纯手写 DOM 脚本模式（如 `src/pages/store.js`、`src/pages/store-run.js`、`src/pages/profile.js` 动辄 700～1800 行命令式拼接）已无法安全维护复杂的客户端状态机、双语组件复用与严格类型契约。

但与此同时，`Sage-2.0` 现网与安全审计门禁存在四道不可逾越的物理约束：
1. **三容器最小攻击面门禁**：`tests/docker-audit.py:636-637` 强制断言长期运行的 Compose 服务集合严格等于 `{'app', 'web', 'db'}`，且 `app`（UID `10001`）与 `web`（UID `101`）均运行在 `read_only: true`、`cap_drop: [ALL]`、`no-new-privileges:true` 沙盒中（`tests/docker-audit.py:647-661`）。**生产环境新增 Node.js SSR 容器会直接击穿容器审计门禁并扩大运行时攻击面**。
2. **主站同源 Session/CSRF Cookie 硬绑定**：`backend/settings.py:69-75` 锁定 `SESSION_COOKIE_HTTPONLY = True`、`SESSION_COOKIE_SECURE = True`、`SESSION_COOKIE_SAMESITE = 'Lax'`、`CSRF_COOKIE_HTTPONLY = True`（无 `SESSION_COOKIE_DOMAIN = '.sagegogo.com'` 跨子域放宽）。一旦 Web UI 迁往 `store.sagegogo.com`，主站登录态无法共享，且会引发跨域 Cookie 暴露面。
3. **`store.sagegogo.com` 子域名现网职责已收敛**：根据 `README.md:5-9`、`drafts/restricted-deploy/prod-20261107/nginx-sagegogo.conf:104-173` 以及自动化部署审计 `tests/deployment-artifact-audit.py:39-43`，`store.sagegogo.com` 已锁定为**仅面向外部 AI 工具调用的机器子域名**（仅放行 4 个端点，其余一律 301 回 `https://sagegogo.com$request_uri`）。
4. **Nginx 内容哈希长缓存与 ETag 协商策略**：`drafts/restricted-deploy/docker-nginx.conf:16-23` 与 `tests/docker-audit.py:730-747` 对静态 HTML 与静态资源的 `Cache-Control` 响应头有精确断言。

---

## 2. 核心架构裁决

### 2.1 前端技术栈与静态导出锁定
在仓库根目录新建 `web-store/` 工作区，采用以下技术栈并冻结构建输出模式：
- **核心框架**: Next.js 15 (App Router) + React 19 + TypeScript (`"strict": true`, `"noUncheckedIndexedAccess": true`)
- **样式与状态**: Tailwind CSS（映射 Stitch Apple HIG 双模 CSS 变量）+ Zustand（仅管理客户端筛选、对比抽屉、`⌘K` 面板、多步向导草稿态，不缓存跨账户敏感数据）
- **生产导出硬契约**（`web-store/next.config.ts`）：
  - `output: 'export'`（纯静态 HTML/CSS/JS 编译产物，**零 Node.js 运行时服务，禁止使用 Server Actions、运行时 API Routes、ISR 或 Edge Middleware**）
  - `basePath: '/store'`
  - `trailingSlash: true`（生成 `/store/index.html`、`/store/gap/index.html` 等目录索引结构，完美契合 `docker-nginx.conf:162` 的 `location / { try_files $uri $uri/ =404; }`）
  - `images: { unoptimized: true }`（静态导出无需 `/_next/image` 动态裁剪服务，构建期统一使用预生成的 WebP/SVG 资产）

### 2.2 Docker 多阶段构建集成（零生产 Node 容器）
在 `Dockerfile` 中仅增加一个**纯编译期阶段** `store-build`（例如固定 digest 的 `node:22-bookworm-slim AS store-build`）：
1. 编译期执行 `npm ci --ignore-scripts` 与 `npm run build`（内含 TypeScript 类型检查、零渐变校验与 `Blueprint Inspector` 生产剔除校验），产出 `web-store/out/`。
2. 将 `web-store/out/` 拷贝至 `web`（`nginx:1.28-alpine`）镜像的 `/srv/sage/dist/store/`。
3. **生产运行态镜像层**：`app` 与 `web` 镜像内不含 `node`/`npm` 二进制，Compose 运行态服务集合保持 `{'app', 'web', 'db'}` 不变，100% 满足 `tests/docker-audit.py:637`。

---

## 3. 关键协同机制深度论证

### 3.1 与 `store.sagegogo.com` 机器子域名的双域分工协同
现网宿主机网关 `drafts/restricted-deploy/prod-20261107/nginx-sagegogo.conf:104-173` 的路由契约完全保持不变，并与同源 `/store/*` 形成严密闭环：

| 访问域名与路径 | 宿主机 Nginx (`nginx-sagegogo.conf`) 行为 | 容器 Nginx (`docker-nginx.conf`) 与后端行为 |
| :--- | :--- | :--- |
| `https://store.sagegogo.com/mcp/v1` | 精确匹配（第 133 行），`client_max_body_size 29m`，强制改写 `proxy_set_header Host sagegogo.com;`，反代至 `127.0.0.1:9444` | 匹配 `location = /mcp/v1`（第 131 行），唯一透传 `Authorization: Bearer sk-sage-...` 至 `store_mcp.mcp` |
| `https://store.sagegogo.com/oauth/device`<br>`https://store.sagegogo.com/oauth/token`<br>`https://store.sagegogo.com/install/market.md` | 正则精确放行（第 152 行），强制改写 `Host sagegogo.com`，反代至 `127.0.0.1:9444` | `/oauth/*` 反代至 `store_keys.device_start/token`；`/install/market.md` 静态返回 UTF-8 Markdown |
| `https://store.sagegogo.com/store/*` 或任何其他路径 | 落入 `location /`（第 170-172 行）：**`return 301 https://sagegogo.com$request_uri;`** | 浏览器自动跳转至 `https://sagegogo.com/store/*`，由同源静态目录 `/srv/sage/dist/store/` 直接响应 |

- **协同收益**：
  1. 完整保留 `tests/deployment-artifact-audit.py:39-43` 对 `nginx-sagegogo.conf` 的 4 条硬断言（`Host sagegogo.com` 计数为 2、无 `Host $host`、保留 `301 https://sagegogo.com$request_uri`）。
  2. 开发者在任意位置误点 `https://store.sagegogo.com/store/...` 均无损 301 落回主站对应深链。
  3. AI 工具通过 `/oauth/device` 获取的 `verification_uri`（`https://sagegogo.com/store/device/` 或兼容期 `/pages/store-device.html`）天然落在主站会话域内。

### 3.2 同源共享 `sagegogo.com` Django Session / CSRF / 计费账户上下文
由于 `web-store/` 部署在 `https://sagegogo.com/store/*`，与官网及 `/api/*` 共享完全相同的 Origin（`https://sagegogo.com`）：
1. **零跨域鉴权摩擦**：所有客户端 `fetch('/api/...', { credentials: 'same-origin', cache: 'no-store' })` 自动携带 `HttpOnly` 的 `sessionid` 与 `csrftoken` Cookie。
2. **CSRF 令牌获取契约**：因 `backend/settings.py:73` 设定 `CSRF_COOKIE_HTTPONLY = True`，前端 JS 不读取 `document.cookie`，而是与既有 `src/pages/billing.js:95`、`src/pages/profile.js:781` 完全一致：启动时调用 `GET /api/auth/session` 获取响应 JSON 中的 `csrf_token`、`authenticated`、`user`、`accounts` 与 `active_account_id`，并在所有 `POST` 请求头附加 `X-CSRFToken: <csrf_token>`。
3. **多账户防串户乐观锁契约**：所有绑定计费账户的 Store 请求（`/api/store/keys|budget|quotes|runs|files|usage|funding|access-plans`）统一注入 `X-Billing-Account: <active_account_id>`。若用户在另一浏览器标签页切换了活跃账户，后端 `store_web.py:31-32` / `store_keys.py:278-279` 返回 `409 ACCOUNT_CHANGED`，Zustand Store 立即清空本地当前账户视图缓存并重新拉取 `/api/auth/session`，严防跨租户误写。
4. **统一登录回跳白名单兼容**：未登录态触发需求登记、试用运行或导出接入计划时，跳转 `/pages/auth(-en).html?return=/store/...`；`backend/google_auth.py` 与 `backend/oidc_rp.py:186-189` 的 `_safe_return_to()` 原生支持以 `/` 开头的同源相对路径，Logto OIDC 回调后直接 303 无缝跳回原 Store 深链。

### 3.3 `docker-nginx.conf` 缓存策略与门禁脚本兼容设计
核查 `drafts/restricted-deploy/docker-nginx.conf:16-23` 现有缓存映射表：
```nginx
map $arg_v $sage_asset_version { "" plain; default versioned; }
map "$sage_asset_version:$uri" $sage_cache_control {
    default "";
    "~^[a-z]+:/(api|sales|health|static)/" "";
    "~^versioned:.+\.(css|js|webp|png|jpe?g|svg|ico|mp4)$" "public, max-age=31536000, immutable";
    "~^plain:.+\.(webp|png|jpe?g|svg|ico)$" "public, max-age=86400";
    "~^[a-z]+:(/|.+\.(html|css|js|txt|xml|json))$" "no-cache";
}
```
- **现状摩擦点分析**：
  1. Next.js 静态导出的 JS/CSS/字体 chunk 路径形如 `/store/_next/static/chunks/main-a1b2c3d4.js`（文件名内嵌内容哈希，无 `?v=` 查询参数）。若按现有 `map` 规则，`$arg_v` 为空（`plain`），会命中第 22 行返回 `Cache-Control: no-cache`，失去一年期 `immutable` 长缓存。
  2. 目录索引 URL（如 `/store/`、`/store/gap/`）以 `/` 结尾且非根路径 `/`，在现有第 22 行正则 `^([a-z]+):(/|.+\.(html|...))$` 下不会命中 `no-cache`，而是落入 `default ""`。
  3. Next.js App Router 客户端路由预取与跳转会请求同目录下的 `.txt` RSC Flight 静态载荷文件（如 `/store/gap/index.txt`），已命中第 22 行的 `txt` 后缀返回 `no-cache`，随 HTML 版本同步协商。
- **最小增量兼容方案（M1 实施阶段落盘）**：
  在不改动任何既有官网规则与 `tests/docker-audit.py:730-747`、`tests/deployment-artifact-audit.py:44-50` 断言行的前提下，于 `$sage_cache_control` 映射表中增补两条精确规则：
  1. `"~^plain:/store/_next/static/.+\.(css|js|woff2?|webp|png|jpe?g|svg|ico)$" "public, max-age=31536000, immutable";`（利用 Next.js 构建期确定性文件指纹启用 `immutable` 缓存）；
  2. 将末行扩展为 `"~^[a-z]+:(/|/store/.+/|.+\.(html|css|js|txt|xml|json))$" "no-cache";`（确保 `/store/*/` 目录路由 HTML 与 `/index.html` 一样每次携带 `Cache-Control: no-cache` + ETag `304` 协商，发布新镜像后全球客户端零陈旧 HTML 残留）。
- **既有门禁零回归确认**：
  - `tests/docker-audit.py` 检查的 `/index.html`（`no-cache` + gzip + ETag `304`）、`/assets/earth-texture.webp?v=...`（`immutable`）、`/assets/og/sage-share.jpg`（`max-age=86400`）、`/robots.txt`（`no-cache`）、`/api/auth/session`（`no-store` 且无 gzip）全部原样命中，零冲突。
  - `tests/release-audit.cjs` 与 `tests/content-pages-audit.cjs` 扫描的 `index(-en).html` 及 20 个共享官网二级页（`pages/team.html` 等）不受 `/store/*` 子树任何干扰。

---

## 4. 后果与权衡

- **正向收益**:
  - 彻底消除生产 Node.js SSR 容器运维负担、内存开销与 CVE 暴露面，延续单机高可靠三容器架构。
  - 100% 继承主站 Logto OIDC + Django Session + CSRF + `X-Billing-Account` 安全边界，零跨子域 Cookie 改造风险。
  - 静态 HTML + RSC payload 由容器内 Nginx 直接以 `gzip` + `ETag` 高并发吐出，TTFB 稳定在毫秒级。
- **约束与应对**:
  - 动态详情路由（如 `/store/catalog/[slug]/`）必须在编译期通过 `generateStaticParams()` 枚举已知公开供给项；对于运行时新增的自定义草稿或运行单号（如 `R2026...`、`Q12345`、`plan_id`），统一采用固定静态路由配查询参数（如 `/store/run/?run=R...`、`/store/confirm/?quote=Q...`、`/store/my/access-plan/?plan=...`）在客户端同源拉取 JSON 渲染，兼顾静态导出确定性与动态业务灵活性。
