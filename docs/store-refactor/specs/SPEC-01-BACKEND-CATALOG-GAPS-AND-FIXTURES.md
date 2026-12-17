# SPEC-01：后端六类资产目录、缺口反馈、Clean-Room 六维范围与合成夹具技术规格书

- **文档编号**: `STORE-REFACTOR-SPEC-01`
- **阶段**: Stage 2（`to-spec` · 生产编码与工单拆解基准）
- **上游依据**: `00-MASTER-PLAN.md`、`ADR-003`、`ADR-004`、`ADR-005`、`ADR-006`
- **适用代码域**:
  - `backend/models.py` & `backend/migrations/0024_store_v2_catalog_gaps_access.py`
  - `backend/desktop_governance/models.py` & `backend/desktop_governance/migrations/0002_ud04_capability_ledger.py`
  - `backend/store_operating_scope.py`（新建）
  - `backend/store_catalog.py`（兼容扩展） & `backend/store_v2_registry.py`（新建声明式六类资产注册表）
  - `backend/store_v2_serializers.py`（新建 `D04-05` 零泄漏序列化门禁）
  - `backend/store_v2_catalog_api.py` & `backend/store_v2_gaps_api.py`（新建 `/api/store/v1/catalog*` 与 `/api/store/v1/gaps/*`）
  - `backend/fixtures/store_synthetic_v1.json` & `backend/management/commands/load_store_synthetic_fixtures.py`（新建）

---

## 1. 存储分层与数据库增量迁移规格

### 1.1 声明式只读注册表 vs 持久化数据库模型边界裁决

为 100% 保持与既有 **20 个 `Store*` 模型**（`backend/models.py:561-921`，最新迁移 `0023_store_v13_voc_workflows`）的零破坏向后兼容，V2 采用**「代码内版本化声明式资产注册表 + 增量交互事实持久化表」**双层存储架构：

| 数据资产类别 | 权威承载载体 | 既有模型兼容策略 | 设计依据 |
| :--- | :--- | :--- | :--- |
| **8 条既有 `StoreWorkflow` 核心元数据** | DB `StoreWorkflow`（仅 `slug`、`status`、`name_zh`、`name_en`、`status_changed_at`）+ `backend/store_catalog.py`（`DETAILS`、`PRICES`） | **原表零字段删改**；`store_workflow_status_valid` CheckConstraint（`preparing \| listed`）原样保留。 | 保证 `/api/store/workflows`、`/mcp/v1`、`manage.py store_workflow_status` 与 `store_beta` 零回归。 |
| **6 类基础资产扩展目录 + 组合层预览（`3+50` 专家模板 + 3 套整包）** | `backend/store_v2_registry.py`（Git 版本化只读 Python 冻结字典，构建期通过 Schema 校验） | 对 `asset_kind="workflow"` 的 8 条资产通过 `slug` 关联读取 `StoreWorkflow`、`StoreBetaAccess` 与 `StoreTrialUse`；其余 5 类基础资产与组合包纯只读投影，不污染 `StoreWorkflow` 主表。 | 目录元数据随发版原子发布、天然只读、无需运行时 DDL 或后台富文本改写，彻底杜绝运行时配置漂移。 |
| **结构化能力缺口反馈与三态公开台账** | 新增 DB 表 `StoreGapFeedback`（`0024`） | 与筹备期工作流一键订阅表 `StoreDemandSignup` 并存：`StoreDemandSignup` 继续服务既有筹备工作流上线短信/邮件通知；`StoreGapFeedback` 承载三路分流后的 `unsupplied` 新缺口与三态台账。 | 满足 `client_request_id` 24h 幂等、弱网回执查询与 `accepted \| evaluating \| not_undertaken` 公开台账审计。 |
| **接入计划快照、宿主四态回执、事项引用绑定、退出工单与内部准入评审** | 新增 DB 表 `StoreAccessPlan`、`StoreAccessReceipt`、`StoreRunMatterBinding`、`StoreLifecycleExitTicket`、`StoreOfficialReviewRecord`（统一收敛于 `0024`） | 仅对 `BillingAccount`、`AUTH_USER_MODEL`、`StoreWorkflow`、`StoreRun` 建立 `on_delete=models.PROTECT` 外键引用，**不在既有 20 张表上新增非空列或修改现有约束**。 | 支持 M1/M2/M3 镜像秒级回滚而不触发旧代码 `IntegrityError`（详见 `SPEC-02`）。 |
| **`UD-04` 新增 3 实体（`DutySlot / CapabilityCandidate / CompetencyEvidence`）** | 控制面治理子应用 `backend/desktop_governance/` 独立迁移 `0002_ud04_capability_ledger.py` | 延续 `desktop_governance.0001_initial` 的 UUID 主键、`_choices()` 与 `desktop_*_unique` 命名规范，采用 **Append-Only 不可变表**；Store 域仅执行只读 `SELECT` 投影。 | 严守 `UD-04` 与 `WP-D03-01`「Store 不建第二企业经营状态账本」红线。 |

#### 8 条既有 `StoreWorkflow` 双态基线核对表（代码真源锁定）

| `slug` | 兼容别名 (`WORKFLOW_SLUG_ALIASES`) | `PRICES` | 执行器模块 (`store_runs.RUNNABLE`) | `declared_supply_state` 映射 |
| :--- | :--- | :--- | :--- | :--- |
| `content-review` | `industrial-content-audit` | `(10, True)` | 已接入（`store_review.py`，首单 `TRIAL_UNITS=5`） | `listed`/`beta` → `runnable`；`preparing` → `preparing` |
| `user-sentiment-analysis` | — | `(200, True)` | 已接入（`store_sentiment.py`，`<30` 条自动免计费解冻） | `listed`/`beta` → `runnable`；`preparing` → `preparing` |
| `data-collect` | `external-data-collection` | `(1, True)` | 已接入（`store_v13_executors.py`，`0` 有效记录免计费） | `listed`/`beta` → `runnable`；`preparing` → `preparing` |
| `ad-diagnosis` | — | `(200, True)` | 已接入（`store_v13_executors.py`，只读建议不改出价） | `listed`/`beta` → `runnable`；`preparing` → `preparing` |
| `voc-opportunity-insight` | — | `(200, True)` | 已接入（`store_v13_executors.py`，`<5` 条免计费） | `listed`/`beta` → `runnable`；`preparing` → `preparing` |
| `voc-nps-estimation` | — | `(150, True)` | 已接入（`store_v13_executors.py`，代理 NPS 置信区间） | `listed`/`beta` → `runnable`；`preparing` → `preparing` |
| `storyboard` | `product-storyboard` | `(300, True)` | **未接入**（不在 `RUNNABLE`/`QUOTABLE`，纯登记） | 恒为 `preparing`（`runtime_gate_state="not_executable"`） |
| `viral-remake` | `viral-video-replication` | `(300, True)` | **未接入**（不在 `RUNNABLE`/`QUOTABLE`，纯登记） | 恒为 `preparing`（`runtime_gate_state="not_executable"`） |

---

### 1.2 `backend/migrations/0024_store_v2_catalog_gaps_access.py` 精确 Django 模型 DDL

