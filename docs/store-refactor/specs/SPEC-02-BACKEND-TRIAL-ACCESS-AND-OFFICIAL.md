# SPEC-02：受控试用桥接、生命周期治理、`AccessPlan` 跨仓配对与内部 `store-official` 技术规格书

- **文档编号**: `STORE-REFACTOR-SPEC-02`
- **阶段**: Stage 2（`to-spec` · 生产编码与工单拆解基准）
- **上游依据**: `00-MASTER-PLAN.md`、`ADR-002`、`ADR-003`、`ADR-005`、`ADR-006`、`SPEC-01`
- **适用代码域**:
  - `backend/models.py` & `backend/migrations/0024_store_v2_catalog_gaps_access.py`（续 `SPEC-01` §1.2）
  - `backend/views.py` & `backend/urls.py`（路由分发挂载）
  - `backend/store_v2_trial_remote_api.py`（新建受控合成样例、`D08-08` 停跑/释额分核、`matter_ref` 绑定）
  - `backend/store_v2_access_api.py`（新建 Web 端 `AccessPlan` 签发与查询）
  - `backend/desktop_store.py`（扩展桌面端 `AccessPlan` 拉取验签与 `AccessReceipt` 四态回写）
  - `backend/store_v2_governance_api.py`（新建 `owned / entitlements / version / exit` 生命周期治理接口）
  - `backend/store_v2_official_api.py`（新建 `/api/store/internal/official/*` 内部三权分离准入评审接口）

---

## 1. `0024` 迁移持久化模型 DDL（接入、事项绑定、退出与内部评审表）

与 `SPEC-01` 中的 `StoreGapFeedback` 同属 `backend/migrations/0024_store_v2_catalog_gaps_access.py`，零修改既有 20 个 `Store*` 模型：

