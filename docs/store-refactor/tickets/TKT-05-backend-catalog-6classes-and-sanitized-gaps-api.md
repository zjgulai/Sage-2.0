# TKT-05：后端六类资产 Catalog API、`D04-05` 零泄漏序列化门禁与脱敏缺口反馈 API

- **工单编号**: `TKT-05`
- **并行波次 / 泳道**: `Wave 2`（M1→M2 目录缺口波）· `Backend Sub-Lane A`（可与 `TKT-03`、`TKT-06` 100% 并行）
- **规模**: `large`

---

## ① 目标与 Spec / ADR 锚点

1. 实现 `GET /api/store/v1/catalog` 与 `GET /api/store/v1/catalog/<slug>`：完整覆盖 6 类基础资产（融合 8 条 `StoreWorkflow` 数据库实态 + 其余 5 类资产及显式缺口项）、组合层预览（`3+50` 专家职责模板 + 增长/新品/新市场 3 套整包）、L1～L4 图谱、三层版本号、`all/one/optional` 依赖树与工作区已有资产复用核对、`DeliverableAnatomy` 三态合成样本，以及双态门禁 + 7 维门禁灯（`mounted..available`）未过门修复三要素。
2. 落地 `backend/store_v2_serializers.py` **`D04-05` 零泄漏出站门禁**：卖家默认视角物理剥离 `trace_meta`，递归阻断 `ST-* / D01-D10 / SCN-* / BVS-* / K0-K8 / WP-*` 及 `SV-Agent / AD Agent / AD-Growth / paper_to_skills / cost_micros`。
3. 实现 `/api/store/v1/gaps/feedback`（`POST`）、`/api/store/v1/gaps/feedback/<client_request_id>`（`GET` 弱网回执只读核验）与 `/api/store/v1/gaps/registry`（`GET` 三态公开台账）：锁死三路分流守卫、零企业私有数据锁、真实 ASIN/密钥/PII `422 SANITIZATION_FAILED` 拦截、24h 幂等防重与 `not_undertaken` 强制非空 `boundary_reason`。
- **权威锚点**: [SPEC-01 §3, §4](../specs/SPEC-01-BACKEND-CATALOG-GAPS-AND-FIXTURES.md) · [ADR-003](../adr/ADR-003-legacy-workflows-and-shell-coexistence.md) · [ADR-004 §2.5](../adr/ADR-004-stitch-hig-design-system-and-d04-05-isolation.md) · [ADR-005](../adr/ADR-005-clean-room-operating-scope-and-entity-ledger-boundary.md)

---

## ② 前置依赖（DAG Prerequisites）

```text
PREREQUISITES: TKT-01
```

---

## ③ 独占写入白名单与禁碰红线

### 独占写入文件白名单（Exclusive File Write Scope）
- `backend/store_catalog.py`（保持既有 `DETAILS`、`PRICES`、`describe()` 100% 向后兼容，补充 V2 只读导出接口）
- `backend/store_v2_registry.py`（新建 6 类基础资产 + `3+50` 专家模板映射 + 3 套场景整包声明式注册表）
- `backend/store_v2_serializers.py`（新建白名单 DTO 投影与 `D04-05` 递归消毒断言器）
- `backend/store_v2_catalog_api.py`（新建，由 `TKT-01` 的 `store_v2_router.py` 自动发现挂载）
- `backend/store_v2_gaps_api.py`（新建，由 `store_v2_router.py` 自动发现挂载）
- `backend/store_v2_catalog_gaps_tests.py`（新建）

### 禁碰红线（No-Touch Redlines）
- **严禁**修改 `backend/urls.py`、`backend/views.py`、`backend/models.py`、`backend/store_v2_official_api.py`（由 `TKT-06` 独占）或 `backend/desktop_store.py`（由 `TKT-09` 独占）。
- **严禁**破坏 `GET /api/store/workflows`、`POST /api/store/signups` 与 `/mcp/v1`（`sage_search` / `sage_describe`）的既有响应字段结构。

---

## ④ 核心实现契约

1. **六类资产 Catalog 与双态 7 维门禁计算（`store_v2_catalog_api.py`）**：
   - 完整登记 `workflow`（8 条既有工作流 + 显式缺口占位）、`workbench`、`skill`、`knowledge_base`、`extension_package`、`tool_service` 六类基础资产，并读取 `src/data/sage-catalog.js`（50 专业角色 + 3 总控角色，8 大业务域）构造 `composition_previews`（零硬编码漂移）。
   - 严格按 `SPEC-01 §3.4` 实时计算 `declared_supply_state`（`runnable | preparing | explicit_gap`）与 `runtime_gate_state`（`ready | degraded_sample_only | blocked_prerequisite | not_executable`）：**对 `storyboard`、`viral-remake`（不在 `RUNNABLE`）及执行器 `configured() == False` 的工作流，即便 DB 设为 `listed` 或在 `StoreBetaAccess` 中，`runtime_gate_state` 亦绝不得返回 `'ready'`**（彻底消灭假绿灯）。
   - 固定按 `1..7` 顺序输出 `gates_7d`（`mounted`, `authorized`, `scoped`, `quota_ready`, `engine_ready`, `compliance_ready`, `available`），任一 `state != 'passed' and state != 'not_applicable'` 的项必须带齐非空 `(blocker_reason, owner_role, remediation_action)`。
   - 当请求登录且有活跃 `BillingAccount` 时，交叉只读比对 `desktop_governance`（`ConnectorConnection`、`KnowledgeBase`、`WorkflowRef`）与最新 `StoreAccessReceipt`，输出 `workspace_reuse`（`reused_in_workspace` vs `delta_new_mount`）。