依赖声明：`dependencies = [('backend', '0023_store_v13_voc_workflows'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]`。以下 6 个模型追加定义于 `backend/models.py` 末尾（`StoreAppealMaterial` 之后），类名与现有 20 个 `Store*` 模型零冲突：

```python
class StoreGapFeedback(models.Model):
    """结构化能力缺口反馈与三态公开台账（仅接收 gap_route='unsupplied' 且零企业私有数据）。"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    feedback_number = models.CharField(max_length=24, unique=True)  # 格式: GAP-YYYYMMDD-XXXX
    client_request_id = models.UUIDField()
    actor_scope_hash = models.CharField(max_length=64)  # salted_hmac('store-gap-actor-v1', user_id 或 client_ip)
    idempotency_day = models.DateField()  # UTC 日期桶，配合 24h 窗口幂等核验
    payload_sha256 = models.CharField(max_length=64)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                             on_delete=models.PROTECT, related_name='store_gap_feedbacks')
    account = models.ForeignKey(BillingAccount, null=True, blank=True,
                                on_delete=models.PROTECT, related_name='store_gap_feedbacks')
    gap_route = models.CharField(max_length=16, default='unsupplied',
                                 choices=[('unsupplied', 'unsupplied')])
    attach_enterprise_data = models.BooleanField(default=False)
    asset_kind = models.CharField(
        max_length=24,
        choices=[(v, v) for v in ('workflow', 'workbench', 'skill', 'knowledge_base',
                                  'extension_package', 'tool_service', 'bundle')],
    )
    business_domain = models.CharField(max_length=40)
    scenario_title = models.CharField(max_length=120)
    expected_outcome = models.TextField()  # 服务端限制 10..1000 字符，已过脱敏正则门禁
    expected_deliverable = models.CharField(max_length=240, blank=True, default='')
    operating_scope_json = models.JSONField(default=dict)
    operating_scope_sha256 = models.CharField(max_length=64)
    source_search_query = models.CharField(max_length=120, blank=True, default='')
    registry_state = models.CharField(
        max_length=20, default='evaluating',
        choices=[(v, v) for v in ('accepted', 'evaluating', 'not_undertaken')],
    )
    public_visible = models.BooleanField(default=False)
    public_title_zh = models.CharField(max_length=120, blank=True, default='')
    public_title_en = models.CharField(max_length=160, blank=True, default='')
    public_summary_zh = models.CharField(max_length=500, blank=True, default='')
    public_summary_en = models.CharField(max_length=600, blank=True, default='')
    boundary_reason = models.CharField(max_length=500, blank=True, default='')
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.PROTECT, related_name='+')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['client_request_id', '-created_at'], name='store_gap_client_req_idx'),
            models.Index(fields=['public_visible', 'registry_state', '-updated_at'], name='store_gap_registry_idx'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['actor_scope_hash', 'client_request_id'],
                name='store_gap_actor_client_req_unique',
            ),
            models.CheckConstraint(
                condition=models.Q(gap_route='unsupplied'),
                name='store_gap_route_unsupplied_only',
            ),
            models.CheckConstraint(
                condition=models.Q(attach_enterprise_data=False),
                name='store_gap_no_enterprise_data',
            ),
            models.CheckConstraint(
                condition=~models.Q(registry_state='not_undertaken') | ~models.Q(boundary_reason=''),
                name='store_gap_not_undertaken_requires_reason',
            ),
        ]
```

> [!NOTE]
> `0024_store_v2_catalog_gaps_access.py` 中同批创建的 `StoreAccessPlan`、`StoreAccessReceipt`、`StoreRunMatterBinding`、`StoreLifecycleExitTicket`、`StoreOfficialReviewRecord` 5 张表的完整字段 DDL 详见 [`SPEC-02` §1～§4](SPEC-02-BACKEND-TRIAL-ACCESS-AND-OFFICIAL.md)，6 张新表在同一次迁移事务内原子建表，全部遵循 `sage_migrate` 建表、`sage_runtime` 仅 DML 的生产数据库权限边界（`tests/docker-audit.py:700-721`）。

---

### 1.3 `UD-04` 三实体在 `desktop_governance` 域下的 Append-Only 建模边界规格

经核对 `backend/desktop_governance/models.py:1-256` 与 `0001_initial.py`，现有 10 个模型为：
`ConnectorConnection`、`KnowledgeBase`、`KnowledgeResource`、`GovernanceDepartment`、`DepartmentMember`、`DepartmentDomainMember`、`BusinessScenarioMember`、`WorkflowRef`、`OperationRecord`、`OperationStep`。

为对齐 `WP-D03-01` 与 `ADR-005`，新增 `backend/desktop_governance/migrations/0002_ud04_capability_ledger.py`，严格沿用 `desktop_governance` 既有命名契约（UUID 主键、`account = ForeignKey('backend.BillingAccount', on_delete=models.PROTECT)`、`BUSINESS_DOMAINS` 8 大中文业务域枚举、`desktop_<entity>_unique` 约束命名）：

1. **`DutySlotEvent`（职责槽位不可变事件流 · 控制面专属）**：
   - 字段：`id` (UUID PK)、`account` (FK `BillingAccount`, `PROTECT`, `related_name='desktop_duty_slot_events'`)、`slot_id` (UUID, 槽位聚合根标识)、`sequence_no` (PositiveIntegerField)、`business_domain_id` (`choices=_choices(BUSINESS_DOMAINS)`)、`event_type` (`slot_defined | candidate_bound | candidate_unbound | slot_retired`)、`operating_scope_json` (JSONField)、`operating_scope_sha256` (CharField(64))、`bound_candidate_ref` (CharField(80), blank=True)、`prev_event_hash` (CharField(64))、`event_hash` (CharField(64), unique=True)、`actor_user` (FK `AUTH_USER_MODEL`, `PROTECT`, `related_name='+'`)、`occurred_at` (DateTimeField, `auto_now_add=True`)。
   - 唯一约束：`UniqueConstraint(fields=['account', 'slot_id', 'sequence_no'], name='desktop_duty_slot_seq_unique')`。
2. **`CapabilityCandidateRecord`（能力候选准入版本快照 · Append-Only）**：
   - 字段：`id` (UUID PK)、`candidate_ref` (CharField(80), 格式 `<asset_kind>:<slug>@<solution_release_version>`)、`asset_kind` (CharField(24))、`slug` (CharField(64))、`capability_standard_version` (CharField(32))、`solution_release_version` (CharField(32))、`engine_interface_version` (CharField(32))、`admission_state` (`draft | verified | published | superseded | withdrawn`)、`manifest_sha256` (CharField(64))、`published_review_ref` (CharField(32), 软引用 `StoreOfficialReviewRecord.review_number`)、`recorded_at` (DateTimeField, `auto_now_add=True`)。
   - 唯一约束：`UniqueConstraint(fields=['candidate_ref', 'admission_state'], name='desktop_capability_candidate_state_unique')`。
