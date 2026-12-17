# ADR-006: `store-access` 接入计划签名快照（Claim-Check）与桌面宿主四态回执（`AccessReceipt`）契约

- **状态**: 已采纳 (Accepted)
- **灵魂仓追认**：已由 `Sage-Native-soul` D-66 追认清单（Q66-1）追认（2026-12-18）；语义权威在灵魂仓，本 ADR 为实现记录。
- **日期**: 2026-12-17
- **关联总纲**: [00-MASTER-PLAN.md](../00-MASTER-PLAN.md)
- **关联 Stitch 屏幕**: `2.5.2 store-access · 接入计划` (`node_12431960646765899718`)、EN `2.1.10` (`node_13932751931241422649`)、移动端 `2.6.3` (`node_18391698734518007481`)
- **前置硬约束**: `UD-14/17`（声明式接入计划导出，无外部电商店铺高危写穿透）、`UD-29`（状态机确定性验收）、**「Store 绝不自签宿主回执」铁律**

---

## 1. 背景与跨端安全边界问题

用户在网页端 Sage Store 完成能力发现、对比与 6 维 `OperatingScope` 配置后，需要将选定的能力组合（工作流、数字员工职责建议、只读连接器要求、知识包版本约束）交付给本地安装的 **`Sanbao` 桌面客户端（Electron 宿主）** 落地装配。

在此跨端交接链路上，存在三个极易踩入的安全与可靠性陷阱：
1. **自定义协议 URL 夹带敏感凭据泄漏**：若网页端通过 `sage://...` 深度链接直接拼接用户的 Session Token、API Key（`sk-sage-...`）、Logto Access Token 或大型配置 JSON，这些敏感凭据会残留在操作系统进程参数表、浏览器历史、剪切板或崩溃日志中。
2. **协议唤起静默失败无降级**：浏览器对自定义 URI Scheme（`sage://`）无法可靠获知宿主机是否已安装客户端或用户是否点击了系统拦截弹窗的「取消」；若无受控离线导入降级路径，用户将陷入死胡同。
3. **网页端假冒「已接入成功」（自签回执造假）**：若网页端在用户点击「唤起桌面端」或「下载接入计划文件」的瞬间，便由 Store 后端直接在数据库里把能力标记为「已在宿主激活成功」，就会制造虚假的绿灯状态——此时桌面端可能根本未启动、账户不匹配或本地连接器预检失败。

---

## 2. 核心架构裁决

### 2.1 `AccessPlan` 声明式签名快照模型（不可变、零凭据）
在 Django `backend` 新增 `StoreAccessPlan`（不可变快照表）与一次性短效认领票据 `StoreAccessClaimTicket`：
1. **纯声明式载荷（Zero-Credential Payload）**：
   `AccessPlan` 快照 JSON **仅描述「期望装配什么、在什么 6 维范围下运行、依赖哪些前置条件」**，严禁包含任何密钥、Cookie、OAuth 令牌或店铺私密凭据：
   ```json
   {
     "schema_version": "sage.store.access_plan.v1",
     "plan_id": "7b9e3f10-4a2c-4c8e-9d1a-000000000301",
     "plan_code": "AP-7K9M-4P2X",
     "account_id": "00000000-0000-4000-8000-000000000101",
     "created_by_user_id": "42",
     "issued_at": "2026-12-17T15:00:00Z",
     "expires_at": "2026-12-18T15:00:00Z",
     "operating_scope": {
       "schema_version": "1.0",
       "brand": ["aurora_syn"],
       "market": ["US"],
       "channel": ["amazon"],
       "product": ["SYN0000101"],
       "period": { "mode": "rolling_days", "days": 90 },
       "campaign": "*"
     },
     "operating_scope_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
     "items": [
       {
         "asset_kind": "workflow",
         "slug": "voc-opportunity-insight",
         "pinned_version": "1.3.0",
         "max_permission_tier": "read_only",
         "required_connectors": ["amazon_public_reviews_readonly"],
         "required_knowledge_scopes": ["business_scenario"]
       }
     ],
     "gate_snapshot_at_issue": {
       "supply_gate": "passed",
       "entitlement_gate": "passed",
       "scope_gate": "passed",
       "connector_gate": "pending_host_verify",
       "knowledge_gate": "pending_host_verify",
       "compliance_gate": "passed",
       "host_receipt_gate": "unknown"
     }
   }
   ```
