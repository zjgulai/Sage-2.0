# TKT-09：后端受控试用沙盒、`D08-08` 停跑释额分核、`AccessPlan / AccessReceipt` 配对与生命周期治理 API

- **工单编号**: `TKT-09`
- **并行波次 / 泳道**: `Wave 3`（M2→M3 后端治理波）· `Backend Lane`（可与 `TKT-04`、`TKT-07`、`TKT-08` 100% 并行）
- **规模**: `large`

---

## ① 目标与 Spec / ADR 锚点

1. 实现受控试用与远程治理增量接口：`D-64` 合成样例沙盒（`GET /api/store/v1/trials/synthetic`）、`standalone` 默认运行上下文与 **`D08-08` 停止执行 vs 释放预留额度双核分离核验**（`GET .../governance`、`POST .../stop`）、以及交付后绑定获准事项脱敏引用 `#M-204`（`POST .../bind-matter`：**不重跑、不重复计费、强制独立接收人验收**）。
2. 实现 `ADR-006` 跨仓配对协议：Web 端签发 HMAC-SHA256 签名 `AccessPlan` 快照与短码 `AP-YYYYMMDD-XXXX`（`GET|POST /api/store/v1/access-plans*`，零凭据 `sage://` URI 与离线 `.sage-plan.json`）；在 `backend/desktop_store.py` 扩展桌面端 Logto Bearer（`scope=desktop.store` + `X-Billing-Account`）拉取验签与 `AccessReceipt` 分项四态回写（部分成功保留安全组件时维持 `partial_blocked`，**Web 端物理零自签入口**）。
3. 实现生命周期治理接口（`owned / entitlements / versions / exit`）：版本升级检测到权限/连接器/6 维范围/ABI 扩权时强制返回 `409 REQUIRES_UPGRADE_ACCESS_PLAN`；退出流程执行 6 步确定性状态机、企业账户强制校验**接续人必填（`handover_member_id`）**及 **`#WO-108` 跨工单共享依赖占用锁（`SHARED_DEPENDENCY_LOCKED`）**。
- **权威锚点**: [SPEC-02 §2, §3, §4](../specs/SPEC-02-BACKEND-TRIAL-ACCESS-AND-OFFICIAL.md) · [ADR-003](../adr/ADR-003-legacy-workflows-and-shell-coexistence.md) · [ADR-005](../adr/ADR-005-clean-room-operating-scope-and-entity-ledger-boundary.md) · [ADR-006](../adr/ADR-006-access-plan-claim-check-and-host-receipt.md)

---

## ② 前置依赖（DAG Prerequisites）

```text
PREREQUISITES: TKT-01,TKT-05
```

---

## ③ 独占写入白名单与禁碰红线

### 独占写入文件白名单（Exclusive File Write Scope）
- `backend/store_v2_trial_remote_api.py`（新建，由 `store_v2_router.py` 自动发现挂载）
- `backend/store_v2_access_api.py`（新建，由 `store_v2_router.py` 自动发现挂载）
- `backend/store_v2_governance_api.py`（新建，由 `store_v2_router.py` 自动发现挂载）
- `backend/desktop_store.py`（唯一获准扩展 `/api/desktop/store/access-plans/<plan_code>` 与 `.../receipt` 的工单，保持既有桌面路由 100% 兼容）
- `backend/store_v2_lifecycle_access_tests.py`（新建）

### 禁碰红线（No-Touch Redlines）
- **严禁**修改 `backend/urls.py`、`backend/views.py`、`backend/store_web.py`、`backend/store_runs.py`、`backend/commerce/**`。
- **严禁**开启 `BILLING_SALES_ENABLED`、`BILLING_CREDITS_PURCHASE_ENABLED` 或任何真实人民币实扣开关。
- **严禁**在 `store_v2_access_api.py`（Web Session 轨）提供任何能把 `StoreAccessReceipt` 置为 `succeeded` 的代码路径。

---

## ④ 核心实现契约

1. **受控试用与 `D08-08` 分核 / 事项绑定（`store_v2_trial_remote_api.py`）**：
   - `GET /api/store/v1/trials/synthetic`：只读读取 `store_synthetic_v1.json`，零数据库写操作、零额度扣减。
   - `POST /api/store/v1/runs/<number>/stop`：调用 `store_runs.request_cancel(run)` 后独立计算 `execution_stop_state`（`stop_requested | stopped | already_terminated`）与 `reservation_release_state`（`held | reconciliation_pending | released_zero_charge | partially_settled_remainder_released`）——当 `run.state in ('queued','running')` 或 `run.settle_error != ''` 时，**严禁**宣称预占已释放。
   - `POST /api/store/v1/runs/<number>/bind-matter`：仅允许 `run.state == 'delivered'`，校验 `matter_ref` 匹配 `^#?M-[0-9]{3,8}$`，创建 `StoreRunMatterBinding`（`re_executed=False`, `additional_credits_charged=0`, `requires_independent_recipient_acceptance=True`）；提供 `POST .../confirm-matter-receipt` 独立接收人确认动作，若 `request.user.pk == run.started_by_id` 直接拒绝返回 `409 INDEPENDENT_RECIPIENT_REQUIRED`。
