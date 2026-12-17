# ADR-005: Clean-Room 六维 `OperatingScope`、控制面三实体事件账本分域边界与 `D-64` 合成夹具规范

- **状态**: 已采纳 (Accepted)
- **灵魂仓追认**：已由 `Sage-Native-soul` D-66 追认清单（Q66-1）追认（2026-12-18）；语义权威在灵魂仓，本 ADR 为实现记录。
- **日期**: 2026-12-17
- **关联总纲**: [00-MASTER-PLAN.md](../00-MASTER-PLAN.md)
- **前置硬约束**: `P0 · WP-D01-06`（Clean-Room 铁律）、`P1 · UD-04`（新增 3 核心实体与 append-only 账本边界）、`P0 · D-64`（合成 JSON Fixture 先行）

---

## 1. 背景与核心风险

在将 Sage Store 从「单一工作流列表」升级为「面向企业多品牌、多站点、多渠道的六类能力供给与声明式接入中心」时，面临三大架构合规与领域建模风险：
1. **历史代码污染风险（`WP-D01-06`）**：多维经营范围（`OperatingScope`）必须完全基于 PRD 总纲定义的 6 维元组原生构建；若任何研发人员或自动化脚本引用、参考或复制了外部/历史 `BOS` 或 `SRC-015` 体系的代码、字段命名或常量，将造成严重的知识产权与架构洁净度违规。
2. **双账本状态分裂风险（`UD-04`）**：随着平台核心领域模型由 22 实体扩展至 25 实体（新增职责槽位 `DutySlot`、能力候选 `CapabilityCandidate`、胜任力证据 `CompetencyEvidence`），若在 Store 模块内直接建立可变 CRUD 表来维护企业岗位任命与能力生效状态，Store 就会退化为「第二套企业经营状态账本」，与控制面 `WP-D03-01` 权威事件账本及 `Sanbao` 桌面宿主状态产生不可调和的脑裂。
3. **真实客户数据与真实 ASIN 污染测试库风险（`D-64`）**：现有部分 VOC/情绪分析接口接受 Amazon 商品引用（`store_runs.py:351-378`），若单测或前端展示夹具使用真实卖家品牌名或真实 `B0...` ASIN，既违反客户数据安全红线，又会导致测试结果与外部真实商品耦合。

---

## 2. 核心架构裁决

### 2.1 `WP-D01-06` 六维 `OperatingScope` 原生 Clean-Room 实现与 CI 禁词守卫

#### 2.1.1 原生 6 维元组数据结构契约
仅依据 PRD 总纲公开的 6 个正交业务维度定义 `OperatingScope`（前后端共享同一 JSON Schema，无任何额外隐式维度）：