2. **`D04-05` 服务端物理剥离门禁（`store_v2_serializers.py`）**：
   - 默认 `perspective='seller'` 物理不读取 `_internal_trace_meta`，并在 `JsonResponse` 返回前执行 `assert_seller_payload_clean(payload)` 扫描 `FORBIDDEN_SELLER_PATTERNS`（`SPEC-01 §3.5`）。
   - 仅当 `request.GET.get('perspective') == 'internal_trace'` 时：若非已登录 `is_staff` 用户，立即返回 `403 STAFF_PERMISSION_REQUIRED`；若是 `is_staff`，返回 `trace_meta` 并强制 `Cache-Control: private, no-store`。
3. **缺口反馈四道守卫与三态台账（`store_v2_gaps_api.py`）**：
   - `POST /api/store/v1/gaps/feedback` 按 `SPEC-01 §4.2` 依次执行：① `gap_route == 'unsupplied'` 校验（`unconnected` / `missing_input` 返回 `422 ROUTE_NOT_ELIGIBLE` + `recommended_route`）；② `attach_enterprise_data is False` 校验（否则 `422 ENTERPRISE_DATA_FORBIDDEN`）；③ `OperatingScope` 6 维校验 + 真实 ASIN（`(?i)\bB0[A-Z0-9]{8}\b`）/ `sk-` / `Bearer` / `AKIA` / 邮箱 / 手机号正则扫描（命中返回 `422 SANITIZATION_FAILED` + 精确 `matches: [{field, rule, start, end, placeholder}]`，**不落库、不记明文日志**）；④ `(actor_scope_hash, client_request_id)` 24h 幂等防重（相同载荷 `200` + `idempotent_replay: true`，篡改载荷 `409 IDEMPOTENCY_CONFLICT`）。
   - `GET /api/store/v1/gaps/feedback/<uuid:client_request_id>`：校验同一 `actor_scope_hash` 近 24h 回执，跨主体一律返回 `404 GAP_RECEIPT_NOT_FOUND`（防枚举他人回执）。
   - `GET /api/store/v1/gaps/registry`：仅输出 `public_visible=True` 条目，强制校验 `not_undertaken` 项 `boundary_reason` 非空。

---

## ⑤ Stitch Node ID 索引

- `N/A`（后端 API 工单，直接支撑 `2.1.1`～`2.1.6`、`2.5.8`、`2.6.1`、`2.6.9` 发现目录、详情与缺口反馈页面）。

---

## ⑥ 自动化测试命令与必测负例断言（DoD）

```bash
# 1. 目录、D04-05 脱敏与缺口反馈全量单测 + 存量 Store 回归
SAGE_ENV=test python3 manage.py test backend.store_v2_catalog_gaps_tests \
  backend.store_tests backend.store_run_tests backend.store_v13_executors_tests

# 2. Kander 交付洁净度、与同波次分支零重叠检查及秘密扫描
kander check delivery --base "$BASE_SHA" --json
kander check overlap --source develop --json
```

### 必测负例断言（全部写入 `backend/store_v2_catalog_gaps_tests.py`）
- [ ] **`D04-05` 污染注入拦截负例**：在测试夹具的注册表扩展字段故意注入 `ST-019`、`D04-05`、`SCN-007`、`BVS-02`、`K4`、`WP-D01-06`、`SV-Agent`、`AD Agent`、`AD-Growth`、`paper_to_skills`、`cost_micros`，断言默认 `GET /api/store/v1/catalog` 原始响应字节流 0 命中，且普通企业 `owner` 请求 `?perspective=internal_trace` 返回 `403 STAFF_PERMISSION_REQUIRED`。
- [ ] **假绿灯阻断负例**：将 `storyboard` 在 DB 中置为 `status='listed'`，将 `voc-opportunity-insight` 置为 `listed` 但 mock `configured() == False`，断言两者 `runtime_gate_state != 'ready'` 且 `gates_7d` 给出精确 `blocker_reason` 与修复路由。
- [ ] **缺口三路分流与私有数据锁负例**：提交 `gap_route='unconnected'` / `'missing_input'` 返回 `422 ROUTE_NOT_ELIGIBLE`；提交 `attach_enterprise_data=True` 返回 `422 ENTERPRISE_DATA_FORBIDDEN`；数据库 `StoreGapFeedback.objects.count() == 0`。
- [ ] **敏感词拦截与零明文日志负例**：在 `expected_outcome` 中分别混入 `B09G9FPHY6`、`sk-testsecret12345`、`Bearer eyJhbGciOiJIUzI1NiJ9`、`seller@brand.com`、`+86 13812345678`，断言全部返回 `422 SANITIZATION_FAILED` 且 `matches` 偏移量精确、数据库 0 写入、`sage` logger 捕获内容中不包含原敏感子串。
- [ ] **24h 幂等与跨主体防枚举负例**：同一 `client_request_id` 相同载荷二次提交返回 `200 idempotent_replay=True`；换不同载荷提交返回 `409 IDEMPOTENCY_CONFLICT`；用户 B 调用 `GET /api/store/v1/gaps/feedback/<用户A的client_request_id>` 返回 `404`。

---

## ⑦ 确定性回滚命令（Rollback）

```bash
git revert --no-edit <TKT-05-merge-commit-sha>
```