3. **`CompetencyEvidenceRecord`（胜任力核验证据不可变账本 · Append-Only）**：
   - 字段：`id` (UUID PK)、`candidate_ref` (CharField(80))、`evidence_kind` (`d64_synthetic_benchmark | a6_compliance_audit | schema_abi_contract | d04_05_redaction_proof`)、`verdict` (`passed | failed | undetermined`)、`artifact_sha256` (CharField(64))、`public_summary_zh` (CharField(300))、`public_summary_en` (CharField(360))、`verifier_role` (CharField(40))、`recorded_at` (DateTimeField, `auto_now_add=True`)。
   - 唯一约束：`UniqueConstraint(fields=['candidate_ref', 'evidence_kind', 'artifact_sha256'], name='desktop_competency_evidence_unique')`。

**不可变性与分域硬边界（强制落码）**：
- **Append-Only 双锁**：上述 3 个模型统一继承 `ImmutableGovernanceModel`（`QuerySet.update/delete/bulk_update` 抛出 `ValueError('IMMUTABLE_GOVERNANCE_LEDGER')`；`save()` 在 `not self._state.adding` 时拒绝执行），且 `0002_ud04_capability_ledger.py` 为三张表注入 PostgreSQL `BEFORE UPDATE OR DELETE` 触发器 `desktop_gov_immutable_guard()`。
- **Store 单向只读铁律**：`backend/store*.py` 严禁 import `DutySlotEvent.objects.create`，亦严禁根据 Web Store 操作直接写入企业职责任命；`GET /api/store/v1/catalog*` 仅只读查询 `CapabilityCandidateRecord(admission_state='published')` 与 `CompetencyEvidenceRecord` 的公开脱敏摘要。

---

## 2. `WP-D01-06` 原生 Clean-Room `OperatingScope` 校验器规格

### 2.1 模块路径与零依赖铁律
- **文件路径**: `backend/store_operating_scope.py`
- **允许导入模块**: 仅限 Python 3.12 标准库 `dataclasses`、`datetime`、`hashlib`、`json`、`re`、`typing`。
- **Clean-Room 铁律**: 严禁以任何形式出现或关联外部历史系统标识符（详见 `SPEC-04` §4.2 禁词断路器）。

### 2.2 六维元组数据结构与字符白名单校验规则

```python
from dataclasses import dataclass
from typing import Literal

ALLOWED_CHANNELS: tuple[str, ...] = (
    'amazon', 'shopify', 'tiktok_shop', 'meta_ads',
    'tiktok_ads', 'google_ads', 'youtube', 'instagram', 'reddit',
)
PERIOD_MODES: tuple[str, ...] = ('unbounded', 'rolling_days', 'date_range')

@dataclass(frozen=True, slots=True)
class ScopePeriod:
    mode: Literal['unbounded', 'rolling_days', 'date_range']
    days: int | None = None          # mode == 'rolling_days' 时必填, 1 <= days <= 366
    start_date: str | None = None    # mode == 'date_range' 时必填, YYYY-MM-DD
    end_date: str | None = None      # mode == 'date_range' 时必填, YYYY-MM-DD 且 start_date <= end_date

@dataclass(frozen=True, slots=True)
class OperatingScope:
    schema_version: Literal['1.0']
    brand: Literal['*'] | tuple[str, ...]
    market: Literal['*'] | tuple[str, ...]
    channel: Literal['*'] | tuple[str, ...]
    product: Literal['*'] | tuple[str, ...]
    period: ScopePeriod
    campaign: Literal['*', 'none'] | tuple[str, ...]
```

#### 六维字段逐项校验矩阵（任一不满足立即抛出 `OperatingScopeValidationError(field, reason_code, message)`，HTTP 映射 `422 INVALID_OPERATING_SCOPE`）

| 维度键名 | 允许类型与基数上限 | 元素级白名单正则 / 枚举规则 | 归一化行为 |
| :--- | :--- | :--- | :--- |
| `schema_version` | 必填字符串，固定常量 `"1.0"` | `value == "1.0"` | 保持 `"1.0"` |
| `brand` | `"*"` 或非空 `list[str]`（`1..50` 项，无重复） | `^[a-z0-9][a-z0-9_-]{1,63}$`（全小写 ASCII 品牌代号） | 数组按 ASCII 升序去重排序转 `tuple` |
| `market` | `"*"` 或非空 `list[str]`（`1..60` 项，无重复） | `^[A-Z]{2}$` 且属于 ISO-3166-1 alpha-2 标准国家/地区码白名单（含 `US`, `CA`, `MX`, `GB`, `DE`, `FR`, `IT`, `ES`, `NL`, `SE`, `PL`, `JP`, `KR`, `AU`, `SG`, `MY`, `TH`, `VN`, `PH`, `ID`, `AE`, `SA`, `BR` 等） | 大写升序排序转 `tuple` |
| `channel` | `"*"` 或非空 `list[str]`（`1..9` 项，无重复） | 必须属于 `ALLOWED_CHANNELS` 9 项标准枚举 | 升序排序转 `tuple` |
| `product` | `"*"` 或非空 `list[str]`（`1..200` 项，无重复） | `^[A-Za-z0-9][A-Za-z0-9_./:-]{1,119}$`；在合成测试/缺口提报场景额外叠加 `\bB0[A-Z0-9]{8}\b` 拦截 | 去除首尾空白后升序排序转 `tuple` |
| `period` | `dict`（严禁未知键） | • `mode="unbounded"`：禁止传 `days`/`start_date`/`end_date`<br>• `mode="rolling_days"`：必填整数 `days`（非 `bool`，`1 <= days <= 366`），禁止传起止日期<br>• `mode="date_range"`：必填合法日历 `start_date`、`end_date`（`date.fromisoformat` 校验通过且 `start_date <= end_date`，跨度 `<= 732` 天），禁止传 `days` | 构造冻结 `ScopePeriod` |
| `campaign` | `"*"`、`"none"` 或非空 `list[str]`（`1..100` 项，无重复） | 数组项匹配 `^[A-Za-z0-9][A-Za-z0-9_.:-]{1,79}$`，禁止同时将 `"*"` 或 `"none"` 混入数组 | 数组按升序排序转 `tuple` |

- **未知顶层键门禁**：若输入 `dict` 含有上述 7 个键以外的任何键（`set(raw.keys()) != REQUIRED_KEYS`），立即拒绝并返回 `reason_code="UNKNOWN_OR_MISSING_DIMENSION"`。

### 2.3 核心纯函数接口签名

1. `validate_operating_scope(raw: dict, *, forbid_real_asin: bool = False) -> OperatingScope`
2. `serialize_operating_scope(scope: OperatingScope) -> dict`（将 `tuple` 还原为有序 JSON `list`，剔除 `period` 中值为 `None` 的可选键）
3. `canonical_scope_hash(scope: OperatingScope) -> str`（对 `json.dumps(serialize_operating_scope(scope), sort_keys=True, separators=(',', ':'))` 计算 `SHA-256` 64 位小写十六进制摘要）
4. `is_subscope(requested: OperatingScope, granted: OperatingScope) -> bool`：
   - 集合维（`brand / market / channel / product / campaign`）：`granted == '*'` 为全集通配；`campaign == 'none'` 仅被 `'*'` 或 `'none'` 包含；否则要求 `set(requested).issubset(set(granted))`。
   - 时间维（`period`）：`granted.mode == 'unbounded'` 包含一切；同为 `rolling_days` 要求 `requested.days <= granted.days`；同为 `date_range` 要求 `granted.start_date <= requested.start_date` 且 `requested.end_date <= granted.end_date`；跨模式（如 `rolling_days` vs 固定 `date_range`）保守返回 `False`，强制显式对齐周期模式。