```python
class StoreAccessPlan(models.Model):
    """不可变声明式接入计划签名快照（零凭据载荷，签发后禁止原地修改 payload/signature）。"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plan_code = models.CharField(max_length=24, unique=True)  # 格式: AP-YYYYMMDD-XXXX
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT, related_name='store_access_plans')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    plan_kind = models.CharField(
        max_length=16, default='initial',
        choices=[(v, v) for v in ('initial', 'upgrade', 'scope_change')],
    )
    supersedes_plan = models.ForeignKey('self', null=True, blank=True,
                                        on_delete=models.PROTECT, related_name='superseded_by')
    operating_scope_json = models.JSONField(default=dict)
    operating_scope_sha256 = models.CharField(max_length=64)
    items_json = models.JSONField(default=list)       # 计划挂载资产项清单（上限 20 项，permission_tier='read_only'）
    reuse_diff_json = models.JSONField(default=dict)  # 工作区已有组件复用 vs 新增组件/权限/额度差异快照
    gate_snapshot_json = models.JSONField(default=dict)
    payload_json = models.JSONField(default=dict)     # RFC 8785 JCS 规范化完整签名原文（零 Token/Cookie/密钥）
    payload_sha256 = models.CharField(max_length=64)
    signature_alg = models.CharField(max_length=20, default='hmac-sha256',
                                     choices=[('hmac-sha256', 'hmac-sha256'), ('ed25519', 'ed25519')])
    signing_key_id = models.CharField(max_length=32, default='sage-store-ap-k1')
    signature = models.CharField(max_length=256)
    claim_ticket_hash = models.CharField(max_length=64, blank=True, default='')
    claim_ticket_expires_at = models.DateTimeField(null=True, blank=True)
    claimed_at = models.DateTimeField(null=True, blank=True)
    claimed_host_instance_id = models.CharField(max_length=120, blank=True, default='')
    plan_state = models.CharField(
        max_length=20, default='issued',
        choices=[(v, v) for v in (
            'issued', 'claimed_pending', 'partial_blocked', 'succeeded', 'failed', 'superseded', 'expired'
        )],
    )
    expires_at = models.DateTimeField()  # 默认 created_at + 24h
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=['account', '-created_at'], name='store_access_plan_acct_idx')]


class StoreAccessReceipt(models.Model):
    """仅由 Sanbao 桌面端经 /api/desktop/store/ 回写的宿主验签回执；Web 端物理无写入入口。"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plan = models.ForeignKey(StoreAccessPlan, on_delete=models.PROTECT, related_name='receipts')
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT, related_name='+')
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    idempotency_key = models.CharField(max_length=128)
    request_sha256 = models.CharField(max_length=64)
    host_instance_id = models.CharField(max_length=120)
    host_version = models.CharField(max_length=32)
    plan_sha256 = models.CharField(max_length=64)
    overall_state = models.CharField(
        max_length=20,
        choices=[(v, v) for v in ('succeeded', 'failed', 'pending', 'unknown', 'partial_blocked')],
    )
    retained_safe_components = models.BooleanField(default=False)
    item_receipts_json = models.JSONField(default=list)  # 分项四态: succeeded | failed | pending | unknown
    host_signature = models.CharField(max_length=256, blank=True, default='')
    reported_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.UniqueConstraint(fields=['plan', 'idempotency_key'], name='store_access_receipt_idem_unique'),
        ]


class StoreRunMatterBinding(models.Model):
    """store-remote 交付后绑定已有获准 Sage 事项脱敏引用（不重跑、不重复计费、强制独立接收人验收）。"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.OneToOneField(StoreRun, on_delete=models.PROTECT, related_name='matter_binding')
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT, related_name='+')
    bound_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    matter_ref = models.CharField(max_length=24)  # 严格匹配 ^#M-[0-9]{3,8}$，不存事项私密标题与正文
    execution_context = models.CharField(max_length=16, default='matter_linked',
                                         choices=[('matter_linked', 'matter_linked')])
    re_executed = models.BooleanField(default=False)
    additional_credits_charged = models.PositiveIntegerField(default=0)
    requires_independent_recipient_acceptance = models.BooleanField(default=True)
    recipient_acceptance_state = models.CharField(
        max_length=32, default='pending_independent_recipient',
        choices=[(v, v) for v in ('pending_independent_recipient', 'accepted_by_recipient', 'rejected_by_recipient')],
    )
    independent_recipient = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                              on_delete=models.PROTECT, related_name='+')
    recipient_decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(re_executed=False), name='store_matter_no_rerun'),
            models.CheckConstraint(condition=models.Q(additional_credits_charged=0), name='store_matter_zero_extra_charge'),
            models.CheckConstraint(
                condition=models.Q(requires_independent_recipient_acceptance=True),
                name='store_matter_requires_independent_accept',
            ),
        ]


class StoreLifecycleExitTicket(models.Model):
    """store-exit 6 动作分步退出工单与跨工单共享依赖锁审计记录。"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    exit_code = models.CharField(max_length=24, unique=True)  # 格式: EX-YYYYMMDD-XXXX
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT, related_name='store_exit_tickets')
    initiated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    target_slug = models.CharField(max_length=64)
    target_asset_kind = models.CharField(max_length=24)
    idempotency_key = models.CharField(max_length=128)
    overall_state = models.CharField(
        max_length=24, default='in_progress',
        choices=[(v, v) for v in ('previewed', 'in_progress', 'awaiting_host_unmount', 'completed', 'blocked_obligation')],
    )
    steps_json = models.JSONField(default=list)                 # 6 步确定性状态数组
    shared_dependency_locks_json = models.JSONField(default=list)
    export_manifest_json = models.JSONField(default=dict)
    purge_requested = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['account', 'idempotency_key'], name='store_exit_ticket_idem_unique'),
        ]


class StoreOfficialReviewRecord(models.Model):
    """内部 store-official 官方供给准入评审单（强制 is_staff + 三权分离 + 五道硬门）。"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    review_number = models.CharField(max_length=24, unique=True)  # 格式: ORV-YYYYMMDD-XXXX
    candidate_slug = models.CharField(max_length=64)
    asset_kind = models.CharField(max_length=24)
    capability_standard_version = models.CharField(max_length=32)
    solution_release_version = models.CharField(max_length=32)
    engine_interface_version = models.CharField(max_length=32)
    workflow = models.ForeignKey(StoreWorkflow, null=True, blank=True,
                                 on_delete=models.PROTECT, related_name='official_reviews')
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                     related_name='submitted_official_reviews')
    submitted_at = models.DateTimeField(auto_now_add=True)
    submission_notes = models.TextField(blank=True, default='')
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.PROTECT, related_name='verified_official_reviews')
    verified_at = models.DateTimeField(null=True, blank=True)
    gates_checklist_json = models.JSONField(default=dict)  # 5 道准入硬门结构化证据清单
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.PROTECT, related_name='decided_official_reviews')
    decided_at = models.DateTimeField(null=True, blank=True)
    verdict = models.CharField(
        max_length=24, default='pending_verification',
        choices=[(v, v) for v in (
            'pending_verification', 'verified_ready', 'publish', 'return_for_revision', 'not_undertaken'
        )],
    )
    verdict_reason = models.TextField(blank=True, default='')
    boundary_reason = models.CharField(max_length=500, blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(verified_by__isnull=True) | ~models.Q(verified_by=models.F('submitted_by')),
                name='store_official_sod_submit_verify',
            ),
            models.CheckConstraint(
                condition=models.Q(decided_by__isnull=True) | (
                    ~models.Q(decided_by=models.F('submitted_by')) &
                    (models.Q(verified_by__isnull=True) | ~models.Q(decided_by=models.F('verified_by')))
                ),
                name='store_official_sod_decide_distinct',
            ),
            models.CheckConstraint(
                condition=~models.Q(verdict='not_undertaken') | ~models.Q(boundary_reason=''),
                name='store_official_not_undertaken_reason',
            ),
        ]
```

---

## 2. 受控试用与现有执行链路零破坏桥接规格

### 2.1 新前端视图与存量 `/api/store/*` 100% 零改动复用映射表

`web-store/` 的支柱 2（`/store/trial/`、`/store/remote/`、`/store/run/`、`/store/confirm/`）与支柱 5（`/store/console/*`、`/store/device/`）**直接调用既有 `store.py`、`store_web.py`、`store_keys.py` 接口**，请求与响应字段与现网保持逐字一致：