2. **服务端密码学签名（Detached Signature）**：
   - Store 服务端对规范化（RFC 8785 JCS / `sort_keys=True, separators=(',', ':')`）的 `payload` 计算 `payload_sha256`，并使用服务端签名密钥（`Ed25519` 私钥，公钥内置于 `Sanbao` 宿主端并暴露于 `/api/desktop/store/signing-keys`；开发环境兼容 `salted_hmac('sage-store-access-plan-v1', ...)`）生成签名信封 `{ payload, payload_sha256, key_id, alg, signature }`。
   - 快照一旦签发即不可原地篡改；用户若修改 `OperatingScope` 或能力版本，系统签发新的 `plan_id` 并可将旧未执行计划置为 `superseded`。

### 2.2 Claim-Check 最小引用唤起与受控导入降级机制（URL 零凭据夹带）

```mermaid
sequenceDiagram
  participant Browser as 卖家浏览器 (sagegogo.com/store/my/access-plan/)
  participant StoreWeb as Django Web API (store_web / Session+CSRF)
  participant Desktop as Sanbao 桌面客户端 (Electron Main)
  participant DesktopAPI as Django Desktop API (desktop_store.py / Logto Bearer)

  Browser->>StoreWeb: 1. POST /api/store/access-plans (X-CSRFToken + X-Billing-Account)
  StoreWeb-->>Browser: 201 Created { plan_id, plan_code, claim_ticket (5m有效/一次性), receipt_state: "unknown" }

  rect rgb(237, 243, 249)
    Note over Browser,Desktop: 主路径：Claim-Check 协议唤起（URL 零凭据夹带）
    Browser->>Desktop: 2a. 触发 sage://store/access-plan?plan_id={uuid}&ticket={opaque_ticket}
  end

  rect rgb(245, 245, 247)
    Note over Browser,Desktop: 降级路径：客户端未唤起 / 移动端 / 跨设备（3.5s 未收到认领心跳自动展开）
    Browser-->>Browser: 2b. 下载签名文件 {plan_code}.sage-plan.json 或复制短码 AP-XXXX-XXXX
    Browser->>Desktop: 用户在 Sanbao 客户端点击「导入接入计划」选文件或输短码
  end

  Desktop->>DesktopAPI: 3. POST /api/desktop/store/access-plans/claim\n(Authorization: Bearer <Logto JWT scope=desktop.store> + X-Billing-Account)
  Note right of DesktopAPI: 校验 Bearer 身份与 X-Billing-Account 严格等于 plan.account_id\n消费 claim_ticket，将状态置为 pending（仍非成功！）
  DesktopAPI-->>Desktop: 200 OK { payload, signature, key_id }

  Desktop->>Desktop: 4. 本地验签 Ed25519 + 核对当前工作区租户 + 执行连接器/知识库只读挂载预检
  Desktop->>DesktopAPI: 5. POST /api/desktop/store/access-plans/{plan_id}/receipts\n(携带宿主实例签名回执: succeeded | failed | pending)
  DesktopAPI-->>Desktop: 200 OK { receipt_id, state }

  Browser->>StoreWeb: 6. GET /api/store/access-plans/{plan_id} (轮询或手动刷新)
  StoreWeb-->>Browser: 返回经宿主回传验签的真实 AccessReceipt 四态与逐项诊断明细
```