5. `diff_operating_scope(previous: OperatingScope, target: OperatingScope) -> dict`：返回 `{"expanded_dimensions": [...], "narrowed_dimensions": [...], "is_expansion": bool}`，供 `SPEC-02` 版本升级与扩权检测直接调用。

---

## 3. 六类资产声明式 Catalog API 规格

### 3.1 端点定义与鉴权策略

| 端点 | HTTP 方法 | 鉴权要求 | 查询参数白名单 | 响应缓存头 |
| :--- | :--- | :--- | :--- | :--- |
| `/api/store/v1/catalog` | `GET` | 匿名可读；已登录且有活跃 `BillingAccount` 时自动叠加租户 `StoreBetaAccess`、`trial_available` 与 `workspace_reuse` 比对 | `lang` (`zh\|en`, 默认 `zh`), `kind` (6 类基础资产或 `bundle\|role_template\|all`), `domain`, `state` (`runnable\|preparing\|explicit_gap`), `q` (`<=80` 字符), `perspective` (`seller\|internal_trace`, 默认 `seller`) | `Cache-Control: no-store` |
| `/api/store/v1/catalog/<str:slug>` | `GET` | 同上（支持 `WORKFLOW_SLUG_ALIASES` 自动解析并在 `canonical_slug` 返回标准 slug） | `lang` (`zh\|en`), `perspective` (`seller\|internal_trace`) | `Cache-Control: no-store` |

### 3.2 六类基础资产 + 组合层预览全量覆盖矩阵

`backend/store_v2_registry.py` 必须完整登记以下 **6 类基础资产**与**2 类组合层预览**：

1. **6 类基础资产（`asset_kind` 枚举）**：
   - `workflow`（工作流）：完整纳入现有 8 条 `StoreWorkflow`（6 条已接执行器 + 2 条筹备期）+ 显式缺口占位项（如跨站点自动调价只读复盘工作流 `explicit_gap`）。
   - `workbench`（专业工作台）：如 `creative-compliance-workbench`（商品视觉合规审核台）、`voc-evidence-workbench`（评论证据编码工作台）。
   - `skill`（原子技能）：如 `safety-distance-measure`（画面安全距离测算技能）、`review-topic-clustering`（公开评论主题聚类技能）、`proxy-nps-confidence`（代理 NPS 置信区间测算技能）。
   - `knowledge_base`（官方知识包 · 对齐 `desktop_governance` `scope='sage_pack'`）：如 `platform-general-compliance-pack`（平台通用图文合规规则包）、`ad-diagnosis-methodology-pack`（出海广告归因诊断方法包）。
   - `extension_package`（扩展增强包）：如 `category-rubric-maternity-baby`（母婴喂养品类审核规则扩展包）、`multi-market-locale-glossary`（美德日多站点禁用宣称词表扩展包）。
   - `tool_service`（受控工具服务）：如 `public-review-collector-service`（公开电商评论只读采集服务）、`store-remote-mcp-gateway`（Sage Store 远程 MCP 11 工具接入服务）。
2. **组合层预览（`composition_previews`，仅只读展示与生成声明式 `AccessPlan` 草案）**：
   - **`role_templates`（`3+50` 专家职责模板预览）**：直接消费 `src/data/sage-catalog.js` 已冻结的 8 大业务域 50 位专业数字员工 + 3 位总控协调角色（共 53 席位），映射其推荐装载的 `workflow / skill / knowledge_base` 组合（零内部代号暴露）。
   - **`solution_bundles`（3 套场景整包预览）**：
     1. `bundle-growth-acceleration`（**增长提效整包** · 聚合 `ad-diagnosis` + `data-collect` + `ad-diagnosis-methodology-pack`）；
     2. `bundle-new-product-launch`（**新品上市整包** · 聚合 `voc-opportunity-insight` + `content-review` + `storyboard` [筹备标注] + `platform-general-compliance-pack`）；
     3. `bundle-new-market-entry`（**新市场开拓整包** · 聚合 `user-sentiment-analysis` + `voc-nps-estimation` + `multi-market-locale-glossary`）。

### 3.3 Catalog 详情与列表项完整 JSON Schema

