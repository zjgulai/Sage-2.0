# SPEC-04：多阶段构建、Nginx 网关规则、双轨平滑切流与全量自动化门禁技术规格书

- **文档编号**: `STORE-REFACTOR-SPEC-04`
- **阶段**: Stage 2（`to-spec` · 生产编码与工单拆解基准）
- **上游依据**: `00-MASTER-PLAN.md`、`ADR-001`、`ADR-002`、`ADR-003`、`ADR-004`、`ADR-005`、`SPEC-01`～`SPEC-03`
- **适用代码域**:
  - `Dockerfile`（仅增加纯编译期 `node:22-alpine` 阶段，运行态三容器不变）
  - `build.py`（`--release` 联动归档与合规头/页脚校验）
  - `drafts/restricted-deploy/docker-nginx.conf`（缓存正则、静态目录与内部评审台 Basic Auth 二道门）
  - `drafts/restricted-deploy/prod-20261107/nginx-sagegogo.conf`（确认**零改动**）
  - `src/pages/site-shell.js`、`src/pages/profile.html`、`src/pages/profile.js`、`src/pages/billing.js`、`src/pages/store*.html`
  - `tests/store-v2-contract-audit.py`（新建 6 项静态与契约断路器）

---

## 1. `Dockerfile`、`build.py` 与生产三容器拓扑兼容规格

### 1.1 `Dockerfile` 多阶段编译层精确设计（运行态零 Node 容器）

经核对存量 `Dockerfile:1-33` 与 `tests/docker-audit.py:633-686`，生产运行态服务集合必须严格等于 `{'app', 'web', 'db'}`，且镜像架构锁定 `linux/amd64`、`app` UID `10001:10001`、`web` UID `101:101`、只读根文件系统。

新增**纯编译期阶段 `store-build`**（不进入任何运行时镜像层，生产 `app` 与 `web` 容器内不含 `node` / `npm` 二进制）：

```dockerfile
# Stage 0: Pure build-time Next.js 15 static export (never shipped to runtime containers)
FROM node:22-alpine@sha256:e2b39f7b64281324929257d0f8004fb6cb4bf0fdfb9e8c587098760336795556 AS store-build
ENV NEXT_TELEMETRY_DISABLED=1 CI=1
WORKDIR /web-store
COPY web-store/package.json web-store/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY web-store/ ./
RUN npm run build

# Stage 1: Existing Python static site & Django collectstatic builder
FROM python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258 AS build
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt /app/requirements.txt
RUN python -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY build.py manage.py /app/
COPY src /app/src
COPY assets /app/assets
COPY install /app/install
COPY backend /app/backend
COPY --from=store-build /web-store/out /app/web-store/out
COPY --from=store-build /web-store/out-internal /app/web-store/out-internal
RUN python build.py --release && SAGE_ENV=test /opt/venv/bin/python manage.py collectstatic --noinput

# Stage 2: app (100% unchanged runtime footprint, UID 10001:10001)
FROM python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258 AS app
ENV PATH=/opt/venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN groupadd --gid 10001 sage && useradd --uid 10001 --gid sage --no-create-home sage && mkdir /app/media /app/store-files && chown sage:sage /app/media /app/store-files && chmod 700 /app/media /app/store-files
COPY --from=build /opt/venv /opt/venv
COPY --from=build /app/backend /app/backend
COPY --from=build /app/manage.py /app/manage.py
COPY --from=build /app/src/pages/billing-catalog.json /app/src/pages/billing-catalog.json
COPY drafts/restricted-deploy/docker-entrypoint.py drafts/restricted-deploy/docker-gunicorn.conf.py drafts/restricted-deploy/egress_proxy.py /app/deploy/
USER 10001:10001
ENTRYPOINT ["python", "/app/deploy/docker-entrypoint.py"]
CMD ["gunicorn", "backend.wsgi:application", "--config", "/app/deploy/docker-gunicorn.conf.py"]

# Stage 3: web (100% unchanged runtime footprint, UID 101:101, serves /srv/sage/dist/store & /srv/sage/dist/internal/store-official)
FROM nginx:1.28-alpine@sha256:a8b39bd9cf0f83869a2162827a0caf6137ddf759d50a171451b335cecc87d236 AS web
COPY --from=build /app/dist /srv/sage/dist
COPY --from=build /app/tmp/admin-static /srv/sage/static
COPY drafts/restricted-deploy/docker-nginx.conf /etc/nginx/nginx.conf
COPY --chmod=0555 drafts/restricted-deploy/sage-nginx-entrypoint.sh /usr/local/bin/sage-nginx-entrypoint
USER 101:101
ENTRYPOINT ["/usr/local/bin/sage-nginx-entrypoint"]
CMD ["-g", "daemon off;"]
```

