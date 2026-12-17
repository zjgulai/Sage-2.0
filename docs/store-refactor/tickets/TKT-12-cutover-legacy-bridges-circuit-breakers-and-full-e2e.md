# TKT-12：M3 全栈平滑切流、16 张旧页同源保参跳转桥、6 大 CI 断路器与全仓零跳过 E2E 收官

- **工单编号**: `TKT-12`
- **并行波次 / 泳道**: `Wave 5`（M3 收官合龙波）· `Full-Stack & QA Lane`（单工单独占合龙）
- **规模**: `large`

---

## ① 目标与 Spec / ADR 锚点

1. 完成官网静态壳层与后端回调 URL 正式切流：更新 `src/pages/site-shell.js` 产品切换器、`src/pages/profile.js` / `src/pages/billing.js` 双向互通入口，并将 **16 个旧 `/pages/store*.html` 源模板**（12 个标准旧页 + 4 个桌面工作流别名兼容页，经 `build.py` 编译为 32 个中英 HTML）收敛为**完整保留 `?query` 与 `#hash` 的轻量同源跳转桥**，同步切换后端 `verification_uri`、`confirm_url`、`detail_url`、`keys_url`，确保外部已配置的 CLI/MCP 客户端与历史邮件旧链接永不 404。
2. 新建 **`tests/store-v2-contract-audit.py`（6 大 CI 静态与契约断路器）** 与 **`tests/store-v2-ui.cjs`（Playwright 1280px/390px 中英全支柱 E2E 审计）**。
3. 跑通全仓 Django/PostgreSQL 单元与集成测试、全部 Playwright UI 审计、离线部署工件审计与 Docker 三容器安全审计，达成 **`0 failed, 0 skipped`** 终态签收。
- **权威锚点**: [SPEC-04 §3, §4](../specs/SPEC-04-BUILD-GATEWAY-AND-AUDIT-GATES.md) · [ADR-001](../adr/ADR-001-nextjs-static-export-same-origin.md) · [ADR-002](../adr/ADR-002-public-vs-internal-route-isolation.md) · [ADR-003 §2.3](../adr/ADR-003-legacy-workflows-and-shell-coexistence.md) · [ADR-004](../adr/ADR-004-stitch-hig-design-system-and-d04-05-isolation.md) · [ADR-005](../adr/ADR-005-clean-room-operating-scope-and-entity-ledger-boundary.md)

---

## ② 前置依赖（DAG Prerequisites）

```text
PREREQUISITES: TKT-04,TKT-06,TKT-08,TKT-10,TKT-11
```

---

## ③ 独占写入白名单与禁碰红线

### 独占写入文件白名单（Exclusive File Write Scope）
- `src/pages/site-shell.js`（更新第 `182` 行 `Sage Store` 入口为 `en ? '/store/en/' : '/store/'`）
- `src/pages/profile.js`、`src/pages/billing.js`（保留 `#api-keys`、`#runs`、`#review`、`#usage` 原地完整可用，顶部新增跳往 `/store/(en/)console/*` 快捷按钮，`runLink()` 指向 `/store/(en/)run/?run=...`）
- `src/pages/store*.html`（12 个既有源模板：`store`, `store-content-review`, `store-storyboard`, `store-data-collect`, `store-ad-diagnosis`, `store-viral-remake`, `store-user-sentiment-analysis`, `store-voc-opportunity-insight`, `store-voc-nps-estimation`, `store-run`, `store-device`, `store-confirm` + 4 个桌面兼容别名桥接模板：`store-industrial-content-audit`, `store-product-storyboard`, `store-external-data-collection`, `store-viral-video-replication` = **16 个旧 `/pages/store*.html` 同源保参跳转桥**）及 `build.py` `page_metadata` 中对应 4 个别名描述键登记
- `backend/store_keys.py`（`verification_uri` → `/store/device/`）、`backend/store_runs.py`（`confirm_url` → `/store/(en/)confirm/?quote=`）、`backend/store.py`（上架通知 `detail_url` → `/store/detail/<slug>/`）、`backend/store_mcp.py`（`_page` → `/store/(en/)detail/<slug>/`，`_keys_page` → `/store/(en/)console/keys/`）
- `backend/store_tests.py`、`backend/store_key_tests.py`、`backend/store_run_tests.py`（仅同步上述 4 处回调 URL 前缀断言，严禁删减任何既有测试用例）
- `tests/store-ui.cjs`（适配旧路径无损保参跳转至 `/store/*` 验证）
- `tests/store-v2-ui.cjs`（新建 V2 全支柱 Playwright 浏览器套件）
- `tests/store-v2-contract-audit.py`（新建 6 大 CI 静态与序列化契约断路器）

