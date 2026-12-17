# TKT-06：内部评审面 `store-official` 三权分离、五道准入硬门与三向终裁 API

- **工单编号**: `TKT-06`
- **并行波次 / 泳道**: `Wave 2`（M1→M2 内部评审波）· `Backend Sub-Lane B`（可与 `TKT-03`、`TKT-05` 100% 并行）
- **规模**: `small`

---

## ① 目标与 Spec / ADR 锚点

1. 实现物理隔离路径 `/api/store/internal/official/reviews/*` 全套内部供给准入评审接口。
2. 强制落地 `is_staff` 身份门禁、**制作提交人 / 独立核验人 / 签发发布人三权分离 `user_id` 互斥锁**、五道源码与资产清洗准入硬门服务端复核持久化，以及三向终裁（`publish | return_for_revision | not_undertaken`）原子事务。
- **权威锚点**: [SPEC-02 §5](../specs/SPEC-02-BACKEND-TRIAL-ACCESS-AND-OFFICIAL.md) · [ADR-002 §2.2](../adr/ADR-002-public-vs-internal-route-isolation.md) · [ADR-005 §2.2](../adr/ADR-005-clean-room-operating-scope-and-entity-ledger-boundary.md)

---

## ② 前置依赖（DAG Prerequisites）

```text
PREREQUISITES: TKT-01
```

---

## ③ 独占写入白名单与禁碰红线

### 独占写入文件白名单（Exclusive File Write Scope）
- `backend/store_v2_official_api.py`（新建，由 `TKT-01` 预置的 `store_v2_router.dispatch_internal_official` 自动委派）
- `backend/store_v2_official_tests.py`（新建）

### 禁碰红线（No-Touch Redlines）
- **严禁**修改 `backend/urls.py`、`backend/views.py`、`backend/models.py`、`backend/store_v2_catalog_api.py`（由 `TKT-05` 独占）或任何前端/网关文件。
- **严禁**在任何公开 `/api/store/*` 或 `/api/store/v1/*` 路径下暴露本模块的端点。

---

## ④ 核心实现契约

1. **双重防线应用层守卫**：
   - 所有请求入口首先校验 `request.user.is_authenticated and request.user.is_active and request.user.is_staff`；匿名用户或 `is_staff == False`（即便其为某 `BillingAccount` 的 `owner` 或 `billing_admin`）一律返回 `403 {"error": {"code": "STAFF_PERMISSION_REQUIRED", "message": "仅限内部授权评审人员访问。"}}`。
   - 所有 `POST` 强制通过 Django CSRF 校验；所有响应强制写入 `Cache-Control: private, no-store` 与 `X-Robots-Tag: noindex, nofollow, noarchive`。
2. **四个核心端点与三权分离（SoD）状态机**：
   - `GET /api/store/internal/official/reviews` & `GET /api/store/internal/official/reviews/<review_number>`：列表与详情查询（仅限 `is_staff`）。
   - `POST /api/store/internal/official/reviews`：**角色 A（制作提交人 `submitted_by = request.user`）** 提报候选资产版本（`candidate_slug`, `asset_kind`, 三层版本号, `submission_notes`），生成 `ORV-YYYYMMDD-XXXX`，初始 `verdict='pending_verification'`。
   - `POST /api/store/internal/official/reviews/<review_number>/verify`：**角色 B（独立核验人 `verified_by = request.user`）**：
     - `select_for_update()` 锁行校验：`if request.user.pk == record.submitted_by_id:` → 返回 `409 SEPARATION_OF_DUTIES_VIOLATION`；
     - 校验并持久化五道硬门 JSON（`gate_1_contract_and_pricing`、`gate_2_clean_room_provenance`、`gate_3_d64_synthetic_fixture`、`gate_4_cost_quota_and_appeal`、`gate_5_d04_05_seller_redaction`），5 门全 `passed` 时置 `verdict='verified_ready'`。
   - `POST /api/store/internal/official/reviews/<review_number>/decide`：**角色 C（签发发布人 `decided_by = request.user`）**：
     - 锁行校验：`record.verified_by_id is not None`（否则 `409 VERIFICATION_REQUIRED`），且 `request.user.pk not in {record.submitted_by_id, record.verified_by_id}`（否则 `409 SEPARATION_OF_DUTIES_VIOLATION`）；
     - **`verdict == 'publish'`**：服务端强制重核 ① 5 道硬门全部 `status == 'passed'`（否则 `409 GATES_INCOMPLETE`）；② 若关联 `StoreWorkflow`，实时核查 `store_catalog.PRICES[slug][1] is False`（占位价未解除前拒绝签发，返回 `409 GATE_PRICING_PLACEHOLDER_BLOCKED`，严守既有 `store_tests.py` 占位价铁律）；通过后在同一数据库事务内更新 `StoreOfficialReviewRecord` → 更新关联 `StoreWorkflow(status='listed')` + `StoreWorkflowAudit` → 向 `desktop_governance` 追加不可变 `CapabilityCandidateRecord(admission_state='published')` 与 `CompetencyEvidenceRecord`；
     - **`verdict == 'return_for_revision'`**：强制非空 `verdict_reason`（否则 `422 VERDICT_REASON_REQUIRED`）；
     - **`verdict == 'not_undertaken'`**：强制非空 `boundary_reason`（否则 `422 BOUNDARY_REASON_REQUIRED`）。

---

## ⑤ Stitch Node ID 索引

- `N/A`（后端内部评审 API 工单，直接驱动 `TKT-08` 内部隔离前端视图 `2.5.9` `node_794248752281900137` 与 `2.6.10` `node_7101020093327288615`）。

---

## ⑥ 自动化测试命令与必测负例断言（DoD）

```bash
# 1. 内部三权分离评审专项单测 + 既有 Store 上下架测试回归
SAGE_ENV=test python3 manage.py test backend.store_v2_official_tests backend.store_tests

# 2. Kander 交付洁净度、同波次零重叠与秘密扫描
kander check delivery --base "$BASE_SHA" --json
kander check overlap --source develop --json
```

### 必测负例断言（全部写入 `backend/store_v2_official_tests.py`）
- [ ] **租户高权限越权阻断负例**：匿名访客与 `is_staff=False` 的企业账户 `owner` 访问全部 4 个内部评审端点，100% 返回 `403 STAFF_PERMISSION_REQUIRED`。
- [ ] **三权分离互斥全排列负例**：`staff_A` 提交后尝试自行调用 `/verify` → `409 SEPARATION_OF_DUTIES_VIOLATION`；`staff_B` 完成 `/verify` 后，`staff_A` 或 `staff_B` 尝试调用 `/decide` → `409 SEPARATION_OF_DUTIES_VIOLATION`；仅第三位独立 `staff_C` 允许终裁。
- [ ] **五道硬门与占位价拦截负例**：任一硬门为 `failed/pending` 时 `staff_C` 请求 `verdict='publish'` → `409 GATES_INCOMPLETE`；对 `price_placeholder=True` 的工作流请求 `publish` → `409 GATE_PRICING_PLACEHOLDER_BLOCKED`，且 `StoreWorkflow.status` 保持 `'preparing'` 不变。
- [ ] **拒因必填负例**：`return_for_revision` 缺 `verdict_reason` 返回 `422`；`not_undertaken` 缺 `boundary_reason` 返回 `422`。

---

## ⑦ 确定性回滚命令（Rollback）

```bash
git revert --no-edit <TKT-06-merge-commit-sha>
```