### 1.2 `build.py --release` 联动校验与归档扩展规格

核对存量 `build.py:219-237`，`--release` 将构建产物统一汇聚至 `ROOT / 'dist'`（同时供 `SAGE_ENV=development` 下 `backend/views.py:1157-1168` `public_file()` 直接静态托管，以及 `Dockerfile` `COPY --from=build /app/dist /srv/sage/dist` 打包）。在 `build.py` 的 `if '--release' in sys.argv:` 代码块末尾追加 `sync_web_store_export(output)` 函数：

1. **产物存在性校验**：
   - 若 `ROOT / 'web-store/out/index.html'` 不存在：
     - 本地开发执行 `python build.py --release` 时，自动调用 `subprocess.run(['npm', '--prefix', str(ROOT / 'web-store'), 'run', 'build'], check=True)`；
     - Docker 构建环境中因已由 `COPY --from=store-build` 注入 `web-store/out` 与 `web-store/out-internal`，直接跳过子进程编译，保持 `python:3.12-slim-bookworm` 零 Node 依赖。
2. **洁净归档复制**：
   - `shutil.rmtree(output / 'store', ignore_errors=True)` → `shutil.copytree(ROOT / 'web-store/out', output / 'store')`
   - `shutil.rmtree(output / 'internal/store-official', ignore_errors=True)` → `shutil.copytree(ROOT / 'web-store/out-internal', output / 'internal/store-official')`
3. **构建期发布前硬断言（`verify_store_static_tree`）**：
   - 遍历 `(output / 'store').rglob('*.html')`（必须 `>= 52` 张中英页面）：
     - 断言每张 HTML 包含 `noindex` 与 `nofollow`；
     - 断言每张 HTML 包含 `LEGAL_ENTITY`（`深圳市众妙之门科技有限公司`）与 `ICP_LICENSE`（`粤ICP备2026173751号`）；
     - 断言 `(output / 'store')` 全目录所有文本文件零 `store-official` 字符串命中。
   - 保持 `INDEXED_PAGES = ('index', 'team', 'enterprise', 'docs', 'privacy', 'terms')`（`build.py:27`）一行不改，确保 `dist/sitemap.xml` 永不包含任何 `/store` URL。

---

## 2. Nginx 网关精确改动规格（`drafts/restricted-deploy/docker-nginx.conf`）

### 2.1 `$sage_cache_control` 映射表精确正则更新

核对 `docker-nginx.conf:16-23`、`tests/docker-audit.py:730-747` 与 **`tests/deployment-artifact-audit.py:46`（硬断言字面量 `'json))$" "no-cache"' in gateway`）**，`$sage_cache_control` 精确更新如下：

```nginx
    map $arg_v $sage_asset_version { "" plain; default versioned; }
    map "$sage_asset_version:$uri" $sage_cache_control {
        default "";
        "~^[a-z]+:/(api|sales|health|static|internal)/" "";
        "~^[a-z]+:/store/_next/static/.+\.(css|js|woff2?|webp|png|jpe?g|svg|ico)$" "public, max-age=31536000, immutable";
        "~^versioned:.+\.(css|js|webp|png|jpe?g|svg|ico|mp4)$" "public, max-age=31536000, immutable";
        "~^plain:.+\.(webp|png|jpe?g|svg|ico)$" "public, max-age=86400";
        "~^[a-z]+:(/|/store/(?:.+/)?|.+\.(html|css|js|txt|xml|json))$" "no-cache";
    }
```

