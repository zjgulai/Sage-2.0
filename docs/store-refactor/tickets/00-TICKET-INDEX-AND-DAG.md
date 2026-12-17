# Sage Store 重构全局原子工单索引与多 Agent 并行 DAG 调度总表

- **文档编号**: `STORE-REFACTOR-TICKETS-00-DAG`
- **阶段**: Stage 3（`to-tickets` · 多 Agent 零冲突并行施工调度基线）
- **上游规格**: [SPEC-01](../specs/SPEC-01-BACKEND-CATALOG-GAPS-AND-FIXTURES.md) · [SPEC-02](../specs/SPEC-02-BACKEND-TRIAL-ACCESS-AND-OFFICIAL.md) · [SPEC-03](../specs/SPEC-03-FRONTEND-WEB-STORE.md) · [SPEC-04](../specs/SPEC-04-BUILD-GATEWAY-AND-AUDIT-GATES.md) · `ADR-001`～`ADR-006`
- **Git 与看板基线**: 遵循 `KANDER-GIT-RULES.md`（`branch_mode: main-develop`，主线集成目标 `develop`，每张工单运行于独立 worktree `<repo-root>/worktrees/<task-name>/`，交付前必跑 `kander check delivery --base <BASE> --json` 与 `kander check overlap --source develop --json`）。

---

## 1. `TKT-01` ～ `TKT-12` 全局依赖拓扑图（DAG）

```mermaid
flowchart LR
  subgraph W1["Wave 1 · M1 基座双路并发"]
    T01["TKT-01 (Backend)\n0024 + gov.0002 可逆迁移\nClean-Room 6维范围 + D-64 夹具\nstore_v2_router 惰性总挂载"]
    T02["TKT-02 (Frontend)\nweb-store/ Next.js 15 脚手架\nHIG 双模零渐变 Token\n双语分域词典 + 同源幂等 Fetcher"]
  end

  subgraph W2["Wave 2 · 壳层与目录/评审三路并发"]
    T03["TKT-03 (Frontend)\n5支柱顶栏 + ⌘K + 52路由骨架\n44px吸底容器 + ICP页脚\nBlueprintInspector 编译剥离"]
    T05["TKT-05 (Backend-A)\n六类资产 Catalog API\nD04-05 物理剥离 + 7维门禁\n缺口三路守卫/脱敏/24h幂等"]
    T06["TKT-06 (Backend-B)\n/api/store/internal/official/*\nis_staff + 三权分离互斥锁\n五道准入硬门 + 三向终裁"]
  end

  subgraph W3["Wave 3 · 网关、发现/缺口 UI 与治理 API 四路并发"]
    T04["TKT-04 (Infra)\nDockerfile store-build 多阶段\nbuild.py 归档 + docker-nginx.conf\nBasic Auth 二道门 + 缓存规则"]
    T07["TKT-07 (Frontend-A)\nstore-discover + store-detail\n#M-204 胶囊 + CON-01 对比坞\nDeliverableAnatomy + 3阶路径"]
    T08["TKT-08 (Frontend-B)\nstore-gap 三路分流/一键脱敏\nUNKNOWN 回执核验\nsrc-internal 独立 basePath 构建"]
    T09["TKT-09 (Backend)\n合成沙盒 + D08-08 停跑释额分核\nAccessPlan 签名 + desktop_store 回执\n扩权拦截 + 6步退出/#WO-108共享锁"]
  end

  subgraph W4["Wave 4 · 试用/控制台与能力治理双路并发"]
    T10["TKT-10 (Frontend-A)\nstore-trial + store-remote\n运行/72h验收申诉 6步流\n设备码 7态 + 控制台全量合龙"]
    T11["TKT-11 (Frontend-B)\n我的能力 5子页治理中心\n7维修复条 + sage://唤起降级\n4维Diff转计划 + 6步退出接续人必填"]
  end

  subgraph W5["Wave 5 · M3 全栈切流与断路器收官"]
    T12["TKT-12 (Full-Stack & QA)\nsite-shell/profile/16张旧页保参桥\n后端回调 URL 切流\n6大CI断路器 + 全仓E2E 0失败0跳过"]
  end

  T01 --> T05 & T06 & T09
  T02 --> T03
  T03 --> T04 & T07 & T08
  T05 --> T07 & T08 & T09
  T06 --> T08 & T12
  T04 --> T10 & T11 & T12
  T07 --> T10 & T11
  T09 --> T10 & T11
  T08 --> T12
  T10 --> T12
  T11 --> T12
```