| 前端视图 / 抽屉步骤 | 直接复用的存量 API 端点 | 请求头契约 | 关键既有字段锚点（核实自存量代码） |
| :--- | :--- | :--- | :--- |
| 筹备期一键登记通知 | `POST /api/store/signups` (`store.py:112`) | `X-CSRFToken` | 入参 `{ workflow, notify }` → 返回 `{ workflow, notify, created_at, created }` |
| 运行前资金与免费试用探测 | `GET /api/store/funding?workflow=<slug>` (`store_web.py:267`) | Session Cookie + `X-Billing-Account` | 返回 `{ runnable, beta, unit_price, price_placeholder, trial_units, trial_available, funding: { scope, available, seat, shared, cap, seatless }, account, role }` |
| 情绪评论样本量预估 | `POST /api/store/sentiment/estimate` (`store_web.py:100`) | `X-CSRFToken` + `X-Billing-Account` | 入参 `{ product_ref, review_window_days }` → 返回 `{ estimate: { state, estimated_reviews, tier, suggest_90_days } }` |
| 图片上传（输入≤20MB / 申诉≤5MB） | `POST /api/store/files` (`store_web.py:58`, `multipart/form-data`) | `X-CSRFToken` + `X-Billing-Account` | `purpose=input\|appeal`, `file` → `201 { file: { id, filename, size, content_type, expires_at } }` |
| 生成 30 分钟固定报价单 | `POST /api/store/quotes` (`store_web.py:123`) | `X-CSRFToken` + `X-Billing-Account` | 返回 `201 { quote: { quote_id, workflow, units, unit_price, trial_units, paid_units, max_credits, needs_confirm, confirm_url?, expires_at, blocked, summary } }` |
| 超单次上限网页费用确认 | `GET /api/store/quotes/<code>`<br>`POST /api/store/quotes/<code>/confirm\|reject` (`store_web.py:149, 163`) | `X-CSRFToken` + `X-Billing-Account`（仅 `owner` / `billing_admin`） | 返回 `{ quote: { ..., decision, can_decide, run_id }, role }` |
| 冻结预占并启动运行 | `POST /api/store/runs` (`store_web.py:174`) | `X-CSRFToken` + `X-Billing-Account` | 入参 `{ quote_id }` → `201/200 { run: { run_id, state, progress, reserved, charged, appeal_deadline, can_cancel, can_accept, can_appeal, deliverables, unit_rows } }` |
| 运行列表与 72h 待验收计数 | `GET /api/store/runs?view=all\|review\|appeals&offset=0` (`store_web.py:185`) | Session + `X-Billing-Account` | 返回 `{ items, offset, next_offset, counts: { review, appeals_open }, role, scope }` |
| 72h 验收 / 申诉 / 补件 / 重试 | `POST /api/store/runs/<number>/accept\|appeal\|materials\|retry` (`store_web.py:223`) | `X-CSRFToken` + `X-Billing-Account` | 交付后 `APPEAL_WINDOW = 3 days`（72h）；申诉成立退回 12 个月有效 `purchased` 批次 credits |
| A6 律衡外发草稿复制/导出 | `GET /api/store/runs/<number>/drafts`<br>`POST /api/store/drafts/<uuid>/copy\|export` (`store_web.py:77, 85`) | `X-CSRFToken` + `X-Billing-Account` | 仅 `state == 'reviewed_ready'` 允许复制/导出 |
| 用量分组聚合 | `GET /api/store/usage?group=workflow\|key\|source` (`store_web.py:288`) | Session + `X-Billing-Account` | 返回 `{ group, items: [{ id, runs, units, charged, refunded, month_charged, reserved, list_charge }], scope }` |
| API Key 控制台与月预算 | `GET\|POST /api/store/keys`、`POST /api/store/keys/<id>/update\|rotate\|revoke`、`GET /api/store/keys/<id>/calls?format=json\|csv`、`POST /api/store/budget` (`store_keys.py:283-470`) | `X-CSRFToken` + `X-Billing-Account` | 20 把上限、24h 轮换宽限期、完整 Key 仅在 `201` 创建/轮换响应出现一次 |
| OAuth 设备码网页核验四步流 | `GET /api/store/device?code=`、`GET /api/store/device/account`、`POST /api/store/device/confirm\|deny` (`store_keys.py:508-593`) | `X-CSRFToken`（确认需目标账户 `owner`） | 8 位码 `XXXX-9999`，15m 有效 + 10m `PICKUP_TTL` |

### 2.2 `store-trial` 合成样例沙盒接口（零配置、零扣费）

- **端点**: `GET /api/store/v1/trials/synthetic?slug=<slug>&instance=<inst_syn_01..03>&lang=zh|en`
- **行为**: 匿名与登录用户均可访问（不创建 `StoreQuote` / `StoreRun`，不占用日配额或 `StoreTrialUse`），直接从 `store_synthetic_v1.json` 与注册表 `deliverable_anatomy` 返回带 `"synthetic": true` 水印的完整合成输入、逐规则审核标注/评论聚类样本与计费结算模拟单；同时在 `real_trial_bridge` 字段诚实告知当前账户是否满足转入真实受控试跑（如 `content-review` 首单免费 5 张或内测白名单 0 credit 试跑）。

### 2.3 `store-remote` 三项增量治理契约（`standalone` 默认态、`D08-08` 分核、`matter_ref` 绑定）

#### 2.3.1 `GET /api/store/v1/runs/<str:number>/governance`（运行治理态附着查询）
对任意可见 `StoreRun` 返回增量治理信封（不侵入原 `run_dict`）：
- **默认独立态标记**：未绑定事项前，`execution_context` 恒为 `"standalone"`（UI 醒目展示「独立远程运行 · 未关联企业事项」，不自动写回任何业务工作台事项）。
- **`D08-08` 停止执行与释放预留双核分离状态**：

```json
{
  "run_id": "R23456789A",
  "execution_context": "standalone",
  "stop_and_release_audit": {
    "execution_stop_state": "stopped",
    "execution_stop_detail": "任务已终止，共完成 0/3 个计费单元。",
    "reservation_release_state": "released_zero_charge",
    "reservation_id": "rsv_9a8b7c6d",
    "reserved_credits": 30,
    "settled_credits": 0,
    "released_credits": 30,
    "reconciliation_pending": false
  },
  "matter_binding": null
}
```