#### 正则命中顺序与审计兼容逐条证明
1. `/store/_next/static/chunks/app-8f1c2d.js` 或 `/store/_next/static/media/icon.9a1b.webp`：优先命中第 2 条规则 → 返回 `Cache-Control: public, max-age=31536000, immutable`（利用 Next.js 构建内容哈希实现一年不可变长缓存）。
2. `/store/`、`/store/en/`、`/store/access/`（目录索引）以及 `/store/index.html`、`/store/gap/index.txt`（App Router RSC 静态载荷）：命中末行 → 返回 `Cache-Control: no-cache` 并由 Nginx 自动计算 `ETag`（支持 `If-None-Match` → `304 Not Modified`）。
3. `/internal/store-official/...` 与 `/api/...`：命中第 1 条规则 → `$sage_cache_control` 为空串 `""`，由内部 `location` 或 Django 显式下发 `Cache-Control: private, no-store`。
4. 存量门禁断言兼容性：
   - `/index.html` → `no-cache` + `gzip` + `ETag 304`（`docker-audit.py:732-739` 通过）；
   - `/assets/earth-texture.webp?v=<12hex>` → `public, max-age=31536000, immutable`（`docker-audit.py:740-743` 通过）；
   - `/assets/og/sage-share.jpg` → `public, max-age=86400`（`docker-audit.py:744-745` 通过）；
   - `/robots.txt` → `no-cache`（`docker-audit.py:746` 通过）；
   - 字面量子串 `'json))$" "no-cache"'` 在末行原封不动保留（`deployment-artifact-audit.py:46` 通过）。

### 2.2 `/store/` 静态路由与 `/internal/store-official/` Basic Auth 二道门规则

> [!WARNING]
> **Nginx `add_header` 继承陷阱防护**：在 Nginx 中，只要子 `location` 块内声明了哪怕一条 `add_header`，父 `server` 块（`docker-nginx.conf:77-81`）的全部 `add_header` 均会被整体丢弃！因此新增的 `/store/` 与 `/internal/store-official/` `location` 块**必须完整显式重复 `server` 级的全部安全响应头**。

在 `drafts/restricted-deploy/docker-nginx.conf` 的 `server_name sagegogo.com;` 块中：

```nginx
        # 1. 内部官方供给评审台 API 二道门（对齐 /sales/，前置 Basic Auth + 反代 Django is_staff）
        location ^~ /api/store/internal/official/ {
            auth_basic "Sage internal";
            auth_basic_user_file /run/secrets/preview_htpasswd;
            gzip off;
            proxy_pass http://app:8000;
        }

        # 2. 内部官方供给评审台静态前端二道门（物理位于 /srv/sage/dist/internal/store-official/）
        location = /internal/store-official {
            absolute_redirect off;
            return 308 /internal/store-official/;
        }
        location ^~ /internal/store-official/ {
            auth_basic "Sage internal";
            auth_basic_user_file /run/secrets/preview_htpasswd;
            gzip off;
            add_header X-Content-Type-Options nosniff always;
            add_header X-Frame-Options DENY always;
            add_header Referrer-Policy no-referrer always;
            add_header Strict-Transport-Security 'max-age=31536000' always;
            add_header Cache-Control "private, no-store" always;
            add_header X-Robots-Tag "noindex, nofollow, noarchive" always;
            try_files $uri $uri/ =404;
        }

        # 3. 公开 Sage Store 静态导出子树 (/srv/sage/dist/store/)
        location = /store {
            absolute_redirect off;
            return 308 /store/;
        }
        location ^~ /store/ {
            add_header X-Content-Type-Options nosniff always;
            add_header X-Frame-Options DENY always;
            add_header Referrer-Policy no-referrer always;
            add_header Strict-Transport-Security 'max-age=31536000' always;
            add_header Cache-Control $sage_cache_control;
            add_header X-Robots-Tag "noindex, nofollow, noarchive" always;
            try_files $uri $uri/ =404;
        }
```