$$\text{OperatingScope} = (\text{brand},\ \text{market},\ \text{channel},\ \text{product},\ \text{period},\ \text{campaign})$$

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "OperatingScopeV1",
  "type": "object",
  "additionalProperties": false,
  "required": ["schema_version", "brand", "market", "channel", "product", "period", "campaign"],
  "properties": {
    "schema_version": { "const": "1.0" },
    "brand": {
      "description": "品牌维度：'*' 表示当前租户全部已授权品牌，或显式品牌标识符有序去重数组",
      "oneOf": [{ "const": "*" }, { "type": "array", "minItems": 1, "maxItems": 50, "uniqueItems": true, "items": { "type": "string", "pattern": "^[a-z0-9][a-z0-9_-]{1,63}$" } }]
    },
    "market": {
      "description": "国家/地区市场维度：'*' 或 ISO-3166-1 alpha-2 大写代码有序数组（如 ['US', 'DE', 'JP']）",
      "oneOf": [{ "const": "*" }, { "type": "array", "minItems": 1, "maxItems": 60, "uniqueItems": true, "items": { "type": "string", "pattern": "^[A-Z]{2}$" } }]
    },
    "channel": {
      "description": "经营渠道维度：'*' 或平台标准渠道枚举数组",
      "oneOf": [{ "const": "*" }, { "type": "array", "minItems": 1, "maxItems": 20, "uniqueItems": true, "items": { "enum": ["amazon", "shopify", "tiktok_shop", "meta_ads", "tiktok_ads", "google_ads", "youtube", "instagram", "reddit"] } }]
    },
    "product": {
      "description": "商品/产品线范围：'*' 或品类/合成SKU前缀选择器数组（严禁携带未授权跨租户标识）",
      "oneOf": [{ "const": "*" }, { "type": "array", "minItems": 1, "maxItems": 200, "uniqueItems": true, "items": { "type": "string", "minLength": 1, "maxLength": 120 } }]
    },
    "period": {
      "description": "经营时间周期窗口：相对滚动窗口（如 last_30d / last_90d）或显式起止日期（YYYY-MM-DD，start <= end）",
      "type": "object",
      "additionalProperties": false,
      "required": ["mode"],
      "properties": {
        "mode": { "enum": ["unbounded", "rolling_days", "date_range"] },
        "days": { "type": "integer", "minimum": 1, "maximum": 366 },
        "start_date": { "type": "string", "pattern": "^\\d{4}-\\d{2}-\\d{2}$" },
        "end_date": { "type": "string", "pattern": "^\\d{4}-\\d{2}-\\d{2}$" }
      }
    },
    "campaign": {
      "description": "营销活动/专项战役维度：'*'、'none' 或显式战役标识数组",
      "oneOf": [{ "const": "*" }, { "const": "none" }, { "type": "array", "minItems": 1, "maxItems": 100, "uniqueItems": true, "items": { "type": "string", "pattern": "^[a-zA-Z0-9][a-zA-Z0-9_.:-]{1,79}$" } }]
    }
  }
}
```

#### 2.1.2 原生确定性运算与校验器实现落点
- **后端落点**：原生新建 `backend/store_operating_scope.py`（仅依赖 Python 3.12 标准库 `dataclasses`、`datetime`、`hashlib`、`json`、`re`），提供：
  1. `validate_operating_scope(raw: dict) -> OperatingScope`：严格校验 6 维字段类型、长度、日期先后顺序与未知键拒绝（`additionalProperties: false`），输出按字典序归一化的不可变实例；
  2. `canonical_scope_hash(scope: OperatingScope) -> str`：对归一化 JSON 计算 `SHA-256`，用于 `AccessPlan` 签名绑定与幂等去重；
  3. `is_subscope(requested: OperatingScope, granted: OperatingScope) -> bool`：6 维逐维包含判定（用于验证接入计划请求范围未越出连接器/知识库授权范围）。
- **前端落点**：原生新建 `web-store/src/lib/operating-scope.ts`，与后端保持 100% 同构校验与哈希计算。
- **CI Clean-Room 禁词扫描守卫**：
  - 新增 `tests/clean-room-audit.py` 并纳入必跑门禁：扫描 `backend/`、`web-store/`、`src/`、`tests/`（排除本文档与该审计脚本自身的规则声明行）的所有源码、注释、导入路径与 Git Commit 消息；一旦发现大小写变体的独立标识符 `\bBOS\b`、`BOS_`、`_BOS`、`SRC-015`、`SRC_015`、`src015`，立即以非零退出码阻断 CI。

---

### 2.2 `UD-04` 三实体（`DutySlot / CapabilityCandidate / CompetencyEvidence`）归属与控制面分域边界

#### 2.2.1 权威事件账本归属控制面（`WP-D03-01`），物理隔离出 Store 目录表
22→25 实体演进中新增的 3 个核心实体**全部归属控制面治理账本域**（新建独立 Django 子应用 `backend/control_ledger/`，拥有独立迁移谱系 `control_ledger.0001_initial`，与 `desktop_governance.0001_initial` 协同）：

1. **`DutySlot`（职责槽位）**：定义企业组织在特定 `OperatingScope` 下设立的职责席位契约（如某品牌北美 Amazon 渠道的 VOC 洞察职责槽位），归属企业控制面组织治理，**不归属 Store 商品表**。
2. **`CapabilityCandidate`（能力候选）**：等待装填至 `DutySlot` 或等待准入评审的能力包版本快照引用（关联六类资产标识符与版本哈希）。
3. **`CompetencyEvidence`（胜任力证据）**：证明某一 `CapabilityCandidate` 满足准入硬门或胜任某一 `DutySlot` 的不可篡改核验证据记录（如 `D-64` 合成夹具评测摘要哈希、A6 合规复核结论哈希、沙盒试跑交付哈希）。

#### 2.2.2 Append-Only 事件溯源账本不可变性设计
延续本仓库已在 `RegistrationAttribution`（`backend/models.py:219-256`）、`MemberRemoval`（`backend/models.py:378-411`）及 `commerce/migrations/0035_protect_enterprise_change_history.py` 中验证成熟的双重防篡改模式：
- **ORM 层**：自定义 `ImmutableLedgerQuerySet`，覆写 `update()`、`delete()`、`bulk_update()` 直接抛出 `ValueError('IMMUTABLE_CONTROL_LEDGER')`；模型 `save()` 仅允许 `self._state.adding == True` 且强制 `force_insert=True`。
- **数据库层**：迁移脚本为 `control_ledger_*_event` 表创建 PostgreSQL `BEFORE UPDATE OR DELETE` 触发器，即使绕过 ORM 直连 SQL 执行修改也直接抛出数据库异常（`sage_runtime` 角色本身亦无 `DROP TRIGGER` 等 DDL 权限，见 `tests/docker-audit.py:700-717`）。
- **哈希链锚定**：每条账本事件记录携带 `(account_id, stream_id, sequence_no, event_type, payload_json, prev_event_hash, event_hash, occurred_at, actor_ref)`，支持完整性重放校验。

#### 2.2.3 「控制面权威账本」vs「Store 只读供给投影」严格分域红线

```mermaid
flowchart TB
  subgraph ControlPlane["控制面权威事件账本域 (backend/control_ledger/ · WP-D03-01)"]
    L1["Append-Only Ledger Events\n(DutySlot / CapabilityCandidate / CompetencyEvidence)"]
    L2["官方准入签发事件\n(store-official 五道硬门通过后写入)"]
  end

  subgraph StoreDomain["Store 只读供给与受控试用域 (backend/store*.py + web-store/)"]
    P1["只读供给目录投影视图\n(Public / Tenant Supply Read Projection)"]
    P2["Store 自有交互事实\n(StoreDemandSignup / StoreGap / StoreQuote / StoreRun / AccessPlan 快照)"]
  end

  subgraph HostDomain["企业经营运行态宿主域 (Sanbao Desktop)"]
    H1["企业真实岗位排班、日常经营任务与本地连接器执行态"]
  end

  L2 --> L1
  L1 -->|"单向只读物化/查询投影\n(剥离 D04-05 研发编码)"| P1
  P1 -->|"用户浏览、对比、导出声明式 AccessPlan"| P2
  P2 -.->|"严禁反向直接 UPDATE 控制面实体或企业经营态"| L1
  P2 -->|"Claim-Check 传递签名 AccessPlan"| H1