#### 2.3.2 `POST /api/store/v1/runs/<str:number>/stop`（`D08-08` 停止运行与释放预留分核动作）
- 内部复用 `store_runs.request_cancel(run)`，随后**独立核验两个物理事实**，绝不把「已发取消指令」等同于「预占额度已退回」：
  1. **执行核（`execution_stop_state`）**：
     - `run.state in ('queued', 'running') and run.cancel_requested` → `'stop_requested'`（引擎仍在异步收尾）；
     - `run.state == 'cancelled'` → `'stopped'`；
     - `run.state in ('delivered', 'failed')` → `'already_terminated'`。
  2. **账本预留核（`reservation_release_state`）**：
     - `run.state in ('queued', 'running')` → `'held'`（预占尚未释放，严禁前端提示“额度已退回”）；
     - `bool(run.settle_error)` → `'reconciliation_pending'`（`commerce.billing` 结算/解冻异常待对账，诚实提示对账中）；
     - `run.state in ('cancelled', 'failed') and run.charged == 0 and not run.settle_error` → `'released_zero_charge'`；
     - `run.charged > 0 and run.charged < run.quote.max_credits and not run.settle_error` → `'partially_settled_remainder_released'`。

#### 2.3.3 `POST /api/store/v1/runs/<str:number>/bind-matter`（交付后绑定获准 Sage 事项引用）
- **前置守卫**：
  1. 必须 `X-CSRFToken` + `X-Billing-Account` 校验通过，且当前用户对该 `run` 具备操作权限（`run.started_by_id == request.user.pk` 或账户 `owner/billing_admin`）；
  2. `run.state == 'delivered'` 且 `run.purged_at is None`，否则返回 `409 RUN_NOT_DELIVERED`；
  3. 请求体 `{"matter_ref": "#M-204"}`：正则强校验 `^#?M-[0-9]{3,8}$`（自动归一化为大写 `#M-<digits>`），拒绝携带任何事项标题、描述或业务附件（`422 INVALID_MATTER_REF`）；
  4. 若该 `run` 已绑定相同 `matter_ref` → 幂等返回 `200 OK`；若已绑定不同 `matter_ref` → 返回 `409 MATTER_ALREADY_BOUND`。
- **执行副作用与硬约束**：
  - 仅创建 `StoreRunMatterBinding` 记录与 `AuditEvent(action='store.run_matter_bound')`；
  - **绝不触发 `store_runs.create_quote` 或 `start_run`（`re_executed = False`）**；
  - **绝不调用 `reserve_credits` / `settle_credits`（`additional_credits_charged = 0`）**；
  - 强制设置 `requires_independent_recipient_acceptance = True`、`recipient_acceptance_state = 'pending_independent_recipient'`；若后续调用独立接收确认接口时 `actor.pk == run.started_by_id`，服务端直接拒绝并返回 `409 INDEPENDENT_RECIPIENT_REQUIRED`。

---

## 3. `AccessPlan` 签名快照与 `Sanbao` 桌面端 `AccessReceipt` 配对协议（对齐 `ADR-006`）

### 3.1 Web 端接口契约（Session + CSRF + `X-Billing-Account`）

#### 3.1.1 `POST /api/store/v1/access-plans`（冻结配置快照并签发短码）
- **请求体**:
  ```json
  {
    "plan_kind": "initial",
    "supersedes_plan_code": null,
    "operating_scope": {
      "schema_version": "1.0",
      "brand": ["aurora_syn"],
      "market": ["US"],
      "channel": ["amazon"],
      "product": ["SYN0000101"],
      "period": { "mode": "rolling_days", "days": 90 },
      "campaign": "*"
    },
    "selected_slugs": ["voc-opportunity-insight", "platform-general-compliance-pack"]
  }
  ```
- **服务端处理流程**:
  1. 调用 `validate_operating_scope(data['operating_scope'])` 计算 `operating_scope_sha256`。
  2. 解析 `selected_slugs` 及其 `dependencies.all` 传递闭包，强制校验每一项 `max_permission_tier == 'read_only'`（任何企图传入 `draft_write` / `execute` 的请求直接 `422 PERMISSION_TIER_EXCEEDS_STORE_BOUNDARY`）。
  3. 对比当前 `BillingAccount` 在 `desktop_governance` 中已有的 `ConnectorConnection`、`KnowledgeBase`、`WorkflowRef` 及最近一次成功 `StoreAccessReceipt`，生成冻结差异结构 `reuse_diff_json`：
     - `reused_components`: 已在工作区就绪、本次直接复用的组件清单；
     - `added_components`: 本次新增挂载的组件清单；
     - `permission_deltas`: 新增只读连接器授权要求清单；
     - `quota_impact`: 关联工作流单次结果单价与当前账户可用 `credits` 摘要（不含敏感账单流水）。
  4. 生成人类可读短引用码 `plan_code`（格式 `AP-YYYYMMDD-XXXX`，`XXXX` 取自去混淆字符集 `23456789ABCDEFGHJKMNPQRSTVWXYZ`）及 5 分钟有效的一次性随机认领票据 `claim_ticket`（32 字节 `token_urlsafe`，数据库仅存 `SHA-256(claim_ticket)`）。
  5. 构造**零凭据**规范化 `payload_json`，计算 `payload_sha256`，并以 `salted_hmac('sage-store-access-plan-v1', payload_canonical_bytes, algorithm='sha256').hexdigest()` 生成服务端签名 `signature`（同时支持配置 `STORE_ACCESS_PLAN_ED25519_PRIVATE_KEY` 双签升级）。
  6. 若传入 `supersedes_plan_code`，将同一账户下尚未终态的旧计划置为 `plan_state='superseded'`。
