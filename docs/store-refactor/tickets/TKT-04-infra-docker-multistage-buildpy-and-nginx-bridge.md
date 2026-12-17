# TKT-04：`Dockerfile` 多阶段构建、`build.py` 发布归档与 `docker-nginx.conf` 同源网关规则

- **工单编号**: `TKT-04`
- **并行波次 / 泳道**: `Wave 3`（M2 并行波）· `Infra Lane`（可与 `TKT-07`、`TKT-08`、`TKT-09` 100% 并行）
- **规模**: `large`

---

## ① 目标与 Spec / ADR 锚点

1. 在 `Dockerfile` 中引入纯编译期阶段 `node:22-alpine AS store-build`（固定 sha256 digest，`--ignore-scripts`），将 `web-store/out` 与 `web-store/out-internal` 注入静态构建层，同时确保生产运行态严格保持 **`{'app', 'web', 'db'}` 三容器拓扑**、只读根文件系统且运行容器内零 `node/npm` 二进制。
2. 扩展 `build.py --release`，自动校验并将 `web-store` 公开/内部静态产物归档至 `dist/store/` 与 `dist/internal/store-official/`，强制执行发布前 `noindex,nofollow`、法定 ICP 页脚与零内部泄露校验。
3. 精确更新 `drafts/restricted-deploy/docker-nginx.conf`：为 `/store/_next/static/` 启用一年 `immutable` 长缓存、为 `/store/` HTML 启用 `no-cache` + ETag `304`（原样保留 `'json))$" "no-cache"'` 审计字面量）、为 `/internal/store-official/` 与 `/api/store/internal/official/` 开启网关 Basic Auth 二道门；**宿主机 `nginx-sagegogo.conf` 保持零改动**。
- **权威锚点**: [SPEC-04 §1, §2, §4.1](../specs/SPEC-04-BUILD-GATEWAY-AND-AUDIT-GATES.md) · [ADR-001](../adr/ADR-001-nextjs-static-export-same-origin.md) · [ADR-002](../adr/ADR-002-public-vs-internal-route-isolation.md)

---

## ② 前置依赖（DAG Prerequisites）

```text
PREREQUISITES: TKT-03
```

---

## ③ 独占写入白名单与禁碰红线

### 独占写入文件白名单（Exclusive File Write Scope）
- `Dockerfile`
- `.dockerignore`（放行 `web-store/` 源码，排除 `web-store/node_modules`、`web-store/.next`、`web-store/out*`）
- `build.py`（仅扩展 `--release` 阶段末尾的 `sync_web_store_export(output)` 与静态树合规断言）
- `drafts/restricted-deploy/docker-nginx.conf`

### 禁碰红线（No-Touch Redlines）
- **严禁**修改 `drafts/restricted-deploy/prod-20261107/nginx-sagegogo.conf`、`drafts/restricted-deploy/compose*.yaml`、`drafts/restricted-deploy/prod-20261107/package-deployment.sh`。
- **严禁**修改 `build.py` 中的 `INDEXED_PAGES`、`write_search_files()` 或官网模板构建逻辑。
- **严禁**触碰 `backend/**`、`web-store/**`、`src/**`、`pages/**`、`tests/**`。

---

## ④ 核心实现契约

1. **`Dockerfile` 四阶段编译 / 三容器运行契约**：
   - 严格按 `SPEC-04 §1.1` 增设 `Stage 0: store-build`（`node:22-alpine@sha256:...`），执行 `npm ci --ignore-scripts --no-audit --no-fund && npm run build`。
   - `Stage 1: build` 通过 `COPY --from=store-build` 获取 `/app/web-store/out` 与 `/app/web-store/out-internal`，执行 `python build.py --release` 统一产出 `/app/dist`。
   - `Stage 2: app`（UID `10001:10001`）与 `Stage 3: web`（UID `101:101`）基础镜像、挂载卷、端口（`8443`/`8444`）、网络隔离与启动入口保持 **100% 不变**。