- **`try_files` 静态导出行为说明**：因 `web-store/next.config.ts` 锁定 `trailingSlash: true`，编译产物为 `/srv/sage/dist/store/gap/index.html` 等标准目录结构；访问 `/store/gap/` 时由 `$uri/` + `index index.html` 直接命中返回 `200`，访问不存在的路径（如 `/store/nonexistent/`）确定性返回 `404`（不误吞为 SPA 200 fallback，防止软 404 污染监控）。

### 2.3 宿主机边缘网关 `nginx-sagegogo.conf` 零改动确认

`drafts/restricted-deploy/prod-20261107/nginx-sagegogo.conf:104-173` 中 `server_name store.sagegogo.com;` 的全部规则**保持 0 行改动**：
- `/mcp/v1`、`/oauth/device`、`/oauth/token`、`/install/market.md` 4 个机器端点继续改写 `proxy_set_header Host sagegogo.com;` 反代至容器网关；
- 其余任何访问 `https://store.sagegogo.com/...` 的流量继续命中 `return 301 https://sagegogo.com$request_uri;`，自动无损落入主站同源 `/store/...` 或桥接页；
- `tests/deployment-artifact-audit.py:35-43` 全部 5 条宿主机网关静态断言 100% 原样通过。

---

## 3. 新旧壳层与后端回调 URL 双轨平滑切流表

### 3.1 存量旧 Store 静态文件清单核实（共 12 个源 HTML → 24 个中英构建 HTML）

经对 `src/pages/store*` 与 `pages/store*` 实盘清点，存量旧 Store 静态页面由 **12 个中文源模板**（经 `build.py` `build_localized_pages` 生成对应 `-en.html`，共 **24 个 HTML 文件**）组成：
- 目录页（1 对）：`store.html` / `store-en.html`
- 8 条工作流详情页（8 对）：`store-content-review(-en).html`、`store-storyboard(-en).html`、`store-data-collect(-en).html`、`store-ad-diagnosis(-en).html`、`store-viral-remake(-en).html`、`store-user-sentiment-analysis(-en).html`、`store-voc-opportunity-insight(-en).html`、`store-voc-nps-estimation(-en).html`
- 3 个交互功能页（3 对）：`store-run(-en).html`、`store-device(-en).html`、`store-confirm(-en).html`
*(注：连同 4 个源 `.js`/`store.css`/`store-run.css`/`store-keys.css`，源码目录 `src/pages/store*` 共 18 个文件，其中 HTML 页面在双语展开前为 12 个源页、包含子模块视图总计覆盖全部旧入口。)*

### 3.2 M1/M2 双轨共存期 vs M3 正式切流期精确处理矩阵

