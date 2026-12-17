# TKT-01：后端可逆增量迁移、Clean-Room 六维 `OperatingScope` 与 `D-64` 合成夹具基座

- **工单编号**: `TKT-01`
- **并行波次 / 泳道**: `Wave 1`（M1 基座波）· `Backend Lane`（可与 `TKT-02` 100% 并行）
- **规模**: `large`

---

## ① 目标与 Spec / ADR 锚点

1. 落地 `backend` 增量迁移 `0024_store_v2_catalog_gaps_access.py`（新增 6 个持久化模型），零修改既有 20 个 `Store*` 模型任何列与约束。
2. 落地 `desktop_governance` 增量迁移 `0002_ud04_capability_ledger.py`（新增 `UD-04` 三个 Append-Only 控制面账本模型，含 ORM 防改锁与带数据库方言守卫、完整 `reverse_sql` 的 PostgreSQL 防篡改触发器），**强制通过双向往返迁移测试**。
3. 原生 Clean-Room 实现 `WP-D01-06` 六维经营范围模块 `backend/store_operating_scope.py`（零 `BOS / SRC-015` 依赖）。
4. 落地 `D-64` 标准合成测试夹具 `backend/fixtures/store_synthetic_v1.json`、管理命令与测试种子辅助工具，并一次性预挂载惰性子路由入口 `backend/store_v2_router.py` 以彻底消除后续并行工单的 `urls.py` 写冲突。
- **权威锚点**: [SPEC-01 §1, §2, §5](../specs/SPEC-01-BACKEND-CATALOG-GAPS-AND-FIXTURES.md) · [SPEC-02 §1](../specs/SPEC-02-BACKEND-TRIAL-ACCESS-AND-OFFICIAL.md) · [ADR-003](../adr/ADR-003-legacy-workflows-and-shell-coexistence.md) · [ADR-005](../adr/ADR-005-clean-room-operating-scope-and-entity-ledger-boundary.md) · [ADR-006](../adr/ADR-006-access-plan-claim-check-and-host-receipt.md)

---

## ② 前置依赖（DAG Prerequisites）

- `PREREQUISITES: N/A`（Wave 1 根工单，直接基于主线集成分支启动）。

---

## ③ 独占写入白名单与禁碰红线

### 独占写入文件白名单（Exclusive File Write Scope）
- `backend/models.py`（仅在文件末尾 `StoreAppealMaterial` 之后追加 6 个新模型）
- `backend/migrations/0024_store_v2_catalog_gaps_access.py`（新建）
- `backend/desktop_governance/models.py`（仅在末尾追加 `ImmutableGovernanceModel` 与 3 个 `UD-04` 模型）
- `backend/desktop_governance/migrations/0002_ud04_capability_ledger.py`（新建）
- `backend/store_operating_scope.py`（新建）
- `backend/store_v2_router.py`（新建惰性路由总入口）
- `backend/urls.py`（仅新增 `/api/store/v1/<path:subpath>` 与 `/api/store/internal/official/<path:subpath>` 两条挂载）
- `backend/fixtures/store_synthetic_v1.json`（新建）
- `backend/management/commands/load_store_synthetic_fixtures.py`（新建）
- `backend/store_v2_test_utils.py`（新建）
- `backend/store_v2_foundation_tests.py`（新建）

### 禁碰红线（No-Touch Redlines）
- **严禁**修改 `backend/migrations/0001`～`0023`、`backend/desktop_governance/migrations/0001_initial.py`、`backend/commerce/**`。
- **严禁**修改 `backend/models.py` 中既有 20 个 `Store*` 模型（行 `561-921`）的任何字段、默认值或 `Meta.constraints`。
- **严禁**触碰 `web-store/**`、`src/**`、`pages/**`、`Dockerfile`、`build.py`、`drafts/**`。

---

## ④ 核心实现契约