```json
{
  "authenticated": true,
  "account_id": "00000000-0000-4000-8000-000000000101",
  "perspective": "seller",
  "summary_counts": {
    "total": 20,
    "by_kind": {
      "workflow": 8,
      "workbench": 2,
      "skill": 3,
      "knowledge_base": 2,
      "extension_package": 2,
      "tool_service": 3
    },
    "by_supply_state": { "runnable": 12, "preparing": 6, "explicit_gap": 2 }
  },
  "composition_previews": {
    "specialist_architecture": {
      "orchestrator_count": 3,
      "specialist_count": 50,
      "domain_count": 8,
      "domains": [
        { "domain_id": "产品与创新", "label": "产品与创新", "specialist_count": 7, "recommended_asset_slugs": ["voc-opportunity-insight", "voc-nps-estimation", "user-sentiment-analysis"] }
      ]
    },
    "solution_bundles": [
      {
        "bundle_slug": "bundle-new-product-launch",
        "title": "新品上市合规与洞察整包",
        "scenario_tag": "新品冷启动",
        "summary": "串联品类机会洞察、商品主图合规预审与平台通用规则包，识别上新风险。",
        "included_assets": ["voc-opportunity-insight", "content-review", "platform-general-compliance-pack"],
        "optional_preparing_assets": ["storyboard"],
        "declared_supply_state": "runnable"
      }
    ]
  },
  "items": [
    {
      "slug": "content-review",
      "canonical_slug": "content-review",
      "aliases": ["industrial-content-audit"],
      "asset_kind": "workflow",
      "name": "工业级内容审核",
      "name_zh": "工业级内容审核",
      "name_en": "Industrial-grade content review",
      "summary": "按设计规范和合规规则审核商品或场景图片：测量安全距离并逐项给出是否符合。",
      "capability_graph": {
        "l1_domain": "产品与创新",
        "l2_value_stream": "商品图文上新与合规风控",
        "l3_capability_group": "多模态视觉与宣称规则核验",
        "l4_atomic_unit": "单张商品图/场景图多维规则逐项审查"
      },
      "versions": {
        "capability_standard_version": "1.2.0",
        "solution_release_version": "1.3.0",
        "engine_interface_version": "mcp-review-v1"
      },
      "pricing": {
        "billing_mode": "per_outcome_unit",
        "unit_label": "每张图一份审核报告",
        "unit_price_credits": 10,
        "price_placeholder": true,
        "display_text": "10 credits / 图（占位价）",
        "counts_as": "一张审核完成的图的报告",
        "not_charged_rules": "图片无法读取、格式不支持或超过 20 MB；图里没有可审核的内容；审核出错或被取消；一条规则都没能审。标“不合格 · 未计费”。",
        "trial_units": 5,
        "trial_available": true,
        "appeal_policy": "交付后 3 天内在结果页申诉，2 个工作日内答复"
      },
      "supported_operating_scope": {
        "channels": ["amazon", "shopify", "tiktok_shop"],
        "markets": "*",
        "max_permission_tier": "read_only"
      },
      "dependencies": {
        "all": [
          { "asset_kind": "knowledge_base", "slug": "platform-general-compliance-pack", "min_version": "1.0.0" },
          { "asset_kind": "workbench", "slug": "creative-compliance-workbench", "min_version": "1.0.0" }
        ],
        "one": [
          { "asset_kind": "tool_service", "slug": "web-direct-upload-channel", "label": "网页直接上传图片（≤20MB）" },
          { "asset_kind": "tool_service", "slug": "store-remote-mcp-gateway", "label": "外部 AI 工具远程 MCP 调用" }
        ],
        "optional": [
          { "asset_kind": "extension_package", "slug": "category-rubric-maternity-baby", "min_version": "1.0.0" }
        ]
      },
      "workspace_reuse": {
        "evaluated": true,
        "reused_count": 1,
        "delta_count": 1,
        "items": [
          { "slug": "platform-general-compliance-pack", "asset_kind": "knowledge_base", "status": "reused_in_workspace", "source": "sage_pack_builtin" },
          { "slug": "content-review", "asset_kind": "workflow", "status": "delta_new_mount", "source": "access_plan_required" }
        ]
      },
      "declared_supply_state": "preparing",
      "legacy_workflow_status": "preparing",
      "runtime_gate_state": "degraded_sample_only",
      "gates_7d": [
        {
          "dimension": "mounted",
          "order": 1,
          "state": "blocked",
          "blocker_reason": "当前工作区尚未收到桌面端挂载回执（支持先在网页查看合成样例）。",
          "owner_role": "workspace_admin",
          "remediation_action": {
            "action_code": "CREATE_ACCESS_PLAN",
            "label_zh": "生成桌面接入计划",
            "label_en": "Create desktop access plan",
            "target_route": "/store/access/?slug=content-review"
          }
        },
        { "dimension": "authorized", "order": 2, "state": "passed", "blocker_reason": null, "owner_role": null, "remediation_action": null },
        { "dimension": "scoped", "order": 3, "state": "passed", "blocker_reason": null, "owner_role": null, "remediation_action": null },
        { "dimension": "quota_ready", "order": 4, "state": "passed", "blocker_reason": null, "owner_role": null, "remediation_action": null },
        { "dimension": "engine_ready", "order": 5, "state": "passed", "blocker_reason": null, "owner_role": null, "remediation_action": null },
        { "dimension": "compliance_ready", "order": 6, "state": "passed", "blocker_reason": null, "owner_role": null, "remediation_action": null },
        {
          "dimension": "available",
          "order": 7,
          "state": "blocked",
          "blocker_reason": "该工作流当前处于筹备期且账户未在受控内测名单，暂不开放实时计费运行。",
          "owner_role": "account_owner",
          "remediation_action": {
            "action_code": "REGISTER_DEMAND_OR_TRIAL_SAMPLE",
            "label_zh": "查看合成样例或登记上架通知",
            "label_en": "Preview synthetic sample or register interest",
            "target_route": "/store/trial/?slug=content-review"
          }
        }
      ],
      "deliverable_anatomy": {
        "synthetic": true,
        "fixture_ref": "SYN0000101",
        "benchmark_states": [
          {
            "verdict_state": "non_compliant_with_clause",
            "badge_label_zh": "不符合 · 引用条款",
            "badge_label_en": "Non-compliant · Clause cited",
            "clause_code": "GEN-SAFE-DIST-04",
            "clause_title": "主视觉主体距画布边缘安全留白不低于 6%",
            "evidence_excerpt": "合成样本图顶部标题距上边缘仅 2.1%（17px/800px），易在移动端缩略裁切时遮挡。",
            "billing_effect": "计入有效审核结果单元"
          },
          {
            "verdict_state": "compliant",
            "badge_label_zh": "符合",
            "badge_label_en": "Compliant",
            "clause_code": "GEN-CLAIM-ABS-01",
            "clause_title": "绝对化与医疗暗示禁用词核查",
            "evidence_excerpt": "画面文本共检出 4 处功能描述，均未命中绝对化或医疗功效禁止词表。",
            "billing_effect": "计入有效审核结果单元（报告正文汇总为“未发现问题”）"
          },
          {
            "verdict_state": "cannot_judge_missing_input",
            "badge_label_zh": "无法判断 · 缺输入未计费",
            "badge_label_en": "Undetermined · Missing input (not charged)",
            "clause_code": "GEN-CERT-MARK-02",
            "clause_title": "包装背标认证标识清晰度核查",
            "evidence_excerpt": "上传样本仅含正面主图且局部像素低于 48px，缺少背标特写输入，诚实标注无法判断，绝不臆测。",
            "billing_effect": "若整图无任何可判定规则，自动标“不合格 · 未计费”并释放预占 credits"
          }
        ]
      }
    }
  ]
}
```

### 3.4 双态门禁与 7 维门禁灯（`mounted..available`）服务端计算真值表

#### 3.4.1 `declared_supply_state` vs `runtime_gate_state` 正交判定

1. **`declared_supply_state`（目录供给声明态）**：
   - 若资产在注册表中标为显式缺口占位 → `'explicit_gap'`；
   - 若关联 `StoreWorkflow`：调用 `store_runs.access(account, workflow_row)`（`store_runs.py:190-196`），结果为 `'listed'` 或 `'beta'` → `'runnable'`；结果为 `'preparing'` → `'preparing'`；
   - 若为非 `workflow` 声明式资产（`skill / knowledge_base / workbench / extension_package / tool_service`）：直接取注册表冻结值（`'runnable'` 或 `'preparing'`）。
2. **`runtime_gate_state`（运行时门禁实态）**：
   - 若 `declared_supply_state == 'explicit_gap'` 或（`asset_kind == 'workflow'` 且 `slug not in store_runs.RUNNABLE`）或 `asset_kind in ('knowledge_base', 'extension_package')` → `'not_executable'`；
   - 若 `asset_kind == 'workflow'` 且 `slug in store_runs.RUNNABLE`：
     - 检查底层执行器配置就绪度 `_executor_configured(slug)`：
       - `'content-review'` → `store_review.configured()`
       - `'user-sentiment-analysis'` → `store_sentiment.configured()`
       - `V13_SLUGS` 4 项 → `store_v13_executors.configured(slug)`
     - 若 `declared_supply_state == 'preparing'` 或 `not _executor_configured(slug)` → `'degraded_sample_only'`（前端严禁亮绿灯，仅开放 `D-64` 合成样例试跑）；
     - 若已登录账户触发日配额耗尽（`daily_used` 达上限）或非试用且非 `beta` 且 `funding['available'] == '0'` → `'blocked_prerequisite'`；
     - 其余全部满足 → **`'ready'`**（唯一允许前端点亮 `success` 绿色运行就绪灯的状态）。