- **响应（`201 Created`）**:
  ```json
  {
    "access_plan": {
      "plan_id": "7b9e3f10-4a2c-4c8e-9d1a-000000000301",
      "plan_code": "AP-20261217-7K9M",
      "plan_kind": "initial",
      "plan_state": "issued",
      "receipt_overall_state": "unknown",
      "issued_at": "2026-12-17T15:40:00+00:00",
      "expires_at": "2026-12-18T15:40:00+00:00",
      "operating_scope": { "...": "..." },
      "operating_scope_sha256": "5d41402abc4b2a76b9719d911017c592...",
      "reuse_diff": {
        "reused_components": [{ "slug": "platform-general-compliance-pack", "asset_kind": "knowledge_base" }],
        "added_components": [{ "slug": "voc-opportunity-insight", "asset_kind": "workflow", "version": "1.3.0" }],
        "permission_deltas": [{ "connector_type": "amazon_public_reviews", "required_tier": "read_only" }],
        "quota_impact": { "billing_mode": "per_outcome_unit", "estimated_unit_credits": 200, "live_deduction_enabled": false }
      },
      "launch_uri": "sage://store/access-plan?code=AP-20261217-7K9M&ticket=qL9x_8vN2mK4pR7tW1yZ3aB5cD6eF8gH0jK2lM4nP6q",
      "offline_bundle": {
        "filename": "AP-20261217-7K9M.sage-plan.json",
        "envelope": {
          "format": "sage.store.access_plan_envelope.v1",
          "payload": { "...零 Token/Cookie/Key 的纯声明式快照..." },
          "payload_sha256": "9a0364b9e99bb480dd25e1f0284c8555...",
          "signing_key_id": "sage-store-ap-k1",
          "signature_alg": "hmac-sha256",
          "signature": "c3ab8ff13720e8ad9047dd39466b3c8974e592c2fa383d4a3960714caef0c4f2"
        }
      },
      "latest_receipt": null
    }
  }
  ```

#### 3.1.2 `GET /api/store/v1/access-plans/<str:plan_code>`（查询计划与最新宿主回执）
- 校验当前会话活跃 `BillingAccount` 与 `plan.account_id` 一致（否则 `404 ACCESS_PLAN_NOT_FOUND`）。
- 注意：`GET` 接口**不再返回明文 `claim_ticket`**（`launch_uri` 降级为 `sage://store/access-plan?code=<plan_code>`，桌面端已登录同一租户时凭短码直拉）。
- 若 `plan.plan_state == 'claimed_pending'` 且距离 `claimed_at` 超过 `15 分钟` 仍无回执，`receipt_overall_state` 动态诚实退化计算为 `'unknown'`（绝不假冒成功）。

---

### 3.2 `Sanbao` 桌面端接口契约（挂载于 `backend/desktop_store.py`）

严格遵循 `backend/desktop_store.py:92-107` 既有安全铁律：
- `@csrf_exempt`，**仅认 `Authorization: Bearer <Logto JWT>`（`scope` 含 `desktop.store`）+ `X-Billing-Account`**；
- 容器网关 `docker-nginx.conf:115-127` `location ^~ /api/desktop/` 已唯一放行 `Authorization` 头；
- 鉴权拒绝统一返回 `{'state': 'refused', 'code': refusal.code}`，业务错误统一返回 `{'error': {'code': ..., 'message': ...}, 'request_id': ...}`。

#### 3.2.1 `GET /api/desktop/store/access-plans/<str:plan_code>`（桌面端拉取并验签）
- **跨租户硬阻断**: 若 `member.account_id != plan.account_id`，立即返回 `403 ACCOUNT_MISMATCH`（`{"error": {"code": "ACCOUNT_MISMATCH", "message": "当前桌面客户端所选企业/账户与该接入计划不一致。"}}`）。
- **过期校验**: 若 `plan.expires_at <= now` 或 `plan.plan_state == 'superseded'`，返回 `410 ACCESS_PLAN_EXPIRED_OR_SUPERSEDED`。
- **可选 Ticket 校验与认领状态推进**: 若查询串带 `?ticket=<raw>` 且未过期，核对 `SHA-256(ticket) == plan.claim_ticket_hash` 并标记消费；首次被桌面端拉取时，若 `plan.plan_state == 'issued'`，原子更新为 `plan_state = 'claimed_pending'`、`claimed_at = now`（使网页端 `3.5s` 唤起探测器感知宿主已接单，但此时 `receipt_overall_state` 仅进入 `'pending'`，**仍非 `'succeeded'`**）。
- **响应（`200 OK`）**: 返回完整 `envelope`（`payload`, `payload_sha256`, `signing_key_id`, `signature_alg`, `signature`）及 `verification_hint`（桌面端核对 `payload.account_id`、`payload_sha256` 与服务端签名）。