1. **`0024_store_v2_catalog_gaps_access.py`（6 模型完整落库）**：
   - 严格按 `SPEC-01 §1.2` 与 `SPEC-02 §1` 字段级 DDL 创建：`StoreGapFeedback`、`StoreAccessPlan`、`StoreAccessReceipt`、`StoreRunMatterBinding`、`StoreLifecycleExitTicket`、`StoreOfficialReviewRecord`。
   - 完整落地全部数据库级 `UniqueConstraint` 与 `CheckConstraint`（包括 `store_gap_route_unsupplied_only`、`store_gap_no_enterprise_data`、`store_gap_not_undertaken_requires_reason`、`store_matter_no_rerun`、`store_matter_zero_extra_charge`、`store_official_sod_submit_verify`、`store_official_sod_decide_distinct`）。
2. **`desktop_governance/migrations/0002_ud04_capability_ledger.py`（可逆 Append-Only 账本与方言守卫）**：
   - 按 `SPEC-01 §1.3` 创建 `DutySlotEvent`、`CapabilityCandidateRecord`、`CompetencyEvidenceRecord`，ORM 层统一继承 `ImmutableGovernanceModel`（拦截 `.update()` / `.delete()` / `.bulk_update()` 及非新建 `save()`，抛出 `ValueError('IMMUTABLE_GOVERNANCE_LEDGER')`）。
   - **数据库触发器可逆与多驱动兼容硬契约**：通过 `migrations.RunPython(create_pg_triggers, drop_pg_triggers)` 实现：
     - `if schema_editor.connection.vendor != 'postgresql': return`（保证本地 `SAGE_ENV=test` 默认 SQLite 模式零语法报错，同时在隔离 PostgreSQL 与 `docker-audit.py` 容器 PG 下创建 `desktop_gov_immutable_guard()` 函数及三张表的 `BEFORE UPDATE OR DELETE` 触发器）；
     - `drop_pg_triggers`（反向迁移函数）必须按顺序执行 `DROP TRIGGER IF EXISTS ... ON ...` 与 `DROP FUNCTION IF EXISTS desktop_gov_immutable_guard()`，确保回退至 `0001_initial` 后再次正向迁移至 `0002` 零残留冲突。
3. **`backend/store_operating_scope.py`（`WP-D01-06` Clean-Room 校验器）**：
   - 仅使用 Python 3.12 标准库，严格实现 `SPEC-01 §2` 定义的 `OperatingScope` / `ScopePeriod` 冻结数据类、`validate_operating_scope()`、`serialize_operating_scope()`、`canonical_scope_hash()`、`is_subscope()`、`diff_operating_scope()`。
4. **`backend/store_v2_router.py` 惰性分发器（消除并行工单 `urls.py` 冲突）**：
   - 在 `backend/urls.py` 的 `path('api/<path:path>', views.api)` **之前**插入：
     - `path('api/store/v1/<path:subpath>', store_v2_router.dispatch_v1)`
     - `path('api/store/internal/official/<path:subpath>', store_v2_router.dispatch_internal_official)`
   - `store_v2_router` 按前缀（`catalog*` → `store_v2_catalog_api`、`gaps/*` → `store_v2_gaps_api`、`trials/* | runs/*` → `store_v2_trial_remote_api`、`access-plans*` → `store_v2_access_api`、`governance/*` → `store_v2_governance_api`、内部评审 → `store_v2_official_api`）惰性导入对应模块；子模块尚未落盘时统一返回 `http.error(request, 'NOT_FOUND', 404)` 且带 `Cache-Control: no-store`。
5. **`D-64` 合成夹具（`backend/fixtures/store_synthetic_v1.json`）与加载器**：
   - 按 `SPEC-01 §5.2` 写入 2 个合成租户（`tenant_syn_01` 企业版、`tenant_syn_02` 个人版）与 3 个合成实例（`SYN0000101`、`syn-ad-acct-02`、`SYN0000103`），全量标注 `"synthetic": true`；`load_store_synthetic_fixtures` 在 `settings.ENVIRONMENT == 'production'` 下强制抛 `CommandError` 拒绝执行。