---

## 2. Backend / Frontend / Infra 三泳道并行派发时刻表

| 并行波次 | 里程碑 | Backend 泳道 | Frontend 泳道 | Infra / Full-Stack 泳道 | 同波次最大并发 Agent 数 | 同波次写文件交集 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Wave 1** | **M1** | `TKT-01` | `TKT-02` | — | **2** | **`∅`（零交集）** |
| **Wave 2** | **M1→M2** | `TKT-05` ∥ `TKT-06` | `TKT-03` | — | **3** | **`∅`（零交集）** |
| **Wave 3** | **M2** | `TKT-09` | `TKT-07` ∥ `TKT-08` | `TKT-04` | **4** | **`∅`（零交集）** |
| **Wave 4** | **M3** | — | `TKT-10` ∥ `TKT-11` | — | **2** | **`∅`（零交集）** |
| **Wave 5** | **M3 收官** | — | — | `TKT-12`（独占合龙） | **1** | **`∅`（单工单独占）** |

### 关键架构消冲设计（彻底消灭热点文件冲突）
1. **后端路由挂载唯一入口（`backend/urls.py`）**：仅由 **Wave 1 `TKT-01`** 修改一次，挂载惰性分发器 `backend/store_v2_router.py`（按子模块存在性动态委托 `store_v2_catalog_api`、`store_v2_gaps_api`、`store_v2_official_api`、`store_v2_trial_remote_api`、`store_v2_access_api`、`store_v2_governance_api`，未创建模块自动返回标准 `404 NOT_FOUND`）。Wave 2/3 的 `TKT-05`、`TKT-06`、`TKT-09` 各自只新建独立 `store_v2_*_api.py` 与独立测试文件，**绝不并发触碰 `backend/urls.py` 或 `backend/views.py`**。
2. **前端依赖与构建脚本唯一入口（`web-store/package.json`）**：仅由 **Wave 1 `TKT-02`** 创建并预置 `"build:public"` 与 `"build:internal"` 脚本及占位 `scripts/build-internal.mjs`；后续 `TKT-03`、`TKT-07`、`TKT-08`、`TKT-10`、`TKT-11` **严禁修改 `package.json`**。
3. **前端双语词典按业务域物理拆文件**：废除单一全局词典热点文件，由 `TKT-02`（`common.messages.ts`）、`TKT-03`（`shell.messages.ts`）、`TKT-07`（`discover.messages.ts`）、`TKT-08`（`gap.messages.ts`）、`TKT-10`（`execution.messages.ts`）、`TKT-11`（`governance.messages.ts`）各自独占独立词典模块。

---

## 3. 全仓文件唯一写入归属矩阵（Exclusive File Write Ownership Matrix）