#### 3.2.2 `POST /api/desktop/store/access-plans/<str:plan_code>/receipt`（回写分项四态回执）
- **请求体 Schema**:
  ```json
  {
    "idempotency_key": "sanbao-rcpt-7b9e3f10-seq-01",
    "host_instance_id": "sanbao-mac-arm64-9f31c2",
    "host_version": "0.2.7",
    "plan_sha256": "9a0364b9e99bb480dd25e1f0284c8555...",
    "retained_safe_components": true,
    "reported_at": "2026-12-17T15:41:12Z",
    "host_signature": "ed25519:8f9a...",
    "items": [
      {
        "slug": "platform-general-compliance-pack",
        "asset_kind": "knowledge_base",
        "state": "succeeded",
        "retained_safe": true,
        "reason_code": "",
        "message": "内置官方合规规则包已校验挂载"
      },
      {
        "slug": "voc-opportunity-insight",
        "asset_kind": "workflow",
        "state": "failed",
        "retained_safe": false,
        "reason_code": "CONNECTOR_AUTH_REQUIRED",
        "message": "本地尚未完成 Amazon 公开评论只读源连接预检"
      }
    ]
  }
  ```
- **服务端聚合与状态转移守卫**:
  1. **租户与角色校验**: `member.account_id == plan.account_id`（否则 `403 ACCOUNT_MISMATCH`）。
  2. **幂等防重**: 查询 `(plan, idempotency_key)`：若已存在且 `request_sha256` 一致，幂等返回 `200 OK`；若 `request_sha256` 不同，返回 `409 IDEMPOTENCY_CONFLICT`。
  3. **摘要强绑定**: `data['plan_sha256'] != plan.payload_sha256` → 立即拒绝返回 `422 PLAN_DIGEST_MISMATCH`。
  4. **终态单调保护**: 若 `plan.plan_state == 'succeeded'`，禁止被乱序旧回执回退为 `pending/failed`，返回 `409 PLAN_ALREADY_FINALIZED`。
  5. **分项四态聚合整单状态规则（`partial_blocked` 核心契约）**：
     - 校验 `items` 的 `slug` 集合必须精确覆盖 `plan.items_json` 中全部目标组件，每项 `state in {'succeeded', 'failed', 'pending', 'unknown'}`；
     - 若全部项 `state == 'succeeded'` → `overall_state = 'succeeded'`, `plan.plan_state = 'succeeded'`；
     - 若至少 1 项 `state == 'succeeded'`（且 `retained_safe == True`）同时存在至少 1 项 `state in {'failed', 'unknown', 'pending'}` → **`overall_state = 'partial_blocked'`，`plan.plan_state = 'partial_blocked'`**（保留已安全挂载组件，不粗暴回滚全单，仅高亮受阻项引导单步修复）；
     - 若无 `succeeded` 项且存在 `pending` → `overall_state = 'pending'`, `plan.plan_state = 'claimed_pending'`；
     - 若全部为 `failed` → `overall_state = 'failed'`, `plan.plan_state = 'failed'`；
     - 其余未知组合 → `overall_state = 'unknown'`。
- **物理禁止自签铁律**：`backend/views.py` 的 Web Session 分发分支不挂载任何写入 `StoreAccessReceipt` 的函数；Web 浏览器携带 Session Cookie 请求 `/api/desktop/store/.../receipt` 将因无 Bearer JWT 被 `authenticate_desktop_request` 直接以 `401` 拒绝。

---

## 4. 生命周期治理接口规格（`owned / entitlements / version / exit`）

全部位于 `/api/store/v1/governance/*`，强制登录会话 + `X-Billing-Account`（写操作强制 `X-CSRFToken` 及 `owner / billing_admin` 角色）。

### 4.1 已拥有能力与权益只读聚合（`owned` & `entitlements`）
1. `GET /api/store/v1/governance/owned`：
   - **零第二经营账本**：实时只读聚合 ① 当前账户已获 `StoreAccessReceipt(overall_state__in=('succeeded', 'partial_blocked'))` 的挂载组件；② `StoreBetaAccess` 受控内测授权工作流；③ `desktop_governance.WorkflowRef`、`ConnectorConnection`、`KnowledgeBase` 只读状态摘要；④ 每个组件的 7 维门禁实时计算结果。
2. `GET /api/store/v1/governance/entitlements`：
   - 只读聚合 `store_runs.funding(account, 'web', member)`、`StoreAccountBudget`、`StoreApiKey` 活跃数量/配额占用、`StoreTrialUse` 首单免费剩余状态，并显式返回 `"live_rmb_deduction_enabled": False`、`"max_connector_permission_tier": "read_only"`（锁死 `F-05 / UD-14/17` 边界）。

### 4.2 版本升级策略与扩权拦截门禁（`store-version`）
- `GET /api/store/v1/governance/versions`：列出已挂载组件当前固定版本（`pinned_version`）、最新可用发布版本（`latest_release_version`）、更新策略（`FOLLOW | EXTEND | INDEPENDENT`）及权限/范围差异摘要。
- `POST /api/store/v1/governance/versions/switch`：
  - 请求体：`{"slug": "voc-opportunity-insight", "strategy": "FOLLOW" | "EXTEND" | "INDEPENDENT", "target_version": "1.4.0", "requested_operating_scope": {...}}`
  - **扩权硬拦截守卫（拒绝静默切换）**：
    服务端对比当前已生效 `StoreAccessPlan` 快照与 `target_version` 元数据，一旦命中以下任一扩权条件：
    1. 新增了原计划未授权的 `required_connectors` 或 `required_knowledge_scopes`；
    2. `permission_tier` 高于原计划已确认层级；
    3. `not is_subscope(requested_operating_scope, current_plan_operating_scope)`（6 维经营范围发生任意维度扩张）；
    4. `engine_interface_version` 发生主版本不兼容跃迁；
    服务端**严禁直接切换版本**，强制返回 **`409 REQUIRES_UPGRADE_ACCESS_PLAN`**：
    ```json
    {
      "error": {
        "code": "REQUIRES_UPGRADE_ACCESS_PLAN",
        "message": "目标版本新增了连接器范围或扩大了 6 维经营范围，不能静默切换，请生成升级接入计划并由桌面端重新核验。",
        "escalation_diff": {
          "added_connectors": ["shopify_public_catalog_readonly"],
          "expanded_scope_dimensions": ["market", "channel"],
          "engine_abi_breaking": false
        },
        "upgrade_plan_prefill": {
          "plan_kind": "upgrade",
          "supersedes_plan_code": "AP-20261217-7K9M",
          "selected_slugs": ["voc-opportunity-insight"],
          "target_route": "/store/access/?mode=upgrade&from=AP-20261217-7K9M&slug=voc-opportunity-insight"
        }
      },
      "request_id": "..."
    }
    ```
  - 仅当 `FOLLOW` / `INDEPENDENT` 切换经校验**零权限扩张、零连接器新增、零 6 维范围越界**时，才签发轻量版本固定记录并返回 `200 OK`。