### 禁碰红线（No-Touch Redlines）
- **严禁**删除 `src/pages/profile.html` 中的 `#api-keys`、`#runs`、`#review` 侧栏锚点（必须保证 `tests/store-keys-ui.cjs` 与 `tests/account-ui-audit.cjs` 100% 绿灯）。
- **严禁**修改 `drafts/restricted-deploy/prod-20261107/nginx-sagegogo.conf`。
- **严禁**使用 `@unittest.skip`、`test.skip` 或删除任何失败断言来凑绿灯。

---

## ④ 核心实现契约

1. **16 个 `/pages/store*.html` 轻量同源保参跳转桥契约**：
   - 每张桥接 HTML 保留 `<meta name="robots" content="noindex,nofollow">`、`<footer>` 法定主体 ICP 备案行（由 `build.py` `add_legal_line` 自动注入）与无障碍静态兜底 `<a>` 链接，内联同源跳转脚本：
     ```javascript
     (() => {
       const en = document.documentElement.lang === 'en';
       const base = en ? '/store/en' : '/store';
       const target = base + TARGET_SUBPATH + window.location.search + window.location.hash;
       window.location.replace(target);
     })();
     ```
   - 确保 `/pages/store-device.html?code=BCDF-2345` → `/store/device/?code=BCDF-2345`、`/pages/store-confirm-en.html?quote=Q23456` → `/store/en/confirm/?quote=Q23456`、`/pages/store-run.html?run=R23456789A&appeal=1#unit-2` → `/store/run/?run=R23456789A&appeal=1#unit-2` **100% 零参数丢失**。
2. **`tests/store-v2-contract-audit.py` 六大 CI 静态与动态契约断路器（任一命中即 `Exit 1`）**：
   - **Gate ① 零渐变扫描**：扫描 `web-store/` 全源码与 `dist/store/**/*.css`、`dist/internal/**/*.css`，断言 `linear-gradient`、`radial-gradient`、`conic-gradient`、`bg-gradient-to-*`、`<linearGradient`、`<radialGradient` 命中数为 `0`。
   - **Gate ② Clean-Room 禁词扫描**：扫描 `backend/`、`web-store/`、`src/`、`tests/`（仅排除 `docs/store-refactor/` 与审计脚本自身拼接模式），断言 `\bBOS\b | BOS_ | _BOS\b | SRC[-_]?015\b`（不区分大小写）命中数为 `0`。
   - **Gate ③ 公开产物零内部面泄漏扫描**：扫描 `dist/store/**/*`，断言 `store-official`、`/internal/store-official`、`/api/store/internal/official`、`BlueprintInspector` 命中数为 `0`。
   - **Gate ④ 卖家默认 API 与公开 DOM 零内部研发编码扫描**：对 `dist/store/**/*` 及 Django `Client()` 请求 `/api/store/v1/catalog*`、`/api/store/v1/gaps/registry`、`/api/store/workflows` 原始字节流扫描 `ST-* / D01-D10 / SCN-* / BVS-* / K0-K8 / WP-* / SV-Agent / AD Agent / AD-Growth / paper_to_skills / cost_micros / "trace_meta"`，断言命中数为 `0`。
   - **Gate ⑤ `D-64` 合成夹具纯净度扫描**：校验 `backend/fixtures/store_synthetic_v1.json` 含 2 合成租户 + 3 合成实例且全量 `"synthetic": true`，全仓夹具与测试文件零 `(?i)\bB0[A-Z0-9]{8}\b` 真实 ASIN 命中。
   - **Gate ⑥ 全量 `/store/` HTML `noindex,nofollow` 与法定 ICP 扫描**：断言 `dist/store/**/*.html`（`>= 52` 张）100% 含 `noindex`、`nofollow`、`深圳市众妙之门科技有限公司`、`粤ICP备2026173751号`，且 `dist/sitemap.xml` 中 `store` 出现次数为 `0`。