| 耦合位置（精确文件与行号） | M1～M2（双轨共存期）行为 | M3（正式切流期）精确改造契约 |
| :--- | :--- | :--- |
| **`src/pages/site-shell.js:175-186`**<br>全站顶部导航「产品 → Sage Store」切换器 | 保持 `href="${pageURL('store')}"`（即 `/pages/store(-en).html`），线上访客默认仍走旧页，新 `/store/` 同源并行可测。 | 将第 182 行 `storeItem` 的 `href` 改为 `en ? '/store/en/' : '/store/'`；同时 `web-store` 顶栏内置完全同构的产品切换下拉框跳回 `/`（或 `/index-en.html`）。 |
| **`src/pages/profile.html:12`**<br>**`src/pages/profile.js:44, 78, 781-782`**<br>**`src/pages/billing.js:759, 1147`**<br>账户中心 `#api-keys` / `#runs` / `#review` / `#usage` | **100% 原地保留不删改**，确保 `store-keys-ui.cjs`、`account-ui-audit.cjs`、`billing-audit.cjs` 零影响。 | **原地功能继续保留 + 双向深链互通**：<br>① `profile.js:71` `storeHead()` 右上角增加「在 Sage Store 控制台打开 → `/store/(en/)console/{keys,runs,review}/`」按钮；<br>② `profile.js:78` `runLink()` 跳往 `/store/(en/)run/?run=<run_id>(&appeal=1)`；<br>③ `/store/console/*` 的「企业管理 / 我的账单 / 通知开关」精确回链 `/pages/profile(-en).html#organization|#notifications` 与 `/pages/billing(-en).html#credits`。 |
| **旧 `/pages/store*.html`（12 源 → 24 双语 HTML）** | 原样编译输出至 `dist/pages/store*.html`，`tests/store-ui.cjs` 原样运行。 | 替换为**轻量同源无损跳转桥 HTML**（保留 `<meta name="robots" content="noindex,nofollow">`、法定 ICP 页脚与零内部源名以兼容静态文件扫描）：<br>通过内联同源脚本执行 `window.location.replace(TARGET_PATH + window.location.search + window.location.hash)`（同时保留浏览器端 `#hash` 与 `?query`，弥补服务端 301 丢失 `#hash` 的缺陷）：<br>• `store(-en).html` → `/store/(en/)`<br>• `store-<slug>(-en).html` → `/store/(en/)detail/<slug>/`<br>• `store-run(-en).html` → `/store/(en/)run/`<br>• `store-device(-en).html` → `/store/(en/)device/`<br>• `store-confirm(-en).html` → `/store/(en/)confirm/` |
| **`backend/store_keys.py:663-666`**<br>OAuth 设备码 `verification_uri` & `verification_uri_complete` | 保持 `site() + '/pages/store-device.html'` | 更新为 `page = site() + '/store/device/'`（`verification_uri_complete = page + '?code=' + format_code(code)`）；已印在旧 CLI 终端里的 `/pages/store-device.html?code=...` 通过上述同源跳转桥无损带参进入 `/store/device/?code=...`，**永不 404**。 |
| **`backend/store_runs.py:447-449`**<br>MCP 超额报价网页确认 `confirm_url` | 保持 `site() + '/pages/store-confirm(-en).html?quote=' + quote.code` | 更新为 `site() + ('/store/en/confirm/?quote=' if lang == 'en' else '/store/confirm/?quote=') + quote.code`；旧链接经跳转桥 100% 保留 `?quote=QXXXXX`。 |
| **`backend/store.py:203`**<br>上架通知邮件 `detail_url` | 保持 `_site_url() + '/pages/store-' + workflow.slug + '.html'` | 更新为 `_site_url() + f'/store/detail/{workflow.slug}/'`；历史已发邮件中的旧链接经跳转桥直达对应新详情页。 |
| **`backend/store_mcp.py:134-140`**<br>MCP `sage_search / sage_describe` 返回的 `detail_url` 与 `keys_url` | 保持 `/pages/store-<slug>(-en).html` 与 `/pages/profile(-en).html#api-keys` | `_page(slug, lang)` 更新为 `site() + ('/store/en/detail/' if lang == 'en' else '/store/detail/') + slug + '/'`；`_keys_page(lang)` 更新为 `site() + ('/store/en/console/keys/' if lang == 'en' else '/store/console/keys/')`。 |

---

## 4. 自动化门禁兼容性清单与新增 CI 断路器规格

### 4.1 存量 6 大自动化门禁 100% 兼容核对表