### 4.3 退出影响评估与 6 动作分步状态机（`store-exit`）

1. **退出预演（无副作用）**: `POST /api/store/v1/governance/exit/preview`（入参 `{"slug": "voc-opportunity-insight", "request_data_purge": false}`）
2. **启动/推进分步退出**: `POST /api/store/v1/governance/exit/execute`（入参 `{"slug": "...", "idempotency_key": "...", "request_data_purge": true, "confirm": true}`，仅限账户 `owner`）
3. **查询退出工单**: `GET /api/store/v1/governance/exit/<str:exit_code>`

#### 6 动作严格顺序状态机与跨工单共享依赖占用锁契约

| 步骤序号与 `step_key` | 动作职责与服务端原子操作 | 阻塞守卫 / 共享依赖占用锁逻辑 | 步骤状态枚举 |
| :--- | :--- | :--- | :--- |
| **① `revoke_credentials`**<br>撤权即时失效 | 从当前账户所有活跃 `StoreApiKey.workflows` 中移除目标 `slug`（若某把 Key 仅绑定该 `slug` 则标记 `revoked_at=now`），即时阻断外部 MCP 新请求 | 事务级锁 `StoreApiKey.objects.select_for_update()` | `completed` |
| **② `stop_inflight_and_triggers`**<br>停在途与触发器 | 将 `desktop_governance.WorkflowRef(account=account, workflow_slug=slug, enabled=True)` 全部置 `enabled=False`；对该 `slug` 下所有 `state in ('queued', 'running')` 的 `StoreRun` 触发 `request_cancel()` | 若存在异步停止中的远程任务，步骤暂留 `waiting_stop_confirm`，全部进入终态后转 `completed` | `completed \| waiting_stop_confirm` |
| **③ `reconcile_obligations`**<br>未结义务对账 | 核查该 `slug` 下是否存在 `settle_error != ''` 的待对账预占单，或 `StoreAppeal(state='open')` 未决申诉单 | 若存在未决申诉或待对账预占，诚实标记 `blocked_unsettled_obligation`（保留账务证据链，禁止提前抹除历史记录），待结清后可重入推进 | `completed \| blocked_unsettled_obligation` |
| **④ `unmount_workspace_refs`**<br>工作区卸载引用 | 生成针对该 `slug` 的宿主卸载指令清单，并执行**跨工单共享依赖占用锁检查（`check_shared_dependency_locks`）** | 扫描当前账户其余仍处于活跃挂载态的能力组件及活跃退出工单：若某个依赖的 `ConnectorConnection` 或 `KnowledgeBase`（如 `platform-general-compliance-pack`）仍被其他未退出能力（如 `content-review`）引用，**自动加锁标记 `SHARED_DEPENDENCY_LOCKED`（`action="retain_shared"`），绝不级联吊销或卸载共享连接器/知识库**！ | `awaiting_host_unmount \| completed` |
| **⑤ `terminate_entitlement_binding`**<br>终止订阅许可绑定 | 将关联 `StoreAccessPlan` 归档为已退出，清理该 `slug` 的 `StoreBetaAccess` 自助绑定态（不触碰企业主订阅 `commerce.Subscription`，主订阅退订仍在 `/pages/billing.html` 独立闭环） | 依赖步骤 ①～③ 已非受阻 | `completed` |
| **⑥ `export_history_and_purge_request`**<br>导出合法历史成果与数据清退申请 | 汇总该 `slug` 尚在 30 天留存期（`retain_until > now` 且 `purged_at is None`）的全部 `StoreDeliverable` / `summary_csv` 签名下载清单写入 `export_manifest_json`；若 `request_data_purge=True` 且步骤 ③ 已无未决争议，立即调用文件字节清理逻辑清除关联 `StoreFile` 与标注图字节（保留脱敏财务结算行用于法定审计） | 若步骤 ③ 有 `open` 申诉，拒绝立即物理清退附件字节并返回 `409 PURGE_BLOCKED_BY_OPEN_APPEAL` | `completed \| skipped` |

---

## 5. 内部评审面 `store-official` 专属接口规格