---

## ⑤ Stitch Node ID 索引

- 全量覆盖核验：Stitch 项目 `projects/15574316014728000822` **全部 92 屏**（`1.x` 官网 22 屏回归无损 + `2.x` Store 70 屏 1280px/390px 中英全链路 E2E 闭环）+ Design System `node_9272404092578935415`。

---

## ⑥ 自动化测试命令与必测负例断言（DoD · 全仓 0 失败 0 跳过总门禁）

```bash
# 1. 前端双目标编译 + 全站构建发布归档
npm --prefix web-store run build
python3 build.py --release

# 2. 六大 CI 静态与序列化契约断路器审计（必须 6/6 全绿）
SAGE_ENV=test python3 tests/store-v2-contract-audit.py

# 3. 后端全量 Django 单元与集成测试（断言 0 failed, 0 skipped）
SAGE_ENV=test python3 manage.py test backend

# 4. Playwright 浏览器全套回归与 V2 E2E 审计（启动本地静态/同源服务后执行）
python3 -m http.server 8896 --bind 127.0.0.1 --directory dist &
HTTP_PID=$!
trap "kill $HTTP_PID 2>/dev/null || true" EXIT
SAGE_URL=http://127.0.0.1:8896 node tests/release-audit.cjs
SAGE_URL=http://127.0.0.1:8896 node tests/release-audit.cjs --keyboard
SAGE_URL=http://127.0.0.1:8896 node tests/release-audit.cjs --consultations
node tests/store-ui.cjs
node tests/store-keys-ui.cjs
node tests/store-v2-ui.cjs

# 5. 部署离线工件、Docker 三容器安全沙盒与网关重定向终审
python3 tests/deployment-artifact-audit.py
python3 tests/docker-audit.py
WEB_IMG="$(docker build --target web -q .)"
python3 tests/gateway-redirect-audit.py "$WEB_IMG"

# 6. Kander 交付洁净度与秘密扫描
kander check delivery --base "$BASE_SHA" --json
```

### 必测负例断言
- [ ] **断路器自检负例**：为 `store-v2-contract-audit.py` 提供 `--self-test` 模式，向内存临时样本分别注入 `linear-gradient(...)`、Clean-Room 禁词、`store-official`、`ST-001`、真实格式 `B0` 测试码、缺失 ICP 的 HTML，断言 6 道断路器逐一精准捕获并返回各自错误码。
- [ ] **旧深链保参零 404 负例**：在 Playwright `store-v2-ui.cjs` 中逐一访问 16 对中英 `/pages/store*.html?code=BCDF-2345&quote=Q23456#anchor`，断言 100% 跳转至对应 `/store/(en/)...` 目标且 `location.search` 与 `location.hash` 分毫不差。
- [ ] **全套测试 0 跳过硬门槛**：解析 `manage.py test` 输出确认 `skipped=0`、`failures=0`、`errors=0`。

---

## ⑦ 确定性回滚命令（Rollback）

```bash
# 秒级切流回退：仅 revert TKT-12 即可将全站导航、回调 URL 与旧静态页恢复至 M2 双轨态，无需回滚数据库
git revert --no-edit <TKT-12-merge-commit-sha>
python3 build.py --release
```
