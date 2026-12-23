# Store Wave-1 工作流真实推理上线检查清单（`.env` + `egress`）

适用范围：生产 `sage-preview` 栈的 `content-review` 与 `user-sentiment-analysis`。
目标：只开启两条主工作流的**真实推理链路**；不开启任何商业收费、供给准入或计费开关。
本文全部密钥使用占位符，不包含任何真实 Key。实际密钥只存放在私有 secret 目录，不写入 git 或 `deployment.env`。

## 1. 未配置时的诚实基线行为（上线前后都必须成立）

- `StoreWorkflow.status` 默认 `preparing`；`/api/store/v1/catalog` 对两条工作流返回 `declared_supply_state='preparing'`、`runtime_gate_state='degraded_sample_only'`；`/api/store/workflows` 与 `/api/desktop/store/workflows` 返回 `runnable=false`。
- `content-review` 未配置 `SAGE_STORE_REVIEW_*`：`start_run` 返回 `409 WORKFLOW_NOT_READY` + 中文准备提示（零 `ENGINE/LLM/API/503` 字样），不创建 `StoreRun`、不预占 credits。
- `user-sentiment-analysis` 真实 ASIN/链接未配置 `SAGE_STORE_SENTIMENT_*`：`start_run` 返回 `409 WORKFLOW_NOT_READY` + 准备提示（建议先用 `SYN0000101` 示例试跑），不创建 `StoreRun`。
- `user-sentiment-analysis` 示例试跑 `SYN0000101` / `SYN0000102` / `SYN0000103`：**无需任何外部密钥**，使用内置确定性合成基准语料（近 30 天 32 条 / 近 90 天 128 条），报价 `unit_price=0`、`max_credits=0`、`reserved=0`、`charged=0`，同步交付 `report` / `reviews` / `topics` 三件交付物；不写 `ExecutionLedger`、不占试用次数、不调用外部网络。
- `GET /api/store/v1/trials/synthetic` 保持 `sandbox_eligible=true`、`charged_credits=0`，不因执行器未配置而返回 503。

## 2. 必须保持关闭的锁定开关

- 8 项 `BILLING_*_ENABLED` 保持 `False`：
  `BILLING_SALES_ENABLED`、`BILLING_RENEWAL_CHARGING_ENABLED`、`BILLING_ALIPAY_LIVE_ENABLED`、
  `BILLING_ALIPAY_LIVE_REFUND_ENABLED`、`BILLING_WECHAT_LIVE_ENABLED`、`BILLING_WECHAT_LIVE_REFUND_ENABLED`、
  `BILLING_CREDITS_PURCHASE_ENABLED`、`BILLING_SEAT_PURCHASE_ENABLED`。
- `STORE_WORKFLOW_LIVE_CHARGE_ENABLED` 保持 `False`，且属于 **Wave-4 实扣代码硬锁**：`backend/settings.py` 中代码默认值恒为 `False`，不消费 `SAGE_STORE_WORKFLOW_LIVE_CHARGE_ENABLED` 环境变量或 compose overlay 开关（`compose.store*.yaml` 已移除该死 env 透传）；`backend/store_v2_access.py` 的 `live_deduction_enabled` 投影动态读取该设置值，但在硬锁下始终为 `False`。任何部署 env 或 overlay 均不得将其翻转为 `True`（仅隔离单测可临时 override 验证投影联动，生产默认配置必须保持 `False`）；Wave 4 正式开闸须另行完成财务与写穿透门禁审批，并同步修改代码硬锁与 `backend/store_v2_supply_admission.py` 的 Wave-4 断言。
- `SAGE_STORE_SUPPLY_ACTIVATION_ENABLED` 保持不设置或非 `1`；`assert_supply_activation_enabled()` 继续 fail-closed（除非按 Wave-2 三权分离五道硬门准入流程另行审批）。
- `contracts-pin.json` 不变。
- 本清单只解除“执行器未配置”；不会把数据库里的 `preparing` 工作流自动改成 `listed`，也不会让目录 `runtime_gate_state` 自动变为 `runnable`。正式供给状态仍需按官方准入流程切换。

## 3. 生产 `.env`（`deployment.env`）非密钥项

`deployment.env` 由 `sage-compose.sh` 以 `set -a` 加载，root:600，只放非密钥配置：