#### 3.4.2 7 维门禁数组（严格固定顺序 1～7，未过门项必填修复三要素）

| 序号 | `dimension` | `state` 枚举 (`passed \| blocked \| pending \| not_applicable`) | 判定数据源 | 未过门时的 `(owner_role, action_code, target_route)` |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `mounted` | 已收到该资产 `StoreAccessReceipt(overall_state='succeeded')` 或属内置 `sage_pack` 为 `passed`；有 `pending` 回执为 `pending`；否则 `blocked` | `StoreAccessReceipt` / `WorkflowRef` | `workspace_admin`, `CREATE_ACCESS_PLAN`, `/store/access/?slug=<slug>` |
| 2 | `authorized` | 无需外部连接器或所需 `ConnectorConnection(auth_state='authorized', permission_tier='read_only')` 满足为 `passed`，否则 `blocked` | `desktop_governance.ConnectorConnection` | `workspace_admin`, `AUTHORIZE_READONLY_CONNECTOR`, `/store/access/?slug=<slug>#connectors` |
| 3 | `scoped` | 资产支持默认通配 `OperatingScope` 且与已挂载知识库/连接器范围无越界冲突为 `passed`，否则 `blocked` | `store_operating_scope.is_subscope` | `workspace_admin`, `ADJUST_OPERATING_SCOPE`, `/store/access/?slug=<slug>#scope` |
| 4 | `quota_ready` | 匿名态为 `pending`；登录态下 `beta`、`trial_available` 或 `Fraction(funding.available) >= unit_price` 且日限额未满为 `passed`，否则 `blocked` | `store_runs.funding` + `daily_used` | `billing_admin`, `CHECK_QUOTA_AND_ENTITLEMENTS`, `/store/entitlements/` |
| 5 | `engine_ready` | 非线上执行型资产为 `not_applicable`；`slug in RUNNABLE` 且 `_executor_configured(slug)` 为 `passed`，否则 `blocked` | `store_review` / `store_sentiment` / `store_v13_executors` | `platform_ops`, `PREVIEW_SYNTHETIC_SAMPLE`, `/store/trial/?slug=<slug>` |
| 6 | `compliance_ready` | 符合只读权限上限、外发草稿接入 A6 律衡 `StoreDraft` 门禁且无高危写穿透为 `passed`，否则 `blocked` | 注册表合规元数据 + `store_drafts` | `platform_ops`, `VIEW_COMPLIANCE_BOUNDARY`, `/store/detail/?slug=<slug>#boundaries` |
| 7 | `available` | 前 6 项均非 `blocked` 且 `declared_supply_state == 'runnable'` 为 `passed`；否则 `blocked` | 聚合门禁与 `declared_supply_state` | `account_owner`, `REGISTER_DEMAND_OR_GAP`, `/store/gap/`（或 `/store/trial/?slug=<slug>`） |

### 3.5 `D04-05` 与 `store-ui.cjs` 零泄漏序列化门禁（`backend/store_v2_serializers.py`）

1. **物理白名单剥离**：
   - 注册表中内部架构追溯字段统一存放在独立的 `_internal_trace_meta` 私有键下。
   - 当请求未携带 `perspective=internal_trace`（默认 `perspective='seller'`）时，序列化函数**直接跳过 `_internal_trace_meta`**，响应 JSON 中物理不存在 `trace_meta` 键。
   - 当请求显式传入 `?perspective=internal_trace` 时：
     - 若 `not (request.user.is_authenticated and request.user.is_staff)` → **直接返回 `403 STAFF_PERMISSION_REQUIRED`**（绝不静默降级混淆权限预期）；
     - 若校验通过 → 输出 `trace_meta` 并强制附加响应头 `Cache-Control: private, no-store`、`Vary: Cookie`。
2. **出站字节流递归消毒断言器（`assert_seller_payload_clean(payload)`）**：
   所有 `perspective='seller'` 的 JSON 响应在 `JsonResponse` 构造前必须通过以下正则黑名单扫描（覆盖所有 key 与 string value）：
   ```python
   FORBIDDEN_SELLER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
       ('INTERNAL_ST_CODE', re.compile(r'\bST-[A-Z0-9-]+\b')),
       ('INTERNAL_DOMAIN_CODE', re.compile(r'\bD(?:0[1-9]|10)(?:-[A-Z0-9-]+)?\b')),
       ('INTERNAL_SCN_CODE', re.compile(r'\bSCN-[A-Z0-9-]+\b')),
       ('INTERNAL_BVS_CODE', re.compile(r'\bBVS-[A-Z0-9-]+\b')),
       ('INTERNAL_KB_TIER_CODE', re.compile(r'\bK[0-8](?:-[A-Z0-9-]+)?\b')),
       ('INTERNAL_WP_CODE', re.compile(r'\bWP-[A-Z0-9-]+\b')),
       ('INTERNAL_AGENT_ORIGIN', re.compile(r'\b(?:SV-Agent|AD[\s_-]?Agent|AD-Growth|paper_to_skills)\b', re.I)),
       ('INTERNAL_LEDGER_KEY', re.compile(r'\b(?:cost_micros|execution_ledger)\b', re.I)),
   )
   ```
   - 在 `SAGE_ENV in ('development', 'test')` 下，任一正则命中直接抛出 `AssertionError(f'D04_05_LEAK:{rule_name}')`；在 `production` 下移除命中字段并记录 `sage.security` 告警日志（不打印原始敏感值）。

---

## 4. 缺口反馈与三态公开台账 API 规格

### 4.1 端点总表

| 端点 | 方法 | 鉴权与限流 | 用途 |
| :--- | :--- | :--- | :--- |
| `/api/store/v1/gaps/feedback` | `POST` | 登录用户或匿名同源访客（均需有效 CSRF Token `X-CSRFToken`；登录态若带 `X-Billing-Account` 校验活跃账户一致性；限流 `30 次 / 小时 / actor_scope_hash`） | 提报未供给能力缺口（24h 幂等） |
| `/api/store/v1/gaps/feedback/<uuid:client_request_id>` | `GET` | 仅限同一 `actor_scope_hash`（同一登录 `user.pk` 或同一匿名会话绑定 `login_binding`）只读核验近 24h 内提交回执；跨主体查询统一返回 `404 GAP_RECEIPT_NOT_FOUND` | 弱网超时 `UNKNOWN_PENDING_VERIFY` 态无副作用回执核验 |
| `/api/store/v1/gaps/registry` | `GET` | 公开只读（`?lang=zh\|en&state=all\|accepted\|evaluating\|not_undertaken&offset=0`） | 查询经人工脱敏审核公开（`public_visible=True`）的三态缺口台账 |

### 4.2 `POST /api/store/v1/gaps/feedback` 请求 Schema 与四道服务端硬守卫