| 序号 | 工单文件 | 所属波次 | 独占写入文件白名单（Exclusive File Write Scope） |
| :--- | :--- | :--- | :--- |
| **01** | [TKT-01](TKT-01-backend-migrations-cleanroom-scope-and-fixtures.md) | Wave 1 | `backend/models.py`, `backend/migrations/0024_store_v2_catalog_gaps_access.py`, `backend/desktop_governance/models.py`, `backend/desktop_governance/migrations/0002_ud04_capability_ledger.py`, `backend/store_operating_scope.py`, `backend/store_v2_router.py`, `backend/urls.py`, `backend/fixtures/store_synthetic_v1.json`, `backend/management/commands/load_store_synthetic_fixtures.py`, `backend/store_v2_test_utils.py`, `backend/store_v2_foundation_tests.py` |
| **02** | [TKT-02](TKT-02-frontend-scaffold-hig-tokens-and-i18n-core.md) | Wave 1 | `web-store/package.json`, `web-store/package-lock.json`, `web-store/next.config.ts`, `web-store/tsconfig.json`, `web-store/tsconfig.public.json`, `web-store/tailwind.config.ts`, `web-store/postcss.config.mjs`, `web-store/.gitignore`, `web-store/scripts/build-public.mjs`, `web-store/scripts/build-internal.mjs` *(初始占位)*, `web-store/src/styles/tokens.css`, `web-store/src/lib/{i18n,api-client,operating-scope,sanitization}.ts`, `web-store/src/locales/common.messages.ts`, `web-store/src/stores/useSessionAccountStore.ts`, `web-store/src/components/ui/**`, `web-store/src/app/layout.tsx` |
| **03** | [TKT-03](TKT-03-frontend-5pillar-shell-cmdk-and-route-skeletons.md) | Wave 2 | `web-store/src/components/shell/**`, `web-store/src/components/cmdk/**`, `web-store/src/locales/shell.messages.ts`, `web-store/src/stores/useShellUiStore.ts`, `web-store/src/app/(zh)/layout.tsx`, `web-store/src/app/en/layout.tsx`, 以及 `web-store/src/app/{(zh),en}/**` 共 52 个公开静态路由初始骨架 `page.tsx` / `(governance)/layout.tsx` |
| **04** | [TKT-04](TKT-04-infra-docker-multistage-buildpy-and-nginx-bridge.md) | Wave 3 | `Dockerfile`, `.dockerignore`, `build.py`, `drafts/restricted-deploy/docker-nginx.conf` |
| **05** | [TKT-05](TKT-05-backend-catalog-6classes-and-sanitized-gaps-api.md) | Wave 2 | `backend/store_catalog.py`, `backend/store_v2_registry.py`, `backend/store_v2_serializers.py`, `backend/store_v2_catalog_api.py`, `backend/store_v2_gaps_api.py`, `backend/store_v2_catalog_gaps_tests.py` |
| **06** | [TKT-06](TKT-06-backend-internal-store-official-review-api.md) | Wave 2 | `backend/store_v2_official_api.py`, `backend/store_v2_official_tests.py` |
| **07** | [TKT-07](TKT-07-frontend-store-discover-and-detail-pages.md) | Wave 3 | `web-store/src/app/{(zh),en}/page.tsx`, `web-store/src/app/{(zh),en}/detail/page.tsx`, `web-store/src/app/{(zh),en}/detail/[slug]/page.tsx`, `web-store/src/components/funnel/**`, `web-store/src/components/catalog/**`, `web-store/src/stores/{useSourcingFunnelStore,useCompareDockStore}.ts`, `web-store/src/locales/discover.messages.ts` |
| **08** | [TKT-08](TKT-08-frontend-store-gap-and-isolated-official-build.md) | Wave 3 | `web-store/src/app/{(zh),en}/gap/page.tsx`, `web-store/src/components/gap/**`, `web-store/src/stores/useGapFeedbackStore.ts`, `web-store/src/locales/gap.messages.ts`, `web-store/src-internal/**`, `web-store/scripts/build-internal.mjs` *(正式内部构建替换)* |
| **09** | [TKT-09](TKT-09-backend-trial-remote-accessplan-and-lifecycle-apis.md) | Wave 3 | `backend/store_v2_trial_remote_api.py`, `backend/store_v2_access_api.py`, `backend/store_v2_governance_api.py`, `backend/desktop_store.py`, `backend/store_v2_lifecycle_access_tests.py` |
| **10** | [TKT-10](TKT-10-frontend-trial-remote-runflow-device-and-console.md) | Wave 4 | `web-store/src/app/{(zh),en}/{trial,remote,run,confirm,device}/page.tsx`, `web-store/src/app/{(zh),en}/console/**`, `web-store/src/components/execution/**`, `web-store/src/components/console/**`, `web-store/src/stores/useExecutionRunStore.ts`, `web-store/src/locales/execution.messages.ts` |
| **11** | [TKT-11](TKT-11-frontend-my-capabilities-5subpages-governance.md) | Wave 4 | `web-store/src/app/{(zh),en}/(governance)/{owned,access,entitlements,version,exit}/page.tsx`, `web-store/src/components/access/**`, `web-store/src/components/governance/**`, `web-store/src/stores/{useAccessPairingStore,useLifecycleGovernanceStore}.ts`, `web-store/src/locales/governance.messages.ts` |
| **12** | [TKT-12](TKT-12-cutover-legacy-bridges-circuit-breakers-and-full-e2e.md) | Wave 5 | `src/pages/site-shell.js`, `src/pages/profile.js`, `src/pages/billing.js`, `src/pages/store*.{html,js}` *(16 个旧 Store HTML 跳转桥模板及配套脚本收敛)*, `backend/{store,store_keys,store_runs,store_mcp}.py` *(仅回调 URL 常量切流)*, `backend/{store_tests,store_key_tests,store_run_tests}.py` *(同步新回调 URL 断言)*, `tests/store-ui.cjs`, `tests/store-v2-ui.cjs`, `tests/store-v2-contract-audit.py` |