2. **`AccessPlan` 签名快照与 `Sanbao` 桌面端 `AccessReceipt`（`store_v2_access_api.py` + `desktop_store.py`）**：
   - Web `POST /api/store/v1/access-plans`：校验 `OperatingScope` 与 `max_permission_tier == 'read_only'`，对比工作区已有组件生成 `reuse_diff`，签发 `AP-YYYYMMDD-XXXX`、`salted_hmac('sage-store-access-plan-v1', canonical_payload_bytes)` 签名、5 分钟一次性 `claim_ticket`（仅存 SHA-256），返回零凭据 `launch_uri` 与 `.sage-plan.json` 离线包。
   - Desktop `GET /api/desktop/store/access-plans/<plan_code>` & `POST .../receipt`：强制经 `authenticate_desktop_request(request, scope=store_scope())` 校验 Logto Bearer JWT 及 `X-Billing-Account == str(plan.account_id)`（跨租户返回 `403 ACCOUNT_MISMATCH`）；回执校验 `plan_sha256 == plan.payload_sha256`（否则 `422 PLAN_DIGEST_MISMATCH`）与 `(plan, idempotency_key)` 幂等；当分项同时含 `succeeded`（`retained_safe=True`）与 `failed/pending/unknown` 时，整单置 `overall_state='partial_blocked'`。
3. **生命周期治理、扩权拦截与 6 步安全退出（`store_v2_governance_api.py`）**：
   - `POST /api/store/v1/governance/versions/switch`：使用 `store_operating_scope.is_subscope()` 及连接器/权限/引擎接口 4 维对比；任一维度扩权立即返回 `409 REQUIRES_UPGRADE_ACCESS_PLAN` 与升级草案预填参数，禁止静默切换。
   - `POST /api/store/v1/governance/exit/execute`：
     - **接续人必填守卫**：当 `account.kind == 'business'` 时，请求体必须指定有效的企业内其他活跃成员 `handover_member_id`（`Membership.is_active=True` 且存在），缺失或无效返回 `422 HANDOVER_MEMBER_REQUIRED`；
     - 按 `SPEC-02 §4.3` 顺序推进 ① 撤权即时失效 → ② 停在途与触发器 → ③ 未结义务对账 → ④ 工作区卸载引用（扫描其他活跃能力与活跃工单如 `#WO-108` 的共享连接器/知识库引用，命中时锁定 `SHARED_DEPENDENCY_LOCKED` 保留共享组件不误删）→ ⑤ 终止许可绑定 → ⑥ 导出未过留存期历史交付清单与数据清退登记。

---

## ⑤ Stitch Node ID 索引

- `N/A`（后端试用、跨端配对与生命周期治理 API 工单，直接支撑 `TKT-10` 与 `TKT-11` 全部前端页面）。

---

## ⑥ 自动化测试命令与必测负例断言（DoD）

```bash
# 1. 试用治理、AccessPlan/Receipt 与生命周期状态机全量单测 + 桌面/运行存量回归
SAGE_ENV=test python3 manage.py test backend.store_v2_lifecycle_access_tests \
  backend.desktop_store_tests backend.store_run_tests backend.store_key_tests

# 2. Kander 交付洁净度、同波次零重叠与秘密扫描
kander check delivery --base "$BASE_SHA" --json
kander check overlap --source develop --json
```

### 必测负例断言（全部写入 `backend/store_v2_lifecycle_access_tests.py`）
- [ ] **禁止 Web 自签回执负例**：仅携带登录 Web Session Cookie（无 Logto Bearer JWT）请求 `POST /api/desktop/store/access-plans/<code >/receipt` 返回 `401 {'state': 'refused', 'code': 'desktop-bearer-required'}`；扫描 `launch_uri` 与 `offline_bundle` 断言零 `sk-sage-`、`sessionid`、`csrftoken`、`Bearer`。
- [ ] **跨租户认领与摘要篡改负例**：租户 B 的合法桌面 Bearer JWT 拉取或回写租户 A 的 `plan_code` 返回 `403 ACCOUNT_MISMATCH`；篡改 `plan_sha256` 回写回执返回 `422 PLAN_DIGEST_MISMATCH`；部分组件成功且保留安全组件、部分失败时断言整单状态严格等于 `'partial_blocked'`。
- [ ] **`D08-08` 停跑与释额分核负例**：构造 `settle_error='LEDGER_BUSY'` 的已取消 `StoreRun`，断言 `execution_stop_state == 'stopped'` 而 `reservation_release_state == 'reconciliation_pending'`（绝不谎报 `released_zero_charge`）。
- [ ] **事项绑定零重跑零扣费与独立接收人互斥负例**：绑定 `#M-204` 前后断言 `StoreQuote.objects.count()`、`StoreRun.objects.count()` 与账户 `credits` 余额完全不变；发起人本人尝试确认接收 `#M-204` 返回 `409 INDEPENDENT_RECIPIENT_REQUIRED`。
- [ ] **版本扩权拦截、接续人必填与 `#WO-108` 共享依赖锁负例**：升级请求扩大 `market` 或新增连接器时返回 `409 REQUIRES_UPGRADE_ACCESS_PLAN`；企业账户退出未传 `handover_member_id` 返回 `422 HANDOVER_MEMBER_REQUIRED`；当 `platform-general-compliance-pack` 同时被另一活跃能力或 `#WO-108` 占用时，步骤 ④ 标记 `SHARED_DEPENDENCY_LOCKED` 且保留该知识库不被解绑。

---

## ⑦ 确定性回滚命令（Rollback）

```bash
git revert --no-edit <TKT-09-merge-commit-sha>
```