#### 请求 JSON Schema
```json
{
  "client_request_id": "9f8c2a10-6b4e-4d1f-8a2b-112233445566",
  "gap_route": "unsupplied",
  "attach_enterprise_data": false,
  "asset_kind": "workflow",
  "business_domain": "渠道经营",
  "scenario_title": "多站点退货原因公开评价对比周报",
  "expected_outcome": "希望基于公开退货评论汇总尺码偏大与包装破损占比，给出包装改良优先级建议。",
  "expected_deliverable": "Markdown 诊断摘要 + 主题聚类 CSV",
  "operating_scope": {
    "schema_version": "1.0",
    "brand": "*",
    "market": ["US", "DE"],
    "channel": ["amazon", "shopify"],
    "product": ["[REDACTED_PRODUCT]"],
    "period": { "mode": "rolling_days", "days": 30 },
    "campaign": "none"
  },
  "source_search_query": "退货原因周报"
}
```

#### 四道服务端执行顺序与错误契约

1. **守卫 1 · 三路分流服务端锁（`gap_route`）**：
   - `gap_route` 允许接收枚举 `'unsupplied' | 'unconnected' | 'missing_input'` 以便返回精确分流指引，但**仅 `'unsupplied'` 允许入库**：
     - 若 `gap_route == 'unconnected'`（平台已有该能力，仅当前工作区未接入）→ 返回 `422 ROUTE_NOT_ELIGIBLE`：
       `{"error": {"code": "ROUTE_NOT_ELIGIBLE", "message": "该能力已在目录供给中，请直接生成桌面接入计划。", "recommended_route": "/store/access/"}, "request_id": "..."}`
     - 若 `gap_route == 'missing_input'`（已有能力，仅当前缺少输入材料）→ 返回 `422 ROUTE_NOT_ELIGIBLE`（`recommended_route: "/store/trial/"`）。
2. **守卫 2 · 零私有数据锁（`attach_enterprise_data`）**：
   - `type(data.get('attach_enterprise_data')) is not bool or data['attach_enterprise_data'] is not False` → 立即返回 `422 ENTERPRISE_DATA_FORBIDDEN`（拒绝任何企图上传店铺私密报文、订单明细或附件的请求）。
3. **守卫 3 · PII / 真实 ASIN / 密钥正则拦截器（`SANITIZATION_FAILED`）**：
   对 `scenario_title`、`expected_outcome`、`expected_deliverable`、`source_search_query` 及 `operating_scope.product / campaign` 逐字段执行以下正则扫描：

   | 规则标识 `rule` | 拦截正则（Python `re`） | 推荐占位符 `placeholder` |
   | :--- | :--- | :--- |
   | `REAL_AMAZON_ASIN` | `(?i)\bB0[A-Z0-9]{8}\b` | `[REDACTED_ASIN]` |
   | `API_SECRET_OR_TOKEN` | `(?i)(?:\bsk-[a-z0-9_-]{8,}\b|\bBearer\s+[A-Za-z0-9._~+/=-]{12,}\b|\bAKIA[0-9A-Z]{16}\b)` | `[REDACTED_KEY]` |
   | `EMAIL_ADDRESS` | `\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b` | `[REDACTED_EMAIL]` |
   | `PHONE_NUMBER` | `(?<!\w)(?:\+?86[-\s]?)?1[3-9]\d{9}(?!\w)\|\+\d{1,3}[-\s]?\d{6,14}` | `[REDACTED_PHONE]` |

   - 一旦命中任一条，**绝不落库、绝不在日志打印明文**，立即返回 `422 SANITIZATION_FAILED`：
     ```json
     {
       "error": {
         "code": "SANITIZATION_FAILED",
         "message": "检测到可能包含真实商品 ASIN、联系方式或密钥，请替换为脱敏占位符后再提交。",
         "matches": [
           { "field": "expected_outcome", "rule": "REAL_AMAZON_ASIN", "start": 12, "end": 22, "placeholder": "[REDACTED_ASIN]" }
         ]
       },
       "request_id": "..."
     }
     ```
4. **守卫 4 · `client_request_id` 24h 幂等防重**：
   - 在 `transaction.atomic()` 内查询 `StoreGapFeedback.objects.select_for_update().filter(actor_scope_hash=actor_hash, client_request_id=client_req_uuid)`：
     - 若已存在且 `created_at >= now - timedelta(hours=24)`：
       - `existing.payload_sha256 == current_sha256` → 返回 `200 OK`（原回执 + `"idempotent_replay": true`）；
       - `existing.payload_sha256 != current_sha256` → 返回 `409 IDEMPOTENCY_CONFLICT`。
     - 若不存在 → 生成 `feedback_number`（`'GAP-' + utc_yyyymmdd + '-' + _code('', 4)`），写入 `registry_state='evaluating'`、`public_visible=False`，记入 `AuditEvent(action='store.gap_feedback_submitted')`，返回 `201 Created`：
       ```json
       {
         "receipt": {
           "feedback_number": "GAP-20261217-7K9M",
           "client_request_id": "9f8c2a10-6b4e-4d1f-8a2b-112233445566",
           "registry_state": "evaluating",
           "public_visible": false,
           "submitted_at": "2026-12-17T15:35:00+00:00",
           "idempotent_replay": false
         }
       }
       ```

### 4.3 `GET /api/store/v1/gaps/registry` 三态公开台账响应契约

- 仅筛选 `public_visible=True` 的记录（确保未经内部审核确认脱敏的用户自由文本绝不直接反射至公共页面，彻底消除存储型 XSS 与隐私外泄风险）。
- 三态枚举：
  1. `accepted`（**已采纳规划**：进入标准供给筹备队列，展示预计覆盖的资产类型与 6 维适用范围摘要）；
  2. `evaluating`（**评估验证中**：正在评估公开数据源合规性与结果计费可度量性）；
  3. `not_undertaken`（**明确不承接**：数据库 CheckConstraint 与序列化层双重强制非空 `boundary_reason`，例如 `"涉及绕过平台登录态抓取受保护买家隐私数据，超出 Sage 合规红线，明确不予承接"`）。

---

## 5. `D-64` 本地合成 JSON Fixture 规格

### 5.1 文件路径与安全不变量
- **权威路径**: `backend/fixtures/store_synthetic_v1.json`
- **硬性不变量**:
  1. 顶层与每个租户、成员、经营实例、样例交付记录均显式携带 `"synthetic": true` 与 `"fixture_standard": "D-64-v1"`；
  2. 严格包含 **2 个合成租户**（1 个企业版 `business`、1 个个人版 `personal`）与 **3 个合成测试实例**；
  3. 商品编码统一采用 `SYN0000101`～`SYN0000103`（10 位大写字母数字，100% 兼容 `backend/store_runs.py:372` 的 `[A-Z0-9]{10}` 校验，同时与真实 Amazon ASIN `B0[A-Z0-9]{8}` 物理隔离）；
  4. 邮箱域名仅使用 RFC 2606 保留测试域 `@synthetic.sage.invalid`，手机号仅使用 `+8613800000101` / `+8613800000102` 测试号段。

### 5.2 `backend/fixtures/store_synthetic_v1.json` 完整结构定义