```

- **铁律一（Store 不建第二企业经营状态账本）**：Store 绝不新建任何记录「企业当前哪个岗位正在线上执勤、哪个店铺自动化正在运行」的可变业务状态表；`store-owned`（我的能力）展示的已拥有/已挂载态，100% 来自「当前 `BillingAccount` 商业权益只读事实 + 控制面账本只读投影 + `Sanbao` 宿主回传的最新 `AccessReceipt` 快照」。
- **铁律二（单向投影）**：Store 公开与租户目录接口对 `DutySlot` 适配模板、`CapabilityCandidate` 已上架版本及脱敏 `CompetencyEvidence` 摘要**仅拥有 `SELECT` 只读权限**；唯一能向官方供给准入流追加事件的入口是受双重鉴权隔离的内部 `store-official` 评审接口（[ADR-002](ADR-002-public-vs-internal-route-isolation.md)）。

---

### 2.3 `D-64` 标准合成 JSON Fixture 规范（严禁真实客户数据与 `B0...` ASIN）
1. **统一存放路径与结构**：所有 Store 单测、契约测试与 `store-trial` 离线样例统一从 `tests/fixtures/store-synthetic/` 加载，首批冻结以下标准合成规模：
   - **2 个合成租户（Synthetic Tenants）**：
     - `tenant_syn_01`：`account_id: "00000000-0000-4000-8000-000000000101"`，名称 `"Aurora Home Synthetic Lab"`（`kind: "business"`, `"synthetic": true`）
     - `tenant_syn_02`：`account_id: "00000000-0000-4000-8000-000000000102"`，名称 `"Harbor Solo Synthetic Studio"`（`kind: "personal"`, `"synthetic": true`）
   - **3 个标准合成经营实例（Synthetic Instances）**：
     - `inst_syn_01`（多渠道母婴/家居合成实例）：商品标识采用 `SYN0000101`（10 位合成编码，**非 `B0` 开头**），品牌 `aurora_syn`，市场 `["US", "DE"]`，渠道 `["amazon", "shopify"]`；
     - `inst_syn_02`（社媒广告投放诊断合成实例）：账户标识 `syn-ad-acct-02`，品牌 `aurora_syn`，市场 `["US"]`，渠道 `["meta_ads", "tiktok_ads"]`；
     - `inst_syn_03`（公开评论与数据采集合成实例）：商品标识 `SYN0000103`，品牌 `harbor_syn`，市场 `["JP"]`，渠道 `["tiktok_shop", "youtube"]`。
2. **显式标记与真实 ASIN 阻断门禁**：
   - 每个 JSON 夹具文件顶层及每条租户/实例对象必须显式包含 `"synthetic": true` 与 `"fixture_standard": "D-64-v1"`；测试加载器遇到缺失 `"synthetic": true` 的夹具直接抛错拒绝加载。
   - **兼容现有后端校验器且阻断真实 ASIN**：注意现有 `backend/store_runs.py:372` 对商品编码的正则为 `re.fullmatch(r'[A-Z0-9]{10}', value, re.I)`。采用 `SYN0000101`～`SYN0000999` 既能 100% 通过现有 10 位字母数字格式校验，又在物理特征上与真实 Amazon ASIN（`B0` 开头）完全区分！
   - CI 扫描守卫扫描 `tests/fixtures/`、`web-store/` 与新增 `backend/*store*tests.py`，严禁出现匹配 `\bB0[A-Z0-9]{8}\b` 的真实 Amazon ASIN、真实客户邮箱域名（仅允许 `@example.test` / `@example.invalid` / `@synthetic.sage.invalid`）及真实手机号（仅允许 `+8613800000000` 等测试保留号段）。

---

## 3. 验证与门禁断言

1. **Clean-Room 守卫单测**：验证 `tests/clean-room-audit.py` 对包含禁词的合成临时字符串精确检出并返回 Exit 1，对当前全仓扫描返回 Exit 0。
2. **OperatingScope 边界单测**：覆盖 6 维通配符 `*`、非法国家码、逆序起止日期、未知第 7 维字段拒绝、确定性哈希幂等性及 `is_subscope()` 越权包含判定。
3. **账本不可变性单测**：验证对 `control_ledger` 事件表执行 `.update()`、`.delete()` 及原生 SQL `UPDATE/DELETE` 均被确定性拦截。
4. **D-64 夹具纯净度单测**：验证 2 个合成租户 + 3 个测试实例全部携带 `synthetic: true` 且全仓夹具零 `\bB0[A-Z0-9]{8}\b` 命中。