### 5.1 物理路径隔离与双重鉴权链
- **统一前缀**: `/api/store/internal/official/`（在 `backend/urls.py` 独立注册路由 `path('api/store/internal/official/<path:subpath>', store_v2_official_api.dispatch)`，**不混入公开 `views.api` 的普通租户分支**）。
- **第一道门（容器 Nginx）**: `location ^~ /api/store/internal/official/` 强制 `auth_basic "Sage internal"; auth_basic_user_file /run/secrets/preview_htpasswd; gzip off;`（详见 `SPEC-04` §2.2）。
- **第二道门（Django 应用层）**:
  - 校验 `request.user.is_authenticated and request.user.is_active and request.user.is_staff`；不满足一律返回 `403 {"error": {"code": "STAFF_PERMISSION_REQUIRED", "message": "仅限内部授权评审人员访问。"}}`；
  - 所有写接口强制校验 Django CSRF（`X-CSRFToken`），所有响应强制 `Cache-Control: private, no-store`、`X-Robots-Tag: noindex, nofollow, noarchive`。

### 5.2 端点清单与三权分离（SoD）状态机

| 端点 | 方法 | 所需角色槽位 | 状态跃迁与三权分离硬校验 |
| :--- | :--- | :--- | :--- |
| `/api/store/internal/official/reviews` | `GET` | 任意 `is_staff` | 列表查询待核验、已核验待终裁及历史评审单（此处允许返回内部 `_internal_trace_meta` 供评审核对） |
| `/api/store/internal/official/reviews` | `POST` | **角色 A · 制作提交人** (`submitted_by`) | 创建评审单 `ORV-YYYYMMDD-XXXX`，初始 `verdict='pending_verification'` |
| `/api/store/internal/official/reviews/<str:review_number>` | `GET` | 任意 `is_staff` | 获取单张评审单详情、五道硬门核验快照及三角色操作人审计轨迹 |
| `/api/store/internal/official/reviews/<str:review_number>/verify` | `POST` | **角色 B · 独立核验人** (`verified_by`) | **硬校验 `request.user.pk != record.submitted_by_id`**（违反直接返回 `409 SEPARATION_OF_DUTIES_VIOLATION`）；持久化五道准入硬门核验结果，更新 `verdict='verified_ready'`（或存在任一 `failed` 门时维持 `pending_verification`） |
| `/api/store/internal/official/reviews/<str:review_number>/decide` | `POST` | **角色 C · 签发发布人** (`decided_by`) | **硬校验 `request.user.pk not in {record.submitted_by_id, record.verified_by_id}`** 且 `record.verified_by_id is not None`（违反返回 `409 SEPARATION_OF_DUTIES_VIOLATION`）；执行三向终裁 `publish \| return_for_revision \| not_undertaken` |

### 5.3 五道源码/资产准入硬门核验清单 Schema（`gates_checklist_json`）

独立核验人调用 `POST .../verify` 时必须完整提交以下 5 道硬门结构化数据，服务端执行实时交叉复核（禁止仅靠前端勾选过门）：

```json
{
  "gate_1_contract_and_pricing": {
    "status": "passed",
    "evidence": "中英双语输入/交付物/不收费条款齐全；PRICES 占位标志已核查",
    "server_verified_non_placeholder_price": true
  },
  "gate_2_clean_room_provenance": {
    "status": "passed",
    "evidence": "clean-room 禁词扫描 0 命中，第三方依赖许可证与公开数据源边界合规",
    "scan_commit_sha": "6892bd2"
  },
  "gate_3_d64_synthetic_fixture": {
    "status": "passed",
    "evidence": "基于 store_synthetic_v1.json 完成确定性试跑与幂等重放验证",
    "fixture_digest_sha256": "4f8a9c..."
  },
  "gate_4_cost_quota_and_appeal": {
    "status": "passed",
    "evidence": "ExecutionLedger 成本上限、日限额、0有效样本自动释放预占与72h申诉规则已就绪"
  },
  "gate_5_d04_05_seller_redaction": {
    "status": "passed",
    "evidence": "卖家默认视角序列化快照经 FORBIDDEN_SELLER_PATTERNS 扫描 0 命中",
    "redaction_digest_sha256": "e12b7d..."
  }
}
```

### 5.4 三向终裁（`POST .../decide`）服务端不变量

1. **`verdict == "publish"`（准入签发上架）**：
   - 服务端强制重验：① 5 道硬门 `status` 全部为 `"passed"`；② 服务端实时对目标 `candidate_slug` 跑一次 `assert_seller_payload_clean()` 确认为 0 泄漏；③ 若关联 `StoreWorkflow`，实时校验 `store_catalog.PRICES[slug][1] is False`（与既有 `manage.py store_workflow_status` 的 `PRICE_PLACEHOLDER` 铁律严格对齐，占位价未解除前拒绝签发 `publish`，返回 `409 GATE_PRICING_PLACEHOLDER_BLOCKED`）。
   - 校验全过时，在同一数据库事务内：更新 `StoreOfficialReviewRecord(verdict='publish', decided_by=request.user, decided_at=now)` → 若关联 `StoreWorkflow` 则更新 `status='listed', status_changed_at=now` 并写入 `StoreWorkflowAudit` → 向 `desktop_governance.CapabilityCandidateRecord` 与 `CompetencyEvidenceRecord` 追加不可变发布事件。
2. **`verdict == "return_for_revision"`（退回修改）**：
   - 强制非空 `verdict_reason`（`10..2000` 字符，缺失返回 `422 VERDICT_REASON_REQUIRED`），不改变线上目录状态。
3. **`verdict == "not_undertaken"`（明确不予承接）**：
   - 强制非空 `boundary_reason`（`10..500` 字符，缺失返回 `422 BOUNDARY_REASON_REQUIRED`），锁定该候选版本不再进入上架流。