```sh
# 启用 Store overlay；不要写入 egress（sage-compose.sh 无条件追加）
# 合法值仅 auth / alipay / wechat / sales / store，空格分隔
SAGE_COMPOSE_OVERLAYS="<保持已有值并追加 store，如: auth store>"
SAGE_DOCKER_SECRETS_DIR=/opt/sage-docker-preview/shared/secrets

# --- content-review（工作台 MCP，HTTPS） ---
SAGE_STORE_REVIEW_MCP_URL=https://<workbench-host>/mcp

# --- user-sentiment-analysis：路径 A（内部情感引擎） ---
SAGE_STORE_SENTIMENT_ENGINE_URL=https://<sentiment-engine-host>
# 路径 B（受控 LLM + 本地脱敏公开评论语料；与路径 A 可二选一或并存）
SAGE_STORE_SENTIMENT_LLM_BASE_URL=https://api.deepseek.com
SAGE_STORE_SENTIMENT_LLM_MODEL=deepseek-chat
SAGE_STORE_SENTIMENT_REVIEWS_JSONL=/app/store-files/corpora/reviews_sanitized.jsonl

# --- egress 追加 host 白名单（逗号分隔，仅精确 DNS 名，HTTPS 443） ---
# 按实际启用路径保留对应 host：工作台 host、情感引擎 host、api.deepseek.com
SAGE_STORE_EGRESS_HOSTS=<workbench-host>,<sentiment-engine-host>,api.deepseek.com
```

变量语义与约束（来自 `backend/settings.py`、`backend/store_review.py`、`backend/store_sentiment.py`）：

| 变量 | 作用 | 校验/说明 |
|---|---|---|
| `SAGE_STORE_REVIEW_MCP_URL` | content-review 工作台地址 | 必须 HTTPS（仅本地开发可 `http://127.0.0.1`/`localhost`）；启用 `compose.store.yaml` 时该变量必填（`${...:?}`），否则 compose 直接报错。host 必须加入 `SAGE_STORE_EGRESS_HOSTS`。 |
| `SAGE_STORE_SENTIMENT_ENGINE_URL` | 路径 A 内部引擎地址 | 必须 HTTPS（或本地 `127.0.0.1`/`localhost`）。 |
| `SAGE_STORE_SENTIMENT_LLM_BASE_URL` | 路径 B LLM base URL | 留空默认 `https://api.deepseek.com`；聊天端点自动拼接 `/v1/chat/completions`（结尾 `/v1` 时为 `/chat/completions`）；其 host 必须加入 `SAGE_STORE_EGRESS_HOSTS`。 |
| `SAGE_STORE_SENTIMENT_LLM_MODEL` | 路径 B 模型名 | 留空默认 `deepseek-chat`。 |
| `SAGE_STORE_SENTIMENT_REVIEWS_JSONL` | 路径 B 本地评论语料 JSONL | 仅 LLM 路径必需：容器内文件必须实际存在（`Path(...).is_file()`），建议位于 `/app/store-files/...` 持久卷且对 uid `10001` 可读。只读脱敏公开评论，禁止登录态/买家 PII。 |
| `SAGE_STORE_EGRESS_HOSTS` | 追加到 `SAGE_EGRESS_ALLOW` 的 Store 出站域名 | 仅精确 DNS 名，逗号分隔；不得含协议、端口、路径、空格或 IP；代理仅允许 443 端口。 |

补充：
- 兼容旧名 `STORE_SENTIMENT_LLM_API_KEY` / `STORE_SENTIMENT_LLM_BASE_URL` / `STORE_SENTIMENT_LLM_MODEL` / `STORE_SENTIMENT_REVIEWS_JSONL`，推荐统一使用 `SAGE_STORE_SENTIMENT_*`。
- 并发/超时/日限额当前为代码常量，不是环境变量：`STORE_REVIEW_TIMEOUT=20`、`STORE_REVIEW_CONCURRENT_JOBS=5`、单账户日上限 200 张、全站日上限 500 张；`STORE_SENTIMENT_ENGINE_TIMEOUT=30`、`LLM_TIMEOUT=20`、`STORE_SENTIMENT_CONCURRENT_JOBS=3`。无需写入 `.env`。
- `user-sentiment-analysis` 的 `configured()` 为 `_engine_configured() OR (_llm_configured() AND _reviews_source_configured())`。只配 `LLM_API_KEY` 但语料文件不存在时仍为未配置（诚实返回准备提示）。