---

## ⑤ Stitch Node ID 索引

- `N/A`（后端数据模型与校验基座工单，直接支撑 `2.5.1`～`2.5.9` 全系列视图的数据契约）。

---

## ⑥ 自动化测试命令与必测负例断言（DoD）

```bash
# 1. 模型与迁移一致性检查（必须无未生成迁移、无部署级错误）
SAGE_ENV=test python3 manage.py makemigrations --check --dry-run
SAGE_ENV=test python3 manage.py check

# 2. 双向往返可逆迁移硬验证（0024->0023->0024 与 0002->0001->0002）
SAGE_ENV=test python3 manage.py migrate
SAGE_ENV=test python3 manage.py migrate backend 0023_store_v13_voc_workflows
SAGE_ENV=test python3 manage.py migrate backend 0024_store_v2_catalog_gaps_access
SAGE_ENV=test python3 manage.py migrate desktop_governance 0001_initial
SAGE_ENV=test python3 manage.py migrate desktop_governance 0002_ud04_capability_ledger

# 3. D-64 合成夹具静态纯净度与灌库幂等自检
SAGE_ENV=test python3 manage.py load_store_synthetic_fixtures --check-only
SAGE_ENV=test python3 manage.py load_store_synthetic_fixtures

# 4. 新增基座单测 + 存量 Store 全套件零回归验证
SAGE_ENV=test python3 manage.py test backend.store_v2_foundation_tests backend.store_tests \
  backend.store_key_tests backend.store_run_tests backend.desktop_store_tests

# 5. Kander 交付洁净度、单文件 <=1000 行与秘密/真实 ASIN 扫描
kander check delivery --base "$BASE_SHA" --json
```

### 必测负例断言（全部写入 `backend/store_v2_foundation_tests.py`）
- [ ] **往返迁移事务测试**：使用 `MigrationExecutor` 在测试中自动执行 `0024 -> 0023 -> 0024` 与 `0002 -> 0001 -> 0002`，断言表结构与触发器完整重建、零异常。
- [ ] **Append-Only 篡改拦截负例**：对 `DutySlotEvent`、`CapabilityCandidateRecord`、`CompetencyEvidenceRecord` 调用 `.update()`、`.delete()` 及二次 `.save()` 均抛出 `ValueError('IMMUTABLE_GOVERNANCE_LEDGER')`；在 PostgreSQL 连接下直跑 `UPDATE/DELETE` 原生 SQL 亦被触发器拒绝。
- [ ] **数据库约束负例**：`StoreGapFeedback(gap_route='unconnected')`、`attach_enterprise_data=True`、`registry_state='not_undertaken', boundary_reason=''` 触发 `IntegrityError`；`StoreOfficialReviewRecord` 同一 `user_id` 兼任提交与核验或签发触发 `IntegrityError`。
- [ ] **`OperatingScope` 负例**：传入未知第 7 维键、非法国家码 `"USA"`、逆序日期 `start_date > end_date`、`forbid_real_asin=True` 下传入 `"B08N5WRWNW"`、以及 `is_subscope()` 越权扩张均被确定性拦截。
- [ ] **`D-64` 生产保护负例**：`@override_settings(ENVIRONMENT='production')` 调用 `load_store_synthetic_fixtures` 必须抛出 `CommandError` 且数据库 0 写入。

---

## ⑦ 确定性回滚命令（Rollback）

```bash
# 先回退增量数据库表与触发器，再回退代码分支提交
SAGE_ENV=test python3 manage.py migrate backend 0023_store_v13_voc_workflows
SAGE_ENV=test python3 manage.py migrate desktop_governance 0001_initial
git revert --no-edit <TKT-01-merge-commit-sha>
```