1. **URL 零凭据硬规则**：
   - `sage://store/access-plan?plan_id=<uuid>&ticket=<opaque_32B_b64url>` 中仅含 `plan_id` 与 5 分钟有效的一次性随机认领号 `ticket`（服务端仅存 `SHA-256(ticket)`）。
   - **即使第三方恶意软件截获了整条 `sage://` URL 或 `.sage-plan.json` 文件，也无法拉取或执行任何操作**：因为拉取与认领端点 `POST /api/desktop/store/access-plans/claim` 位于 `backend/desktop_store.py` 保护之下，调用方必须持有该 `account_id` 活跃成员本人的 **Logto OIDC 原生 Bearer Access Token（`scope: desktop.store`）** 且请求头 `X-Billing-Account` 必须与 `plan.account_id` 精确一致（跨账户认领直接返回 `403 ACCOUNT_MISMATCH`）。
2. **唤起失败三档受控降级（Controlled Fallback）**：
   - 当用户点击「在 Sage 桌面端打开」后，前端启动 `3500ms` 非阻塞认领检测器（查询 `plan` 是否进入宿主已认领 `pending` 态）；若超时未认领（或当前处于 390px 移动端视口，移动端默认不自动弹 `sage://`），界面自动平滑展示无损降级面板（绝不报错崩溃，也绝不假冒成功）：
     - **降级方式 A（离线签名清单导入）**：下载 `{plan_code}.sage-plan.json`（含签名信封与 `payload_sha256`，不含任何密钥），在 `Sanbao` 客户端「能力中心 → 导入接入计划」拖入即可离线验签并在线回传回执；
     - **降级方式 B（8 位人类可读计划短码）**：复制格式化短码 `AP-7K9M-4P2X`（排除易混淆字符 `0/O/1/I`，与现有 `store_keys.py:38-39` 设备码字符集规范一致），在已登录同一账户的 `Sanbao` 客户端输入短码直拉；
     - **降级方式 C（未安装客户端引导）**：提供直达 `/pages/download(-en).html`（macOS Apple Silicon 已公证安装包 `0.2.7`）下载入口，计划保留 24 小时有效。

---

### 2.3 「Store 绝不自签宿主回执」铁律与 `AccessReceipt` 四态状态机

#### 2.3.1 铁律定义
- **Store Web 后端（`store_web.py`）在物理代码层不拥有创建 `succeeded` 态 `AccessReceipt` 的函数入口**。
- 网页端任何动作（生成计划、点击唤起 `sage://`、下载 `.sage-plan.json`、复制短码）**永远不能把宿主回执态置为 `succeeded`**。
- 唯一有权写入宿主接入结果的路径，是由 `Sanbao` 宿主经 `backend/desktop_store.py`（通过 `authenticate_desktop_request(request, scope='desktop.store')` 验证 Logto JWT + 校验 `X-Billing-Account` + 校验宿主回执签名与单调时间戳）调用的 `POST /api/desktop/store/access-plans/<uuid:plan_id>/receipts`。

#### 2.3.2 `AccessReceipt` 四态确定性状态机契约