## 4. 私有密钥文件（`auth_credentials.json`，占位符）

文件路径：`$SAGE_DOCKER_SECRETS_DIR/auth_credentials.json`；属主 `10001:10001`、权限 `0400`、大小 ≤ 16384 字节，值必须为非空单行字符串且 ≤ 4096 字节。只填实际启用路径对应的键：

```json
{
  "SAGE_STORE_REVIEW_KEY": "<key_id>.<secret>",
  "SAGE_STORE_SENTIMENT_ENGINE_KEY": "<engine-secret-at-least-16-chars>",
  "SAGE_STORE_SENTIMENT_LLM_API_KEY": "<llm-api-key-at-least-12-chars>"
}
```

- `SAGE_STORE_REVIEW_KEY`：格式必须为 `key_id.secret`（恰好一个 `.`、两段非空）；须使用 `auth_mode=hmac` 工作台服务 Key，静态 Key 会导致每账户请求被拒。
- `SAGE_STORE_SENTIMENT_ENGINE_KEY`：`len >= 16` 才会令 `_engine_configured()` 为 True。
- `SAGE_STORE_SENTIMENT_LLM_API_KEY`：strip 后 `len >= 12` 才会令 `_llm_configured()` 为 True。
- 绝对不要把上述真实密钥写入 `deployment.env` 或 git；`deployment.env.template` 中把 sentiment key 注释在 `.env` 里的写法与“deployment.env 不含密钥”总则冲突，应改为只放 `auth_credentials.json`。

### 4.1 部署代码缺口（已于 Wave S2.5 + Stage2 审计补齐）

以下缺口已在本地分支（Wave S2.5 + Stage2 审计）修复，密钥收敛与 passthrough 通道现已完整；上线前无需再改部署代码：

1. **`drafts/restricted-deploy/docker-entrypoint.py` 的 `auth_keys` 白名单**已含
   `SAGE_STORE_REVIEW_KEY`、`SAGE_STORE_SENTIMENT_ENGINE_KEY`、`SAGE_STORE_SENTIMENT_LLM_API_KEY`，
   含这三个键的 `auth_credentials.json` 可通过入口校验并由 entrypoint 注入环境；同时已放行非密路径键
   `SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE`（仅路径字符串，PEM 原文不得写入 JSON）。
2. **`drafts/restricted-deploy/compose.store.yaml`** app `environment` 只透传非密配置（空默认）：
   `SAGE_STORE_REVIEW_MCP_URL`、`SAGE_STORE_SUPPLY_ACTIVATION_ENABLED`、
   `SAGE_STORE_SENTIMENT_ENGINE_URL`、`SAGE_STORE_SENTIMENT_LLM_BASE_URL`、
   `SAGE_STORE_SENTIMENT_LLM_MODEL`、`SAGE_STORE_SENTIMENT_REVIEWS_JSONL`、
   `SAGE_STORE_V13_AD_REPORTS_JSONL`、`SAGE_STORE_V13_DATA_COLLECT_JSONL`、
   `SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE=/run/secrets/sagepack_private_key.pem`；已移除
   `SAGE_STORE_SENTIMENT_ENGINE_KEY` / `SAGE_STORE_SENTIMENT_LLM_API_KEY` 明文 env 透传与死键
   `SAGE_STORE_WORKFLOW_LIVE_CHARGE_ENABLED`。所有密钥统一收敛至 0400 secrets 文件。
3. **`drafts/restricted-deploy/compose.store-standalone.yaml`**（独立 `sage-store` 栈）app
   `environment` 同样只透传非密配置，已移除 `SAGE_OIDC_CLIENT_SECRET`、sentiment key 明文 env
   与死键 `SAGE_STORE_WORKFLOW_LIVE_CHARGE_ENABLED`（`SAGE_OIDC_CLIENT_SECRET` 须像 `auth_keys`
   白名单其他密钥一样放入 `auth_credentials.json`）；补齐 `SAGE_STORE_V13_AD_REPORTS_JSONL` /
   `SAGE_STORE_V13_DATA_COLLECT_JSONL` 非密路径透传，并挂载 `sagepack_private_key.pem` secret；
   若使用独立栈，仍需把目标域名加入其复用的 `sage-preview` egress 白名单。
4. **`drafts/restricted-deploy/compose.store.yaml` 顶部注释**已更新为当前行为：未启用
   overlay 时提交返回 `409 WORKFLOW_NOT_READY`，不再创建失败运行或预占 credits。