| 存量门禁脚本 | 核心断言内容 | 重构兼容保证机制 |
| :--- | :--- | :--- |
| `backend/store_tests.py`（及 `store_key_tests.py`、`store_run_tests.py`、`store_sentiment_tests.py`、`store_v13_executors_tests.py`、`desktop_store_tests.py`） | 既有 20 个 `Store*` 模型约束、8 条工作流状态切换、`PRICE_PLACEHOLDER` 阻断上架、设备码 RFC 8628、报价/预占/结算/72h 申诉、MCP 11 工具契约 | `0024` 仅新增独立扩展表，不改既有 20 表结构与既有 `/api/store/*` 响应键；M3 更新回调 URL 时同步在单测断言支持 `/store/...` 标准前缀。 |
| `tests/store-ui.cjs` | `dist/pages/store*.html` 无 `SV-Agent`/`AD Agent`/`<h2>来源</h2>`、具备 `noindex,nofollow`、`sitemap.xml` 无 `store` | M1/M2 旧页原样通过；M3 旧页转为含 `noindex,nofollow` 与洁净文案的跳转桥，并新增 `tests/store-v2-ui.cjs` 覆盖 `/store/*` 全支柱 Playwright 交互。 |
| `tests/release-audit.cjs` | 官网首页 `<600KB`、20 个共享二级页 320px～1920px 零横向溢出、键盘焦点陷阱、咨询表单防泄漏、`粤ICP备2026173751号` | 官网 `index(-en).html` 与共享二级页 DOM 结构零破坏；`site-shell.js` 产品切换器仅变更 `href` 目标 URL，焦点顺序不变。 |
| `tests/docker-audit.py` | 运行态严格 `{'app', 'web', 'db'}` 三容器、UID `10001/101/999`、只读 rootfs、`sage_runtime` 无 DDL 权限、HTML `no-cache` + gzip + ETag `304`、`?v=` 资源 `immutable`、`/sales/` `401` | `node:22-alpine` 仅存在于编译期 `store-build`；`$sage_cache_control` 保持全部既有 URL 命中结果不变；所有新表由 `sage_migrate` 在 `migrate` 一次性容器内创建。 |
| `tests/deployment-artifact-audit.py` | 离线归档脚本、`nginx-sagegogo.conf` 计数断言、`docker-nginx.conf` 包含 `'json))$" "no-cache"'` 及 `/releases` 规则 | `nginx-sagegogo.conf` 零改动；`docker-nginx.conf` 精确保留 `'json))$" "no-cache"'` 字面量与全部 `/releases` 行。 |
| `tests/gateway-redirect-audit.py` | HTTP→HTTPS 301、`www`→裸域 301、未知 Host/SNI `444` 拒绝、`/sales`→`/sales/` `308` 不暴露内部端口 | 新增 `location = /store` 与 `location = /internal/store-official` 同样强制显式 `absolute_redirect off; return 308 ...;`。 |

---

### 4.2 新增 `tests/store-v2-contract-audit.py` 六项静态与契约断路器规格

新建零外部依赖的 Python 3.12 标准库审计脚本 `tests/store-v2-contract-audit.py`，在本地发布构建与 CI Pipeline 中作为**强制阻断门（任一检查失败即输出命中文件/行号并以 `Exit 1` 终止）**：