| 四态枚举值 | 中文标准文案 | 触发条件与权威来源 | 前端 `host_receipt_gate` 视觉与可执行操作 |
| :--- | :--- | :--- | :--- |
| **`unknown`**<br>*(未知 · 初始默认态)* | **未知（等待宿主回执）** | ① `AccessPlan` 刚在网页生成、仅点击了唤起或下载离线包，宿主尚未调用 `/claim`；或<br>② 宿主认领后超过 `15 分钟` 未回传任何后续心跳/终态回执（超时退化为未知，不冒充成功或失败）。 | 中性灰指示灯；提示「尚未收到桌面客户端确认回执」，支持重新唤起、下载 `.sage-plan.json` 或复制短码。 |
| **`pending`**<br>*(待决 · 宿主处理中)* | **待决（宿主预检/等待本地授权）** | `Sanbao` 宿主已通过 `/api/desktop/store/` 认领计划，或显式回传 `state="pending"`（例如正在等待用户在桌面端完成本地连接器 OAuth 授权或知识库范围确认）。 | 钢蓝 `surface-tint` 呼吸态指示灯；展示宿主上报的当前等待步骤（如 `waiting_connector_auth`）与宿主设备标识摘要。 |
| **`succeeded`**<br>*(成功 · 宿主验签确认)* | **成功（宿主已挂载生效）** | `Sanbao` 宿主完成本地 `AccessPlan` 签名校验、6 维 `OperatingScope` 边界锁定、只读连接器与知识库探针验证后，回传携带 `host_instance_id`、`plan_sha256`、`applied_at` 与宿主签名的 `succeeded` 回执，且 Store 服务端核对 `plan_sha256 === plan.payload_sha256` 一致。 | 绿色 `success` 指示灯；点亮第 7 盏门禁灯，在 `store-owned`（我的能力）展示实际生效时间、宿主版本与挂载摘要。 |
| **`failed`**<br>*(失败 · 宿主明确拒绝/报错)* | **失败（宿主挂载受阻）** | `Sanbao` 宿主验签失败、客户端版本过低、本地连接器探测拒绝或用户在桌面端主动取消挂载，回传 `state="failed"` 及结构化 `reason_code`（如 `HOST_VERSION_UNSUPPORTED`、`CONNECTOR_SCOPE_DENIED`、`USER_CANCELLED_ON_HOST`）。 | 红色 `error` 指示灯；原样诚实披露宿主返回的脱敏 `reason_code` 与修复指引，支持在网页调整范围后重新签发新 `AccessPlan`。 |

#### 2.3.3 幂等重放与防篡改校验（`desktop_store.py` 扩展契约）
1. **幂等键约束**：`StoreAccessReceipt` 表建立 `(plan_id, idempotency_key)` 唯一约束；宿主在网络抖动时以相同 `idempotency_key` 与相同载荷集重试 `POST .../receipts`，服务端幂等返回 `200 OK` 原记录；相同 `idempotency_key` 但载荷哈希不同返回 `409 IDEMPOTENCY_CONFLICT`（与现有 `store_runs.py:563-567` 幂等语义完全一致）。
2. **快照哈希强绑定**：宿主回执报文必须回传其实际执行的 `plan_sha256`；若与服务端存储的 `StoreAccessPlan.payload_sha256` 不一致，服务端拒绝接受回执并返回 `422 PLAN_DIGEST_MISMATCH`，杜绝中间文件被手工篡改后伪造成功回执。
3. **终态单调保护**：同一 `plan_id` 一旦收到合法的 `succeeded` 终态回执即锁定归档（后续若用户在桌面端卸载，走退出影响/解绑事件流而非覆写历史接入回执）。

---

## 3. 验证与门禁断言

1. **禁止自签回执静态与运行时审计**：断言 `store_web.py`（Web Session 路由）没有任何代码路径能插入或更新 `StoreAccessReceipt(state='succeeded')`；Web 端尝试直接 `POST /api/desktop/store/access-plans/<id>/receipts`（仅带 Session Cookie 无 Logto Bearer JWT）必须被 `desktop_auth.py` 以 `401 desktop-bearer-required` 拦截。
2. **URL 零凭据审计**：Playwright 拦截 `store-access` 页面生成的所有 `sage://` 链接、剪切板文本与下载的 `.sage-plan.json` 文件内容，断言零 `sk-sage-`、零 `sessionid`、零 `csrftoken`、零 `Bearer ` 字符串。
3. **四态流转与跨租户认领阻断单测**：
   - 验证 `unknown → pending → succeeded`、`unknown → pending → failed`、`pending` 超时显示 `unknown` 及幂等重放 `200`/`409` 全路径；
   - 验证租户 B 的合法桌面 Bearer Token 尝试认领或回传租户 A 的 `AccessPlan` 时，服务端确定性返回 `403`。