5. **`drafts/restricted-deploy/prod-20261107/deployment.env.template`** 已移除
   `SAGE_STORE_SENTIMENT_ENGINE_KEY` / `SAGE_STORE_SENTIMENT_LLM_API_KEY` 注释占位，
   改为注明密钥一律放 `auth_credentials.json`，`deployment.env` 只保留非密钥项。
6. 仓库根目录无 `docker-compose*.yml` 文件，无额外透传缺口。

### 4.2 `.sagepack` Ed25519 签名私钥（独立 0400 secret 文件）

- 文件路径：`$SAGE_DOCKER_SECRETS_DIR/sagepack_private_key.pem`；属主 `10001:10001`、权限严格 `0400`、
  大小 ≤ 16384 字节，内容为单把 Ed25519 私钥 PEM。不要把 PEM 多行原文写入 `auth_credentials.json`
  （entrypoint 的单行/控制字符校验会拒绝）。
- 挂载与引用：`compose.store.yaml` 与 `compose.store-standalone.yaml` 将该 secret 挂载到容器
  `/run/secrets/sagepack_private_key.pem`，并通过非密路径变量
  `SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE=/run/secrets/sagepack_private_key.pem` 引用；
  `docker-entrypoint.py` 白名单允许在 `auth_credentials.json` 中放该路径键（不放 PEM 原文）。
- 生产启动 fail-fast：当 `SAGE_ENV=production`（`python manage.py migrate` 闭环迁移除外）时，
  `docker-entrypoint.py` 会在 exec 前校验该文件存在、为普通文件、属主为当前进程、权限为 `0400`、
  且可解析为 `Ed25519PrivateKey`；失败时输出固定脱敏错误并退出，避免运行期请求才抛
  `SAGEPACK_SIGNING_KEY_UNCONFIGURED`。
- 本地/test 环境：`backend/store_v2_wave2_bundles.py` 使用固定确定性 Ed25519 测试夹具种子，
  多 worker 进程生成的签名/公钥/artifact_sha256 保持一致；生产缺失私钥仍保持 fail-closed。
  `verify_sagepack_bundle` 强制要求显式 `pinned_public_key_pem`，缺失/空值返回
  `sagepack-public-key-pin-required`，拒绝退化为包内 `publicKeyPem` 自签自证。

后续启用 Store 工作流只需：在宿主 `.env`（`deployment.env`）填第 3 节的非密钥项与
`SAGE_STORE_EGRESS_HOSTS`；在 `auth_credentials.json` 填实际启用路径的密钥；按第 4.2 节准备
`sagepack_private_key.pem`；并按第 5 节补齐 egress 白名单。所有环境变量默认为空，代码默认开关
（`backend/settings.py`）保持 False，空配置下行为不变（诚实 `WORKFLOW_NOT_READY` + 零扣费）。

## 5. Egress 白名单与 compose 叠加顺序

- 统一入口：`drafts/restricted-deploy/prod-20261107/sage-compose.sh`，固定叠加顺序：
  `compose.yaml → compose.offline.yaml → [compose.auth.yaml] → compose.egress.yaml → [compose.alipay.yaml] → [compose.wechat.yaml] → [compose.sales.yaml] → [compose.store.yaml]`。
- `SAGE_COMPOSE_OVERLAYS` 只接受 `auth|alipay|wechat|sales|store`；启用 Store 工作流写入 `store`。`egress` 由脚本无条件追加，**不要**写进 `SAGE_COMPOSE_OVERLAYS`。
- `compose.egress.yaml` 生成 `SAGE_EGRESS_ALLOW`：
  `auth.sagegogo.com,ses.tencentcloudapi.com,captcha.tencentcloudapi.com,sms.tencentcloudapi.com,openapi.alipay.com,api.mch.weixin.qq.com,${SAGE_STORE_EGRESS_HOSTS:-}`
  因此只需设置 `SAGE_STORE_EGRESS_HOSTS`，不要硬改基础白名单；`tests/egress-config-audit.py` 断言 env 为空时基础值严格不变、仅 `egress` 容器可出外网、app 通过 `HTTPS_PROXY=http://egress:3128` 访问。