| 断路器编号与名称 | 扫描目标范围 | 精确正则 / 判定逻辑 | 失败错误码 |
| :--- | :--- | :--- | :--- |
| **Gate ① · CSS/JSX/SVG 零渐变扫描** | `web-store/src/**/*.{ts,tsx,css,svg}`、`web-store/src-internal/**/*.{ts,tsx,css,svg}` 及编译产物 `dist/store/**/*.css`、`dist/internal/store-official/**/*.css` | 禁用正则：`(?i)\b(?:linear-gradient|radial-gradient|conic-gradient|repeating-linear-gradient|repeating-radial-gradient)\s*\(\|\bbg-(?:gradient-to|linear|radial)-[a-z0-9-]+\b\|<(?:linearGradient\|radialGradient)\b` → **命中数必须等于 `0`**。 | `GATE_1_GRADIENT_FORBIDDEN` |
| **Gate ② · Clean-Room 禁词扫描** | `backend/**/*.py`、`web-store/**/*.{ts,tsx,mjs,json}`、`src/**/*.{js,html,css}`、`tests/**/*.{py,cjs}`（仅豁免 `docs/store-refactor/` 架构文档与本审计脚本内以字符拼接构造的模式常量） | 禁用正则：`(?i)(?:\bBOS\b\|BOS_\|_BOS\b\|SRC[-_]?015\b)` → **命中数必须等于 `0`**。 | `GATE_2_CLEAN_ROOM_VIOLATION` |
| **Gate ③ · 公开构建产物零 `store-official` 与零 `BlueprintInspector` 泄漏扫描** | `dist/store/**/*.{html,js,css,txt,json}` 及 `web-store/src/**/*` | 禁用子串/正则：`(?i)(?:store-official\|/internal/store-official\|/api/store/internal/official\|BlueprintInspector\|data-blueprint-inspector)` → **在公开目录命中数必须等于 `0`**。 | `GATE_3_INTERNAL_SURFACE_LEAK` |
| **Gate ④ · 卖家默认 API 与公开 DOM 零内部研发编码扫描** | ① 静态扫描 `dist/store/**/*.{html,txt,json}`；<br>② 动态调用 Django `Client().get('/api/store/v1/catalog')`、`/api/store/v1/catalog/<slug>`、`/api/store/v1/gaps/registry`、`/api/store/workflows` 原始响应字节流 | 禁用正则：`\bST-[A-Z0-9-]+\b`、`\bD(?:0[1-9]\|10)(?:-[A-Z0-9-]+)?\b`、`\bSCN-[A-Z0-9-]+\b`、`\bBVS-[A-Z0-9-]+\b`、`\bK[0-8](?:-[A-Z0-9-]+)?\b`、`\bWP-[A-Z0-9-]+\b`、`(?i)\b(?:SV-Agent\|AD[\s_-]?Agent\|AD-Growth\|paper_to_skills\|cost_micros)\b` 及 JSON 键 `"trace_meta"` → **命中数必须等于 `0`**。 | `GATE_4_D04_05_SELLER_CODE_LEAK` |
| **Gate ⑤ · `D-64` 合成 Fixture 零真实 `B0...` ASIN 与合成标记核验** | `backend/fixtures/store_synthetic_v1.json`、`web-store/src/**/*fixture*`、`tests/**/*` | ① 解析 JSON 断言顶层 `synthetic === True`、`len(tenants) == 2`、`len(instances) == 3` 且所有子项 `synthetic === True`；<br>② 全文扫描 `(?i)\bB0[A-Z0-9]{8}\b` → **命中数必须等于 `0`**；<br>③ 校验所有邮箱均以 `.invalid` 或 `.test` 结尾。 | `GATE_5_SYNTHETIC_FIXTURE_TAINTED` |
| **Gate ⑥ · 全量 `/store/` HTML `noindex,nofollow` 与法定 ICP 备案号扫描** | `dist/store/**/*.html`（断言文件总数 `>= 52`）与 `dist/sitemap.xml` | ① 每张 `.html` 必须匹配 `<meta\s+name="robots"\s+content="noindex,\s*nofollow"\s*/?>`；<br>② 每张 `.html` 必须同时包含 `深圳市众妙之门科技有限公司` 与 `粤ICP备2026173751号`；<br>③ `dist/sitemap.xml` 中 `store` 出现次数必须等于 `0`。 | `GATE_6_SEO_OR_ICP_NONCOMPLIANT` |

### 4.3 全栈门禁统一执行流水线命令（供 Stage 3 工单验收直接引用）

```bash
# 1. 前端类型检查 + 公私物理隔离双构建
npm --prefix web-store run build

# 2. 整站发布产物归档（含官网 + /store/ + /internal/store-official/）
python3 build.py --release

# 3. V2 六大静态与序列化契约断路器审计
SAGE_ENV=test python3 tests/store-v2-contract-audit.py

# 4. 后端隔离数据库全量单测（存量 6 套 + 新增 store_v2_tests）
SAGE_ENV=test python3 manage.py test backend.store_tests backend.store_key_tests \
  backend.store_run_tests backend.store_sentiment_tests backend.store_v13_executors_tests \
  backend.desktop_store_tests backend.store_v2_tests

# 5. 部署离线工件与容器拓扑全量回归审计
python3 tests/deployment-artifact-audit.py
```