2. **`docker-nginx.conf` 缓存与安全头防丢弃硬契约**：
   - `$sage_cache_control` 精确采用 `SPEC-04 §2.1` 5 行映射：
     - `"~^[a-z]+:/(api|sales|health|static|internal)/" "";`
     - `"~^[a-z]+:/store/_next/static/.+\.(css|js|woff2?|webp|png|jpe?g|svg|ico)$" "public, max-age=31536000, immutable";`
     - 末行 `"~^[a-z]+:(/|/store/(?:.+/)?|.+\.(html|css|js|txt|xml|json))$" "no-cache";`（**尾部必须保留 `json))$" "no-cache"` 以通过 `tests/deployment-artifact-audit.py:46`**）。
   - **防止 Nginx `add_header` / `proxy_set_header` 继承丢失**：
     - `location ^~ /store/` 与 `location ^~ /internal/store-official/` 内必须完整重复 `X-Content-Type-Options nosniff`、`X-Frame-Options DENY`、`Referrer-Policy no-referrer`、`Strict-Transport-Security 'max-age=31536000'`、`Cache-Control` 及 `X-Robots-Tag "noindex, nofollow, noarchive"` 六条 `always` 响应头；
     - `location ^~ /api/store/internal/official/` 内**不写局部 `proxy_set_header`**（直接继承 `server` 级完整头集，确保 `Host` 头透传且 `Authorization` 被剥离，Basic Auth 在网关校验完毕后由 Django Session 二次校验 `is_staff`，规避 `DisallowedHost 400` 历史坑点）。
   - `location = /store` 与 `location = /internal/store-official` 必须声明 `absolute_redirect off; return 308 .../;`，防止暴露容器内部 `8443/8444` 端口。

---

## ⑤ Stitch Node ID 索引

- `N/A`（基础设施、多阶段容器构建与网关交付工单，承载全部 70 张 `2.x` Store 屏幕的同源静态托管与内部评审台边缘隔离）。

---

## ⑥ 自动化测试命令与必测负例断言（DoD）

```bash
# 1. 本地全量构建与 dist/store + dist/internal/store-official 归档校验
npm --prefix web-store run build
python3 build.py --release

# 2. 离线部署工件与网关配置静态回归审计（校验 nginx-sagegogo.conf 零漂移与 docker-nginx.conf 字面量）
python3 tests/deployment-artifact-audit.py

# 3. 完整 Docker 三容器拓扑、只读沙盒、TLS、缓存头与网关日志隐私审计
python3 tests/docker-audit.py

# 4. 网关重定向与未知 Host/SNI 拒绝专项审计（基于刚构建的本地 web 镜像）
WEB_IMG="$(docker build --target web -q .)"
python3 tests/gateway-redirect-audit.py "$WEB_IMG"

# 5. Kander 交付自检与秘密扫描
kander check delivery --base "$BASE_SHA" --json
```

### 必测负例断言
- [ ] **三容器与无 Node 运行时断言**：`docker-audit.py` 中 `set(running) == {'app', 'web', 'db'}` 通过；在运行中的 `app` 与 `web` 容器内执行 `which node` 返回非零（无 Node 二进制）。
- [ ] **内部评审路径未授权 `401` 拦截负例**：不带 Basic Auth 或带错误口令请求 `https://sagegogo.com/internal/store-official/` 与 `/api/store/internal/official/reviews`，容器 Nginx 直接返回 `401 Unauthorized`（`WWW-Authenticate: Basic`）。
- [ ] **缓存头与安全头不丢失断言**：请求 `/store/` 返回 `200`、`Cache-Control: no-cache`、非空 `ETag`、`Strict-Transport-Security`、`X-Frame-Options: DENY`、`X-Robots-Tag: noindex, nofollow, noarchive`；携带该 `ETag` 发送 `If-None-Match` 返回 `304`；请求 `/store/_next/static/css/*.css` 返回 `Cache-Control: public, max-age=31536000, immutable`。
- [ ] **端口零泄漏重定向负例**：请求 `https://sagegogo.com/store`（无尾斜杠）返回 `308` 且 `Location: /store/`（不含 `:8443` 或 `:8444`）。

---

## ⑦ 确定性回滚命令（Rollback）

```bash
git revert --no-edit <TKT-04-merge-commit-sha>
python3 build.py --release
```