- `egress_proxy.py` 只接受 `CONNECT host:443`、精确 DNS 名、仅公网解析地址（过滤私网/多播/回环）、TLS 端到端；不解析 HTTP 路径。
- 按启用路径配置 `SAGE_STORE_EGRESS_HOSTS`：
  - `content-review`：`<workbench-host>`（必须与 `SAGE_STORE_REVIEW_MCP_URL` 的 host 完全一致，例如 `ca.luteos.com`）。
  - `user-sentiment-analysis` 路径 A：`<sentiment-engine-host>`。
  - `user-sentiment-analysis` 路径 B：`api.deepseek.com`（或自定义 `SAGE_STORE_SENTIMENT_LLM_BASE_URL` 的 host）。
- 若某 host 无法从大陆机房直连，需要走海外中继：`SAGE_EGRESS_UPSTREAM=<relay-host>:<port>`。注意 `egress_proxy.py` 禁止同一 host 同时在直连白名单与 `SAGE_EGRESS_UPSTREAM_HOSTS`（否则启动报错 `A host cannot be both direct and upstream`），且 `compose.egress.yaml` 的 `SAGE_EGRESS_UPSTREAM_HOSTS` 当前固定为 `oauth2.googleapis.com,www.googleapis.com`；自定义上游 host 需同时改 compose，不应放进 `SAGE_STORE_EGRESS_HOSTS`。`api.deepseek.com` 通常直连，默认放 `SAGE_STORE_EGRESS_HOSTS`。

## 6. 上线执行与回滚验收步骤

1. 备份 `deployment.env`、`$SAGE_DOCKER_SECRETS_DIR/auth_credentials.json`，记录当前 `docker inspect` 的 `config_files` 标签、`SAGE_EGRESS_ALLOW` 与 `SAGE_COMPOSE_OVERLAYS`。
2. 合入第 4.1 节的 entrypoint 白名单缺口（独立栈还需补 compose 透传）。
3. 更新 `deployment.env`：`SAGE_COMPOSE_OVERLAYS` 追加 `store`；填第 3 节非密钥项与 `SAGE_STORE_EGRESS_HOSTS`。
4. 更新 `auth_credentials.json`（0400、10001:10001），只填实际启用路径密钥；并创建
   `$SAGE_DOCKER_SECRETS_DIR/sagepack_private_key.pem`（0400、10001:10001，Ed25519 私钥 PEM，
   参见第 4.2 节）供 Store overlay / 独立栈挂载。
5. 经 `sage-compose.sh` 重建 `egress` 与 `app`（如 `sage-compose.sh up -d --no-deps egress app`；不要 `down -v`、不要 prune）。
6. 容器与配置核验：
   - `sage-compose.sh config` 确认固定叠加顺序与 `SAGE_EGRESS_ALLOW` 含新 host。
   - app 容器内：`manage.py shell -c "from backend import store_review, store_sentiment; print(store_review.configured(), store_sentiment.configured())"`，启用项 True、未启用项 False。
   - app 容器内确认 `SAGE_STORE_SUPPLY_ACTIVATION_ENABLED` 非 `1`、`STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False`。
   - 容器内经 `HTTPS_PROXY` 验证各目标 host `CONNECT ...:443` 成功；未列白名单 host 应被拒。
   - Path B 确认 `/app/store-files/.../reviews_sanitized.jsonl` 存在、可读、逐行合法 JSON。
7. 功能回归：
   - `user-sentiment-analysis` + `SYN0000101`：未配置/已配置下均保持 `0 credit`、`report/reviews/topics` 三件交付、无 `ExecutionLedger`、无 reservation。
   - `user-sentiment-analysis` 真实 ASIN：`preparing` 且未批准上架时仍应返回准备提示；仅在 `listed`/beta 且 `store_sentiment.configured()` 为 True 时走真实推理并产生 ledger。
   - `content-review`：`listed`/beta 且 `store_review.configured()` 为 True 时正常提交真实审核；未配置仍返回 `409 WORKFLOW_NOT_READY` 准备提示。
   - `/api/store/v1/catalog`、`/api/store/workflows`、`/api/desktop/store/workflows` 的供给状态与 `contracts-pin.json`、全部账单开关均未变化。
8. 回滚：恢复旧 `deployment.env` / `auth_credentials.json` 后重建 `egress` 与 `app`；撤下 `store` overlay 或清空 `SAGE_STORE_*` 配置即回到诚实 `WORKFLOW_NOT_READY` + 零扣费示例试跑状态；不要删表、不要删 `store_files` 卷。