```json
{
  "fixture_standard": "D-64-v1",
  "schema_version": "1.0.0",
  "synthetic": true,
  "generated_at": "2026-12-17T00:00:00Z",
  "tenants": [
    {
      "tenant_key": "tenant_syn_01",
      "synthetic": true,
      "account_id": "00000000-0000-4000-8000-000000000101",
      "name": "Aurora Home Synthetic Lab",
      "kind": "business",
      "credits_shared_available": 2400,
      "beta_workflows": ["content-review", "voc-opportunity-insight", "ad-diagnosis"],
      "members": [
        { "username": "syn_aurora_owner", "display_name": "Lin (Synthetic Owner)", "email": "owner@synthetic.sage.invalid", "role": "owner", "synthetic": true },
        { "username": "syn_aurora_operator", "display_name": "chen (Synthetic Operator)", "email": "operator@synthetic.sage.invalid", "role": "member", "synthetic": true }
      ],
      "desktop_governance_seed": {
        "connectors": [
          {
            "connection_id": "00000000-0000-4000-8000-000000000201",
            "connector_type": "amazon_public_reviews",
            "external_account_id": "syn-amz-us-01",
            "display_name": "Aurora US Public Storefront (Read-Only Synthetic)",
            "config_state": "saved",
            "auth_state": "authorized",
            "runtime_state": "verified_active",
            "permission_tier": "read_only"
          }
        ],
        "knowledge_bases": [
          {
            "base_id": "00000000-0000-4000-8000-000000000301",
            "name": "Aurora Brand Tone & Safety Rules (Synthetic)",
            "scope": "business_scenario",
            "access_tiers": ["retrieve"],
            "document_count": 18
          }
        ]
      }
    },
    {
      "tenant_key": "tenant_syn_02",
      "synthetic": true,
      "account_id": "00000000-0000-4000-8000-000000000102",
      "name": "Harbor Solo Synthetic Studio",
      "kind": "personal",
      "credits_shared_available": 500,
      "beta_workflows": ["voc-nps-estimation", "data-collect"],
      "members": [
        { "username": "syn_harbor_owner", "display_name": "Zhou (Synthetic Solo)", "email": "solo@synthetic.sage.invalid", "role": "owner", "synthetic": true }
      ],
      "desktop_governance_seed": { "connectors": [], "knowledge_bases": [] }
    }
  ],
  "instances": [
    {
      "instance_key": "inst_syn_01",
      "tenant_key": "tenant_syn_01",
      "synthetic": true,
      "title": "北美与德国站母婴家居上新合规与 VOC 实例（合成）",
      "product_ref": "SYN0000101",
      "category": "婴幼儿",
      "operating_scope": {
        "schema_version": "1.0",
        "brand": ["aurora_syn"],
        "market": ["DE", "US"],
        "channel": ["amazon", "shopify"],
        "product": ["SYN0000101"],
        "period": { "mode": "rolling_days", "days": 90 },
        "campaign": "*"
      },
      "recommended_workflows": ["content-review", "voc-opportunity-insight", "user-sentiment-analysis"]
    },
    {
      "instance_key": "inst_syn_02",
      "tenant_key": "tenant_syn_01",
      "synthetic": true,
      "title": "北美双渠道社媒投放 ROAS 波动诊断实例（合成）",
      "account_ref": "syn-ad-acct-02",
      "category": "家居",
      "operating_scope": {
        "schema_version": "1.0",
        "brand": ["aurora_syn"],
        "market": ["US"],
        "channel": ["meta_ads", "tiktok_ads"],
        "product": ["SYN0000101", "SYN0000102"],
        "period": { "mode": "date_range", "start_date": "2026-11-01", "end_date": "2026-11-30" },
        "campaign": ["q4_black_friday_syn"]
      },
      "recommended_workflows": ["ad-diagnosis"]
    },
    {
      "instance_key": "inst_syn_03",
      "tenant_key": "tenant_syn_02",
      "synthetic": true,
      "title": "日本站便携小家电公开口碑与代理 NPS 实例（合成）",
      "product_ref": "SYN0000103",
      "category": "快消",
      "operating_scope": {
        "schema_version": "1.0",
        "brand": ["harbor_syn"],
        "market": ["JP"],
        "channel": ["tiktok_shop", "youtube"],
        "product": ["SYN0000103"],
        "period": { "mode": "rolling_days", "days": 30 },
        "campaign": "none"
      },
      "recommended_workflows": ["voc-nps-estimation", "data-collect"]
    }
  ],
  "public_gap_registry_seed": [
    {
      "feedback_number": "GAP-20261215-2B4C",
      "synthetic": true,
      "asset_kind": "workflow",
      "business_domain": "供应与履约",
      "registry_state": "accepted",
      "public_visible": true,
      "public_title_zh": "多仓安全库存断货预警只读复盘",
      "public_title_en": "Multi-warehouse stockout risk read-only review",
      "public_summary_zh": "基于导出的库存周转与在途周期表计算断货风险窗口，不直接触发采购下单。",
      "public_summary_en": "Calculates stockout risk windows from exported inventory turnover sheets without placing purchase orders.",
      "boundary_reason": ""
    },
    {
      "feedback_number": "GAP-20261216-8M3P",
      "synthetic": true,
      "asset_kind": "tool_service",
      "business_domain": "渠道经营",
      "registry_state": "not_undertaken",
      "public_visible": true,
      "public_title_zh": "绕过平台登录态采集竞品后台私密转化率",
      "public_title_en": "Scraping competitor private backend conversion rates behind login",
      "public_summary_zh": "请求采集非公开卖家中心受保护经营数据。",
      "public_summary_en": "Requests extraction of non-public seller-center protected metrics.",
      "boundary_reason": "违反平台数据合规边界：Sage Store 仅处理卖家自有授权数据或无需登录即可公开访问的信息，明确不承接任何绕过访问控制的抓取需求。"
    }
  ]
}
```

### 5.3 加载命令与单测 Fixture 注入方式

1. **Django 管理命令（`backend/management/commands/load_store_synthetic_fixtures.py`）**：
   - **生产环境硬锁**：命令入口首先断言 `if settings.ENVIRONMENT == 'production': raise CommandError('SYNTHETIC_FIXTURES_FORBIDDEN_IN_PRODUCTION')`，物理阻断向生产库误灌合成租户。
   - **纯净度自检**：加载前递归校验 `data['synthetic'] is True`、每条 `tenant/instance` 的 `synthetic is True`、全部 `operating_scope` 通过 `validate_operating_scope(..., forbid_real_asin=True)`、全文零 `\bB0[A-Z0-9]{8}\b` 命中。
   - **调用方式**：
     - 仅静态校验：`python manage.py load_store_synthetic_fixtures --check-only`
     - 本地开发/测试幂等灌库（`update_or_create`）：`SAGE_ENV=test python manage.py load_store_synthetic_fixtures`
2. **Django 测试注入辅助函数（`backend/store_v2_test_utils.py`）**：
   - 提供 `seed_synthetic_store_v1() -> SyntheticFixtureBundle`，在 `TestCase.setUpTestData()` 中一键构造 `tenant_syn_01`、`tenant_syn_02`、对应 `Membership`、免费测试 `CreditBatch`、`StoreBetaAccess`、`ConnectorConnection`、`KnowledgeBase` 与 2 条公开缺口台账样本，单测全程无需连接任何外部网络或真实语料库。