---

## 4. 全工单通用 Kander 交付与秘密扫描强制门禁（Universal DoD Addendum）

每张工单在提交 `review/` 或合入 `develop` 前，执行 Agent **必须**逐条跑通并在卡面 `IMPLEMENTATION` 记录输出、最终 Commit SHA 与测试计数：

1. **Kander 交付洁净度与单文件 1000 行上限门禁**：
   ```bash
   kander check delivery --base "$BASE_SHA" --json
   kander check overlap --source develop --json
   ```
   要求：`delivery` 返回 `"status": "pass"`（`git diff --check` 零冲突标记/尾随空白，新增或修改的非生成源码文件均 `<= 1000` 物理行）；`overlap` 对同波次兄弟分支返回 `"paths": []`。
2. **秘密、真实凭据与真实 ASIN 零泄漏扫描**：
   ```bash
   python3 -c "
   import re, subprocess, sys
   diff = subprocess.check_output(['git', 'diff', sys.argv[1] + '..HEAD'], text=True)
   added = '\n'.join(l[1:] for l in diff.splitlines() if l.startswith('+') and not l.startswith('+++'))
   pats = [
       ('SECRET_KEY_LITERAL', r'sk-sage-[0-9a-f]{4}-[a-z2-7]{32}'),
       ('CLOUD_AK', r'\b(?:AKIA|AKID)[0-9A-Za-z]{16,32}\b'),
       ('PRIVATE_KEY_PEM', r'-----BEGIN (?:RSA |EC |OPENSSH |PRIVATE )?KEY-----'),
       ('REAL_AMAZON_ASIN', r'\bB0[A-Z0-9]{8}\b'),
   ]
   hits = [(name, m.group(0)[:12]) for name, p in pats for m in re.finditer(p, added)]
   assert not hits, f'Secret/ASIN leak detected: {hits}'
   print('SECRET_AND_ASIN_SCAN_OK')
   " "$BASE_SHA"
   ```
3. **测试计数不变量**：所有测试汇报必须同时列出 `执行的精确命令` + `HEAD Commit Full SHA` + `通过数 (0 failed, 0 skipped)`，严禁使用 `--skip`、`@skip` 或放宽既有门禁断言。
