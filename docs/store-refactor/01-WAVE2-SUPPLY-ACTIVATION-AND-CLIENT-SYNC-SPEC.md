# Sage Store V2 · Wave 2「真供给受控点亮与客户端版本拉齐」技术规格书（`to-spec`）

- **文档编号**: `STORE-REFACTOR-01-WAVE2-SPEC`
- **阶段状态**: `to-spec`（公网切流后只读收尾审计已完成 · 等待人工审批后进入开发/运维执行）
- **审计与编制时间**: 2026-12-18（生产只读采样时间戳 `2026-12-18T17:17:54+08:00`）
- **三仓基线锚点**:
  - `Sage-2.0` 生产已上线镜像源码锚点：`5e46681c464802a6064cd2ac7859301b1aacad9d`（宿主机 `81.68.192.59` · `sage-preview` `127.0.0.1:9444` 主站栈）
  - `Sanbao`（桌面宿主仓 `Sage`）源码基线：`d8b04e2726a52e74e6a90c72b3bbb96c8ac63c5c`（已合并 `ADR-0687` `sage://` URL Scheme 注册与五类 `AccessPlan` 挂载器）
  - `Sage-Native-soul`（标准与契约真源仓）：`D-61`～`D-68`（六仓能力来源基线、首批 18 包来源三查与禁抽铁律、合成测试数据授权、`D-66` 追认清单与 `D-68` `docs/contracts/` 跨产品契约真源）
- **商业与安全红线（Wave 2 全程锁定不变）**:
  - `BILLING_SALES_ENABLED=False`、`BILLING_CREDITS_PURCHASE_ENABLED=False`、`BILLING_ALIPAY_LIVE_ENABLED=False`、`BILLING_WECHAT_LIVE_ENABLED=False`（线上零人民币实扣）；
  - Store 侧全部连接器与 `AccessPlan` 权限上限严格锁定 `permission_tier='read_only'`（零外部电商店铺高危写穿透）。

---

## 1. 生产宿主机旧 `8003` 独立 Store 栈只读退役前审计与停机释放 SOP

### 1.1 容器拓扑、Compose 路径、资源占用与流量实测（只读采样）

`store.sagegogo.com` 四条工具端点（`/mcp/v1`、`/oauth/device`、`/oauth/token`、`/install/market.md`）及网页 `301` 跳转已于 `2026-12-18 16:01:34+08:00` 100% 切入 `127.0.0.1:9444`（`sage-preview` 主站栈）。经 SSH 只读核查宿主机 `81.68.192.59`：

| 核查维度 | `sage-store-web-1`（旧网关层） | `sage-store-app-1`（旧应用层） | 汇总 / 核查结论 |
| :--- | :--- | :--- | :--- |
| **镜像与 Tag** | `sage-store-web:a1c07118e51a...` | `sage-store:a1c07118e51a...` | 旧代际 `a1c07118`（已运行 4 天） |
| **监听端口** | `127.0.0.1:8003 -> 8080/tcp` | 仅容器内网 `8000/tcp` | 仅宿主机回环口暴露 `8003` |
| **Compose 归属** | 项目 `sage-store` · `/opt/sage-store/compose.store-standalone.yaml` | 同左（含 `/opt/sage-store/.env`） | 无独立 DB 容器，挂载主站共享 secrets |
| **实时内存 / 配额** | `10.24 MiB / 128 MiB`（`8.00%`） | `152.7 MiB / 1 GiB`（`14.91%`） | **合计占用 `162.94 MiB`**（配额 `1.125 GiB`） |
| **实时 CPU / PIDs** | `0.83%` / `21` PIDs | `0.01%` / `4` PIDs | **合计 CPU `0.84%`**（仅内部健康检查） |
| **近 30 分钟新流入请求** | **`0` 条**（`docker logs --since 30m` = `0` 行） | **`0` 条**（剔除 `/health/ready` 后 `0` 行） | 最后外部请求停于切流前 `2026-12-18T07:53:14Z`（`15:53:14+08:00` `GET /install/market.md`） |
| **宿主机活动配置引用** | `/etc/nginx/conf.d/*`、`/etc/cron*`、`/etc/systemd/system/*` 均 **`0` 命中** | 同左 | 仅历史备份 `/etc/nginx/backups/store.sagegogo.com.conf.pre-9444-20261218_160134` 含 `8003` |

### 1.2 数据库连接拓扑与脱敏历史记录对比

经在 `sage-store-app-1` 与 `sage-preview-app-1` 内执行只读元数据核验（`SELECT inet_server_addr(), current_database(), current_user, pg_postmaster_start_time()`）：

> [!IMPORTANT]
> **核心拓扑事实**：旧 `8003` 栈（`sage-store-app-1`）并未挂载独立数据库，而是通过外部网络 `sage-preview_backend` **直连主站同一个 PostgreSQL 容器 `sage-preview-db-1`**（`172.19.0.2:5432`，数据库 `sage_preview`，角色 `sage_runtime`，实例启动时间 `2026-12-09 13:48:16.892017+00:00`）。因此**旧 `8003` 栈在数据库层不存在任何主站库缺失的孤立历史行**；唯一物理隔离的专属 Docker 卷 `sage-store_store_files` 实测常规文件数亦为 **`0`（`0 B`）**。

| 数据表 / 存储对象 | 旧 `8003` 栈读数 | 主站 `9444` 栈读数 | 脱敏状态与时间范围（UTC） | 差异与迁移需求 |
| :--- | :--- | :--- | :--- | :--- |
| `StoreWorkflow` | `8` 行 | `8` 行 | 8 条均 `status='preparing'`，`status_changed_at=None` | **零差异（同库同表）** |
| `StoreDemandSignup` | `0` 行 | `0` 行 | `None` | **零差异** |
| `StoreApiKey` / `StoreKeyCall` | `0` 行 / `0` 行 | `0` 行 / `0` 行 | `None` | **零差异** |
| `StoreQuote` / `StoreRun` / `StoreFile` | `0` / `0` / `0` 行 | `0` / `0` / `0` 行 | `None` | **零差异** |
| `StoreDeviceAuth`（OAuth 设备码） | `1` 行 | `1` 行 | `state='pending'`，`2026-12-17 21:12:32.826021+00:00`（上线冒烟产生） | **零差异（同库同表）** |
| `StoreBetaAccess` / `StoreAppeal` | `0` 行 / `0` 行 | `0` 行 / `0` 行 | `None` | **零差异** |
| V2 新增表（`StoreGapFeedback` / `StoreOfficialReviewRecord` / `StoreAccessPlan` / `StoreAccessReceipt` / `CapabilityCandidateRecord`） | 旧镜像 ORM 未映射（物理同库） | 全部 `0` 行 | `None` | **零历史积压** |
| Docker 卷 `store_files` | `sage-store_store_files`: **`0` 文件 (`0 B`)** | `sage-preview_store_files`: **`0` 文件 (`0 B`)** | 无任何用户上传图或交付物残留 | **零文件需搬迁** |

### 1.3 24h 观察期后零数据丢失归档与停机释放内存 SOP（待人工批准后执行）

- **准入时间窗**：切流满 24 小时后（即 **`2026-12-19 16:02:00+08:00` 之后**），经人工批准按以下 4 步执行。
- **最高安全禁令**：旧 `8003` 栈复用了主站外部网络 `sage-preview_backend`、`sage-preview_egress_internal`、外部卷 `sage-preview_avatars` 及宿主机共享密钥目录 `/opt/sage-docker-preview/shared/secrets`。**严禁执行 `docker compose down -v`、严禁执行 `docker volume prune`、严禁触碰 `sage_preview` 数据库任何表数据！**

```bash
# Step 1：停机前二次确认近 24h 零新请求（输出必须为 0）
test "$(docker logs --since 24h sage-store-web-1 2>&1 | wc -l | tr -d ' ')" = "0"
test "$(find /var/lib/docker/volumes/sage-store_store_files/_data -type f | wc -l | tr -d ' ')" = "0"

# Step 2：零数据丢失冷归档（保存容器日志、Compose 配置与镜像 ID 台账，权限锁死 0700）
TS="$(date +%Y%m%d_%H%M%S)"
ARCH_DIR="/var/backups/sage/retired_sage_store_8003_${TS}"
install -d -m 0700 "${ARCH_DIR}"
docker logs sage-store-web-1 > "${ARCH_DIR}/sage-store-web-1.log" 2>&1
docker logs sage-store-app-1 > "${ARCH_DIR}/sage-store-app-1.log" 2>&1
docker inspect sage-store-web-1 sage-store-app-1 | python3 -c '
import json, sys
data = json.load(sys.stdin)
for c in data:
    c.get("Config", {}).pop("Env", None)
print(json.dumps(data, indent=2))
' > "${ARCH_DIR}/containers-inspect-redacted.json"
cp -a /opt/sage-store "${ARCH_DIR}/opt-sage-store-copy"
(cd "${ARCH_DIR}" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS)

# Step 3：优雅停机释放 ~163 MiB 内存并关闭容器自启（保留容器与镜像 7 天冷备期，不删任何卷/网络）
docker update --restart=no sage-store-web-1 sage-store-app-1
docker compose -p sage-store -f /opt/sage-store/compose.store-standalone.yaml stop

# Step 4：停机后验证 8003 已释放且主站 9444 + store.sagegogo.com 四端点 100% 健康
! ss -lntp | grep -q ':8003 '
curl -fsSI https://sagegogo.com/health/ready | head -n 1
curl -fsSI https://store.sagegogo.com/install/market.md | head -n 1
```

- **一键恢复命令（One-Command Rollback，10 秒内恢复旧 `8003` 栈运行）**：
  ```bash
  # 1) 恢复旧 8003 容器运行与自启策略
  docker compose -p sage-store -f /opt/sage-store/compose.store-standalone.yaml start && \
  docker update --restart=unless-stopped sage-store-web-1 sage-store-app-1
  # 2) （仅当需连同子域名流量一并回切 8003 时执行）还原 Nginx 备份并热重载
  cp -a /etc/nginx/backups/store.sagegogo.com.conf.pre-9444-20261218_160134 /etc/nginx/conf.d/store.sagegogo.com.conf && \
  nginx -t && systemctl reload nginx
  ```
- **7 天冷备期满后终态清理（可选，另行审批）**：确认无回退需求后执行 `docker compose -p sage-store -f /opt/sage-store/compose.store-standalone.yaml down`（**不带 `-v`**，仅移除停止容器与独立桥接网 `sage-store_store_net`）及 `docker volume rm sage-store_store_files`（确认 0 文件后）。

---

## 2. `WP-W2-01` · 首批 6 条已接执行器工作流的 `store-official` 五道硬门准入与受控试跑点亮

### 2.1 代码与生产实态差距核对（6 条 `RUNNABLE` 工作流逐条前置条件表）

经核对 `backend/store_runs.py:26-31`、`store_review.py:31-39`、`store_sentiment.py:55-76`、`store_v13_executors.py:87-120`、`settings.py:185-281` 及生产 `sage-preview-app-1` / `sage-preview-egress-1` 实时读数，当前线上 **4 项重大未就绪阻塞点**如下：
1. **执行器凭据与语料全未注入**：线上 `EXECUTOR_CONFIGURED` 对全部 6 条工作流均实测为 `False`（诚实返回 `NOT_CONFIGURED` / `ENGINE_UNAVAILABLE` 并自动 `0 credit` 释放预占）；
2. **出站代理 `egress` 未放行执行器域名**：线上 `sage-preview-egress-1` 的 `SAGE_EGRESS_ALLOW` 当前仅含 `auth.sagegogo.com` 与腾讯云 SES/Captcha/SMS 域名，尚未配置 `SAGE_STORE_EGRESS_HOSTS`（若不放行外部审核台或 LLM 域名，`http://egress:3128` 会直接拦截出站 TLS CONNECT）；
3. **生产库 `is_staff` 评审账号数为 `0`**：线上 `User.objects.filter(is_staff=True, is_active=True).count() == 0`（总用户数 `3`），无法满足 `/internal/store-official/` 强制要求的 **3 名互异 `is_staff` 账号三权分离**（`store_internal_official.py:505, 687-700, 769`）；
4. **占位价双重硬锁（`price_placeholder=True`）**：`backend/store_catalog.py:161-164` 中 8 条工作流均为 `(credits, True)`，同时阻断 `review_decide(verdict='publish')`（返 `409 GATE_PRICING_PLACEHOLDER_BLOCKED`，`store_internal_official.py:792-800`）与 `manage.py store_workflow_status <slug> listed`（抛 `PRICE_PLACEHOLDER`，`store_workflow_status.py:34-35`）。

#### 6 条可执行工作流生产受控点亮前置条件矩阵

| 序号 | 标准 `slug`（兼容别名） | 执行引擎模块 | 必需环境变量 / 密钥 / 语料落点 | `SAGE_STORE_EGRESS_HOSTS` 出站白名单 | 代码硬配额、并发上限与免计费保护 | 商业实扣锁定 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `content-review`<br>(`industrial-content-audit`) | `backend/store_review.py`<br>(`content-audit-mcp/v1`) | • `deployment.env`: `SAGE_COMPOSE_OVERLAYS` 追加 `store`，设 `SAGE_STORE_REVIEW_MCP_URL=https://<workbench>/mcp`<br>• `auth_credentials.json` (`10001:10001`, `0400`): 注入 `SAGE_STORE_REVIEW_KEY="<key_id>.<secret>"` | `<workbench-host>`（如 `ca.luteos.com`） | • 并发上限 `5` (`STORE_REVIEW_CONCURRENT_JOBS`)<br>• 单账户日上限 `200` 张、全站日上限 `500` 张 (`settings.py:240-242`)<br>• 单次 `≤20` 张 (`MAX_UNITS=20`)、单图 `≤20MB`<br>• 首单免费试用 `5` 张 (`TRIAL_UNITS=5`)；整图无可判定规则自动 `0 credit` | 4 项 `BILLING_*_ENABLED=False` 保持关闭；仅消耗账户获批赠送/内测 Credits 或白名单 `0 credit` |
| 2 | `user-sentiment-analysis` | `backend/store_sentiment.py`<br>（专有引擎轨 **或** LLM+本地公开评论语料轨） | **路径 A（内部引擎）**：`SAGE_STORE_SENTIMENT_ENGINE_URL` + `auth_credentials.json` 内 `SAGE_STORE_SENTIMENT_ENGINE_KEY`（`≥16` 字符）<br>**路径 B（受控试跑推荐）**：`auth_credentials.json` 内 `SAGE_STORE_SENTIMENT_LLM_API_KEY` + `deployment.env` 内 `SAGE_STORE_SENTIMENT_LLM_BASE_URL`（默认 `https://api.deepseek.com`）、`SAGE_STORE_SENTIMENT_LLM_MODEL=deepseek-chat` + 只读语料 `/app/store-files/corpora/reviews_sanitized.jsonl` (`SAGE_STORE_SENTIMENT_REVIEWS_JSONL`) | 路径 A 引擎域名 **或** `api.deepseek.com` | • 并发上限 `3` (`STORE_SENTIMENT_CONCURRENT_JOBS`)<br>• 超时 `20s/30s`、单交付物 `≤8MB`<br>• 有效公开评论 `<30` 条 (`sample_tier='insufficient'`) 自动未计费解冻 | 同上（零人民币实扣） |
| 3 | `data-collect`<br>(`external-data-collection`) | `backend/store_v13_executors.py` | • `deployment.env`（及 `compose.store.yaml` 透传）注入 `STORE_V13_DATA_COLLECT_JSONL=/app/store-files/corpora/public_collect_sanitized.jsonl`（纯公开脱敏语料，零登录态/零买家 PII） | 无需新增公网出站（本地受控语料检索） | • 单次 `1..500` 条 (`MAX_COLLECT_RECORDS=500`)，时间窗 `1..365` 天，`≤12` 个字段<br>• `0` 条有效记录自动 `SAMPLE_INSUFFICIENT` 零扣费 | 同上（零人民币实扣） |
| 4 | `ad-diagnosis` | `backend/store_v13_executors.py` + MCP `sage_ad_diagnosis` | • 复用 `SAGE_STORE_SENTIMENT_LLM_API_KEY` / `_BASE_URL` / `_MODEL`<br>• 网页/MCP 支持直接传入 `report_rows`（`1..500` 行内联报表）；为使目录探测 `_executor_configured('ad-diagnosis')` 为 `True`（`store_v2_catalog.py:131` 无参调用），须同时配置 `STORE_V13_AD_REPORTS_JSONL=/app/store-files/corpora/ad_reports_synthetic.jsonl` | `api.deepseek.com`（与情绪分析共享） | • `report_rows` 上限 `500` 行，`period_days` `1..365` 天<br>• `<1` 行 (`MIN_AD_ROWS=1`) 自动零扣费；输出纯只读建议，绝不写线上广告出价/预算 | 同上（零人民币实扣） |
| 5 | `voc-opportunity-insight` | `backend/store_v13_executors.py` | • 复用 `SAGE_STORE_SENTIMENT_LLM_API_KEY` + `SAGE_STORE_SENTIMENT_REVIEWS_JSONL` | `api.deepseek.com` | • 竞品引用 `≤5` 个，时间窗 `30/90` 天<br>• 有效评论样本 `<5` 条 (`MIN_VOC_SAMPLES=5`) 自动 `SAMPLE_INSUFFICIENT` 零扣费 | 同上（零人民币实扣） |
| 6 | `voc-nps-estimation` | `backend/store_v13_executors.py` | • 复用 `SAGE_STORE_SENTIMENT_LLM_API_KEY` + `SAGE_STORE_SENTIMENT_REVIEWS_JSONL` | `api.deepseek.com` | • 时间窗 `30/90` 天，有效评论 `<5` 条自动零扣费<br>• 报告强制标注「公开评论代理测算区间，非问卷直采 NPS」 | 同上（零人民币实扣） |

> [!WARNING]
> **环境变量透传补齐点（Wave 2 实施必查）**：当前 `backend/settings.py:246-261` 已读取 `SAGE_STORE_SENTIMENT_LLM_*` 与 `SAGE_STORE_SENTIMENT_REVIEWS_JSONL`，但尚未将 `STORE_V13_AD_REPORTS_JSONL` 与 `STORE_V13_DATA_COLLECT_JSONL` 绑定至 `os.environ`，且 `drafts/restricted-deploy/compose.store.yaml` 仅透传了 `SAGE_STORE_REVIEW_MCP_URL`。Wave 2 施工包须在 `settings.py` 与 `compose.store.yaml` 中补齐上述 6 个非敏感环境变量的声明式读取与透传（API Key 仍严格只进 `auth_credentials.json`）。

### 2.2 `/internal/store-official/` 三权分离五道硬门准入与状态受控切换 SOP

为彻底杜绝绕过内部评审台直接裸刷数据库或无单切状态，Wave 2 采用**「两阶段渐进点亮 + 评审单号硬绑定」**标准操作流：

```mermaid
flowchart LR
  P0["前置：开通 3 名互异 is_staff 账号\n+ 注入执行器凭据 & egress 白名单"]
  S1["角色 A（制作提交人）\nPOST /api/store/internal/official/reviews\n生成 ORV-YYYYMMDD-XXXX"]
  S2["角色 B（独立验收人 != A）\nPOST .../verify 逐项核验五道硬门\nverdict -> verified_ready"]
  B1["阶段 2A：受控白名单试跑（preparing 期）\nmanage.py store_beta add <slug>\n仅白名单账户 0 credit 真实试跑"]
  S3["角色 C（签发发布人 != A, B）\n解除 price_placeholder 后 POST .../decide(publish)\n自动落盘 CapabilityCandidateRecord 账本"]
  B2["阶段 2B：状态核对 / 紧急熔断回退\nmanage.py store_workflow_status\n强制校验已终裁 ORV 单号"]
  P0 --> S1 --> S2 --> B1 --> S3 --> B2
```

#### 标准执行步骤
1. **步骤 0 · 实名三权分离账号就绪（对标 `D-64`）**：
   - 3 名不同自然人先通过主站 Logto OIDC 完成一次真实登录建档，再由运维通过受控命令将 3 个对应 `User` 置为 `is_staff=True`（绝对禁止创建共享公用账号，亦不授予不必要的 `is_superuser`）：
     - **角色 A（Producer / 制作提交人）**：工作包研发负责人；
     - **角色 B（Verifier / 独立验收人）**：独立 QA / 治理核验人（对应 `D-64` 独立验收角色）；
     - **角色 C（Publisher / 终裁签发人）**：产品/合规发布签发人。
   - 数据库层 `StoreOfficialReviewRecord` 已由行锁 `select_for_update` 与双重 CheckConstraint（`store_official_sod_submit_verify`、`store_official_sod_decide_distinct`，`models.py:1126-1133`）物理封死任意一人兼任两角（违者返 `409 SEPARATION_OF_DUTIES_VIOLATION`）。
2. **步骤 1 · 角色 A 登录 `/internal/store-official/`（经容器网关 Basic Auth + OIDC 会话双重鉴权）提交候选单**：
   - 逐条提报 6 条工作流（`asset_kind='workflow'`，填写三元版本号 `capability_standard_version`、`solution_release_version`、`engine_interface_version`），系统签发唯一单号 `ORV-YYYYMMDD-XXXX`（初始态 `pending_verification`）。
   - **合规填写注意**：`store_internal_official.py:222, 383` 对 `submission_notes` 与五门 `evidence` 启用了实时污染拦截正则，证据文本中**不得字面拼写**受限历史仓缩写或 `B0...` 格式真实商品编码（应写明「Clean-Room 禁词扫描 0 命中，合成夹具 `SYN0000101~103` 验证通过」），否则接口会拒绝并返回 `422 SANITIZATION_FAILED`。
3. **步骤 2 · 角色 B 独立核验五道准入硬门（`POST /api/store/internal/official/reviews/<ORV>/verify`）**：
   - 逐门录入 `passed: true`、`status: "passed"` 与可复核证据摘要（SHA-256 / 测试日志路径）：
     1. `gate_1_contract_and_pricing`：许可证、三元版本契约与 Clean-Room 禁词扫描 `0` 命中；
     2. `gate_2_clean_room_provenance`：特定品牌名与客户真实商品编码 100% 剥离；
     3. `gate_3_d64_synthetic_fixture`：`D-64` 合成夹具（`synthetic: true`）正反例及低样本 `0 credit` 退回回归通过；
     4. `gate_4_cost_quota_and_appeal`：离线盲测、日配额/单次上限、`ExecutionLedger` 成本隔离与 3 天申诉退费闭环核验通过；
     5. `gate_5_d04_05_seller_redaction`：卖家公开 API 与 DOM 扫描 `D04-05` 内部研发编码 `0` 泄漏。
   - 五门全绿后，单据跃迁为 `verdict='verified_ready'`，写入 `store.official_review_verified` 审计事件。
4. **步骤 3 · 阶段 2A 受控沙盒/白名单零扣费试跑（保持公开面 `preparing` + `price_placeholder=True`）**：
   - 在正式向全量登录卖家开放 `listed` 前，运维凭已达 `verified_ready` 的 `ORV` 单号，将内部验收计费账户加入 `StoreBetaAccess`：
     ```bash
     manage.py store_beta add <slug> --account <BILLING_ACCOUNT_UUID> \
       --operator "<verifier_username>" \
       --reason "Controlled trial authorized by verified review ORV-YYYYMMDD-XXXX" --confirm
     ```
   - 效果：未授权公众看到的目录仍为 `preparing`（仅开放合成样例预览与缺口登记）；白名单账户看到的 `declared_supply_state` 为 `'runnable'`，且所有报价单强制 `quote.beta=True`、**实扣 `0 credit` / `0 RMB`**，在生产真实链路完成端到端交付、停止释放（`D08-08`）与事项绑定验收。
5. **步骤 4 · 阶段 2B 正式签发点亮（`publish`）与 `store_workflow_status` 运维受控闭环**：
   - **前置条件**：业务负责人书面确认该工作流单次结果 Credits 定价（非人民币收费，4 项 `BILLING_*_ENABLED` 仍维持 `False`），在代码中将 `backend/store_catalog.py:161-164` 对应 `slug` 的 `price_placeholder` 由 `True` 切换为 `False` 并随发布包上线。
   - **终裁签发**：角色 C 在 `/internal/store-official/` 对该 `ORV` 单执行 `decide(verdict='publish', decision_reason='...')`。后端在同一数据库事务内（`store_internal_official.py:778-831`）：
     1. 实时重扫卖家序列化投影 `scan_seller_payload_leaks == []` 且校验 `price_placeholder == False`；
     2. 将 `StoreWorkflow.status` 切换为 `'listed'` 并写入 `StoreWorkflowAudit`；
     3. 向控制面不可变事件账本追加 `CapabilityCandidateRecord(admission_state='published')` 与 2 条 `CompetencyEvidenceRecord`（受 PG `trg_immutable_*` 触发器保护，永久不可篡改/删除）。
   - **运维命令防绕过加固契约**：在 Wave 2 施工包中对 `backend/management/commands/store_workflow_status.py` 增加硬门——当目标状态为 `listed` 时，强制要求传入 `--review-number ORV-YYYYMMDD-XXXX` 并在事务内校验 `StoreOfficialReviewRecord.objects.filter(review_number=..., candidate_slug=slug, verdict='publish').exists()`（缺失或未终裁直接抛 `CommandError('OFFICIAL_REVIEW_PUBLISH_REQUIRED')`）；当目标状态为 `preparing`（线上异常一键熔断下架）时免除该前置，保留 10 秒级止血能力。**严禁任何人员通过 `psql` / `dbshell` 直接 `UPDATE backend_storeworkflow`！**

---

## 3. `WP-W2-02` · 首批非工作流资产（`.sagepack` 知识包 + `SKILL.md` 技能包）破零供给流水线

### 3.1 首批破零资产选型与 `D-61` / `D-63` 六仓清洗铁律

对照灵魂仓 `D-61`（`paper_to_skills` 仅作方法蒸馏线索，不作直接已实现证明）与 `D-63`（逐源「许可 / 内容剥离 / 数据范围」三查、严禁采用受限历史仓 `SRC-009` / `SRC-015` / `SRC-179` 正文、冻结 `source_revision`），首批选定 **2 个知识包（`.sagepack`）+ 2 个原子技能包（`SKILL.md`）** 构建零商业风险通用供给：

| 资产类别 (`asset_kind`) | 注册表 `slug` | 目标版本与引擎接口 | 当前 `store_v2_registry.py` 状态 | 内容边界与 `D-63` 清洗准则 |
| :--- | :--- | :--- | :--- | :--- |
| **官方知识包**<br>(`knowledge_base`) | `platform-general-compliance-pack` | `1.2.1` · `sage-pack-v1`<br>(`scope='sage_pack'`) | `runnable`（仅元数据，尚无签名 `.sagepack` 实体载荷） | 基于公开电商平台主图留白、禁用极限词与基础标示规范全新编写结构化条款 Markdown + 核查表模板；**零特定客户品牌、零真实 `B0...` 商品编码、零受限历史仓文本**。 |
| **官方知识包**<br>(`knowledge_base`) | `eu-packaging-epr-compliance-pack` | `1.0.0` · `sage-pack-v1`<br>（由 `0.8.0` / `gap-pack-v1` 升格） | `explicit_gap`（破零目标：由显式缺口升格为真实可挂载包） | 依据欧盟公开包装法规（PPWR / Triman / 绿点公开公开导则）整理多语种环保回收标识核对清单；显式声明「不替代法定税务/EPR 代理申报」。 |
| **原子技能包**<br>(`skill`) | `safety-distance-measure` | `1.0.0` · `skill-cv-v1` | `preparing` | 交付标准 `SKILL.md`（YAML Frontmatter + 四边安全留白像素占比测算规程與 JSON 输出契约），供 `content-review` 与 `creative-compliance-workbench` 挂载复用。 |
| **原子技能包**<br>(`skill`) | `review-topic-clustering` | `1.0.0` · `skill-nlp-v1` | `preparing` | 交付标准 `SKILL.md`（多语种公开评论按场景/结构故障/尺码/包装四维聚类与原话引文绑定规程），供 VOC 系列工作流与工作台复用。 |

### 3.2 从构建签名、五道门准入到 `Sanbao` 本地挂载的 5 步端到端闭环

> [!IMPORTANT]
> **跨仓链路关键弥合点（代码核查发现）**：`Sanbao@d8b04e272` 的 `access-plan-item-mounters.ts`（第 `300-366`、`599-681` 行）已完整实现 `.sagepack` Ed25519 验签解包（`importSagepack`）与 `SKILL.md` AST 安全扫描落盘（`scanSkillContentSecurity` + `installSkillFiles`），但其数据源依赖 `AccessPlanComponentSupplementalSpecs`（`specs.knowledgeBases[slug].sagepackBundle` 与 `specs.skills[slug].files`）。而 `Sage-2.0` 当前 `backend/store_v2_access.py:466-494` 签发的 `payload_json` 仅含资产目录元数据，未附带真实包体——若不补齐包体下发桥，`Sanbao` 仅会挂载空条目知识库或 4 行占位 `SKILL.md`。

```mermaid
sequenceDiagram
  participant Build as 离线构建器 (Clean-Room)
  participant Official as /internal/store-official/ (三权分离)
  participant Store as Sage-2.0 (Registry + AccessPlan API)
  participant Host as Sanbao 桌面端 (d8b04e272)

  Build->>Build: 1. D-63 三查 + stripSagepackSensitiveText<br/>Ed25519 签名 .sagepack / AST 预检 SKILL.md
  Build->>Store: 2. 落盘只读制品 backend/store_bundles/<slug>@<ver>.json<br/>更新 store_v2_registry.py (gap -> preparing)
  Official->>Store: 3. 三名 is_staff 完成五道硬门 -> decide(publish)<br/>写入 CapabilityCandidateRecord (declared_supply_state -> runnable)
  Store->>Host: 4. 卖家生成 AccessPlan -> sage://store/access-plan?code=AP-...<br/>Host 凭 Bearer JWT 拉取快照 + 签名 component_bundles
  Host->>Host: 5. importSagepack(pinnedPublicKeyPem) / scanSkillContentSecurity<br/>原子写入 $SAGE_ROOT (0700/0600) + 7 维门禁全绿
  Host->>Store: 6. POST /api/desktop/store/access-plans/{code}/receipts<br/>回传宿主签名 AccessReceipt (overall_state='succeeded')
```

#### 5 步最小闭环实施规格
1. **Step 1 · Clean-Room 离线构建与 Ed25519 签名**：
   - **`.sagepack` 构建**：严格遵循 `Sanbao` `sagepack-bundle.ts` 的 `sage.sagepack.v1` Schema（文件数 `≤64`、单文件 `≤5 MiB`、安全相对路径无 `..`），经 `stripSagepackSensitiveText` 剥离任何潜在私钥/Bearer/Cookie/本机绝对路径后，对键排序 canonical `manifest` JSON 使用官方离线持有的 Ed25519 私钥生成签名，输出 `{ manifest, publicKeyPem, signature }`；对应公钥 `STORE_OFFICIAL_SAGEPACK_PUBLIC_KEY_PEM` 固定钉死（pin）在 `Sage-2.0` 与 `Sanbao` 验签常量中。
   - **`SKILL.md` 构建**：编写带标准 `--- name / version / description ---` 头部的纯声明式 Markdown 技能规程（不夹带动态远程下载执行脚本），在构建期预跑 `Sanbao` `scanSkillContentSecurity` 静态规则与 `Sage-2.0` `CLEAN_ROOM_RE` / `ASIN_RE` / `D04-05` 禁词扫描，确保 100% 零命中。
2. **Step 2 · 灵魂仓契约登记（`D-68`）与 `store_v2_registry.py` 对齐**：
   - 先在 `Sage-Native-soul/docs/contracts/` 登记 `AccessPlan` 扩展字段 `component_bundles`（可选只读载荷映射，保持向后兼容并双端跑 consumer contract test）；
   - 将签名产物存入 `Sage-2.0` `backend/fixtures/store_bundles/<slug>@<version>.json`（只读随镜像打包，记录制品 `bundle_sha256`）；
   - 在 `backend/store_v2_registry.py` 中将 `eu-packaging-epr-compliance-pack` 的 `versions` 升为 `('1.0.0', '1.0.0', 'sage-pack-v1')`（使其匹配 `Sanbao` `STORE_V2_ENGINE_INTERFACE_RE`），`static_supply_state` 由 `'explicit_gap'` 改为 `'preparing'`（**注意**：此时尚未经评审台 `publish`，公开目录仍诚实显示 `preparing`，直到评审通过才自动变更为 `runnable`）。
3. **Step 3 · `/internal/store-official/` 三权分离准入点亮**：
   - 按 `§2.2` 同一三权分离流程，由 3 名互异 `is_staff` 对上述知识包（`asset_kind='knowledge_base'`）与技能包（`asset_kind='skill'`）完成提报、五道硬门核验与 `decide(verdict='publish')`。
   - 终裁通过后，`CapabilityCandidateRecord(admission_state='published')` 落库；`backend/store_v2_catalog.py:326-328` 自动将其公开目录 `declared_supply_state` 由 `'preparing'` 动态投影为 **`'runnable'`**（无需任何额外裸库修改）。
4. **Step 4 · `AccessPlan` Claim-Check 下发签名制品**：
   - 卖家在 `/store/my/access-plan/` 勾选上述知识包/技能包（或勾选依赖它们的工作流，由 `_expand_plan_items` 自动闭包展开 `dependencies.all`）并配置 6 维经营范围，生成 `AP-YYYYMMDD-XXXX`；
   - 点击「在 Sage 桌面端打开」（触发 `sage://store/access-plan?code=AP-YYYYMMDD-XXXX`，零凭据夹带）或下载离线 `.sage-plan.json`；
   - `Sanbao` 凭 Logto Bearer JWT（`scope=desktop.store`）+ `X-Billing-Account` 调用 `GET /api/desktop/store/access-plans/<plan_code>`，服务端在校验该资产存在 `CapabilityCandidateRecord(admission_state='published')` 后，随响应附上只读签名 `component_bundles`（含 `sagepackBundle` + `pinnedPublicKeyPem` 与 `SKILL.md` `files`）。
5. **Step 5 · `Sanbao` 本地验签落盘与四态 `AccessReceipt` 回传**：
   - `Sanbao` `AccessPlanCoordinator` 校验 `frozenPlanDigest` 一致性，调用 `importSagepack(bundle, { pinnedPublicKeyPem })` 验签解包写入本地知识中心（`ownershipScope='sage_pack'`），调用 `scanSkillContentSecurity` + `installSkillFiles` 原子写入 `$SAGE_ROOT` 技能目录并更新 `extensions` 用户层注册表；
   - 本地 `WP-D08-10` 7 维布尔门禁 `[mounted, observed, enabled, approved, compatible, authorized, available]` 全绿后，经 `0600` 持久化回执队列向 `POST /api/desktop/store/access-plans/<plan_code>/receipts` 回传 `overall_state='succeeded'`，Store 端「我的能力 → 已拥有能力」实时点亮已挂载徽标。

---

## 4. `WP-W2-03` · `Sanbao` 新公证桌面包（含 `ADR-0687` `sage://` 协议）与官网下载页同步流水线

### 4.1 现有下载分发与自动更新机制盘点（线上 `0.2.7` vs `Sanbao@d8b04e272`）

经核查生产宿主机 `/opt/sage-downloads`、`Sage-2.0` 构建网关链路与 `Sanbao/packaging-sage/`：

1. **宿主机单点只读挂载机制（零额外容器、零重启热更新源）**：
   - 宿主机目录 `/opt/sage-downloads`（由 `deployment.env` `SAGE_DOWNLOADS_DIR=/opt/sage-downloads` 指定）通过 `compose.yaml:158` 以只读卷挂载至 `sage-preview-web-1` 的 `/srv/sage/dist/downloads:ro`。
   - 容器 Nginx（`drafts/restricted-deploy/docker-nginx.conf:199-208`）同时提供两条公网访问路径：
     - **官网手动下载轨**：`GET /downloads/Sage-<VER>-arm64.dmg` → 命中 `/srv/sage/dist/downloads/Sage-<VER>-arm64.dmg`；
     - **Squirrel.Mac 自动更新轨**：`GET /releases`（`302`）→ `GET /releases/latest-mac.json`（`alias /srv/sage/dist/downloads/`，因无 `?v=` 查询串自动匹配 `Cache-Control: no-cache`）→ 客户端按 JSON 内 `url` 拉取 `https://sagegogo.com/releases/Sage-<VER>-mac.zip` 并校验 `sha256`。
   - **线上 `/opt/sage-downloads` 实测现存文件**：
     - `Sage-0.2.7-arm64.dmg`（`618 MiB`，SHA-256 `21cb744e7a61ba135ad0656267bcc7f5562f8367ba58f449d74d0587824bad6f`）
     - `Sage-0.2.7-mac.zip`（`450 MiB`，SHA-256 `ed382574217610ec6c5beee04517c0dcd098ab5e0ba7cfbd5728fec5623edd96`）
     - `latest-mac.json`（`786 B`，`currentRelease: "0.2.7"`，最后修改 `2026-12-14 16:17+08:00`）
     - 另有历史遗留包 `Sage-0.2.3-arm64.dmg`（`611 MiB`）与 `Sage-0.2.6-arm64.dmg`（`626 MiB`，属主 `501:games`）。
2. **`Sanbao` 端 `sage://` 打包就绪度**：
   - `Sanbao@d8b04e272` 已在 `packaging-sage/assemble.sh` 中集成 `scripts/write-url-types.mjs`，构建时向 `Sage.app/Contents/Info.plist` 写入 `CFBundleURLTypes`（`CFBundleURLName="com.lute.sage.urlscheme"`、`CFBundleURLSchemes=["sage"]`），并由 `scripts/verify-bundle.mjs` 强制断言存在；`packaging-sage/product.json` 当前版号为 `0.2.11`（发布 Wave 2 正式包时确认定版号为 `<VER>`，如 `0.2.11` 或 `0.2.12`）。
3. **`Sage-2.0` 官网下载页静态真源文件清单（共 3 处必改源 + 2 处编译产物）**：
   - `build.py:51`：`PAGE_DESCRIPTIONS['download']` 中英文页面 `<meta name="description">` / `og:description` / `twitter:description` 版本号；
   - `src/pages/download.html:2-4`：中文下载页版号标题（`Sage <VER>`）、徽标（`v<VER> · 已公证`）、文件名与体积（`Sage-<VER>-arm64.dmg · <SIZE_MB> MB`）、下载链接（`/downloads/Sage-<VER>-arm64.dmg`）、`SHA-256：<DMG_SHA256>` 及版本说明；
   - `src/localize_en.py:846-866`：上述 6 条中文文案逐字精确匹配的英文翻译映射表（`build.py` 依赖精确键值替换生成 `pages/download-en.html` 与 `dist/pages/download-en.html`，漏改任一行会导致英文页残留中文并触发 `tests/bilingual-content-audit.cjs` 红灯）；
   - （可选默认值同步）`backend/store_v2_access.py:669`：回执缺省 `host_version` 兜底字符串。

### 4.2 新公证桌面包上线与官网一键对齐 4 步标准流水线

> [!CAUTION]
> **发布时序铁律**：必须严格遵守**「① 先上传 `.dmg` 与 `-mac.zip` 并核验公网 `HEAD 200` → ② 再原子替换 `latest-mac.json` → ③ 最后滚动更新官网 `sage-preview-web-1` 下载页镜像」**顺序，绝对禁止在二进制包未就位前先行切流 `latest-mac.json` 或官网下载按钮导致用户 `404` / 校验和失配！

#### Step 1 · `Sanbao` 构建机产出 Apple 公证双制品与更新清单
在 macOS Apple Silicon 签名构建机（配置 `Developer ID Application: Shenzhen Zhongmiao Zhimen Technology Co., Ltd. (KUCMBTLGS8)` 与 `sage-notary` 钥匙串配置）基于 `>= d8b04e272` 提交执行：

```bash
# 1) 确认 packaging-sage/product.json 中 version="<VER>", distribution="release", signing.notarized=true
VER="$(node packaging-sage/scripts/config-value.mjs version)"
bash packaging-sage/produce-inputs.sh
bash packaging-sage/assemble.sh
bash packaging-sage/sign.sh
bash packaging-sage/notarize.sh
bash packaging-sage/dmg.sh

# 2) 生成 Squirrel.Mac 自动更新归档 Sage-<VER>-mac.zip 与 latest-mac.json（内含 verify-bundle 强校验 sage://）
bash packaging-sage/release-update-feed.sh \
  --app packaging-sage/staging/Sage.app \
  --url "https://sagegogo.com/releases/Sage-${VER}-mac.zip" \
  --notes "Sage ${VER}: Enable sage:// Store V2 AccessPlan pairing (ADR-0687) & delivery review split (ADR-0682; <=0.2.11 fails closed on v2 records)" \
  --replace \
  --execute

# 3) 提取官网同步所需的 3 项确定性元数据（DMG SHA-256、DMG MiB 整数体积、ZIP SHA-256）
DMG_FILE="packaging-sage/release/Sage-${VER}-arm64.dmg"
ZIP_FILE="packaging-sage/release/Sage-${VER}-mac.zip"
DMG_SHA256="$(shasum -a 256 "${DMG_FILE}" | awk '{print $1}')"
ZIP_SHA256="$(shasum -a 256 "${ZIP_FILE}" | awk '{print $1}')"
DMG_SIZE_MB="$(python3 -c "import os; print(round(os.path.getsize('${DMG_FILE}') / (1024 * 1024)))")"
printf "VER=%s\nDMG_SIZE_MB=%s\nDMG_SHA256=%s\nZIP_SHA256=%s\n" "${VER}" "${DMG_SIZE_MB}" "${DMG_SHA256}" "${ZIP_SHA256}"
```

#### Step 2 · 生产宿主机 `/opt/sage-downloads` 零停机二进制先行落盘与更新源原子切换
```bash
# 1) 上传新版本 .dmg、-mac.zip 及临时清单 .latest-mac.json.next 至宿主机 /opt/sage-downloads/
scp "packaging-sage/release/Sage-${VER}-arm64.dmg" \
    "packaging-sage/release/Sage-${VER}-mac.zip" \
    sanbao-prod-81.68.192.59:/opt/sage-downloads/
scp "packaging-sage/release/latest-mac.json" \
    sanbao-prod-81.68.192.59:/opt/sage-downloads/.latest-mac.json.next

# 2) 宿主机侧核对双文件 SHA-256、修正 root:root 0644 权限，并在公网验证二进制可达后原子替换 latest-mac.json
ssh sanbao-prod-81.68.192.59 "
  set -eu
  cd /opt/sage-downloads
  echo '${DMG_SHA256}  Sage-${VER}-arm64.dmg' | sha256sum -c -
  echo '${ZIP_SHA256}  Sage-${VER}-mac.zip' | sha256sum -c -
  chown root:root 'Sage-${VER}-arm64.dmg' 'Sage-${VER}-mac.zip' .latest-mac.json.next
  chmod 0644 'Sage-${VER}-arm64.dmg' 'Sage-${VER}-mac.zip' .latest-mac.json.next
  curl -fsSI 'https://sagegogo.com/downloads/Sage-${VER}-arm64.dmg' | grep -q '^HTTP/.* 200'
  curl -fsSI 'https://sagegogo.com/releases/Sage-${VER}-mac.zip' | grep -q '^HTTP/.* 200'
  cp -a latest-mac.json latest-mac.json.bak-0.2.7
  mv -f .latest-mac.json.next latest-mac.json
"
```
*(注：保留 `Sage-0.2.7-arm64.dmg`、`Sage-0.2.7-mac.zip` 与 `latest-mac.json.bak-0.2.7` 在线，直至官网新镜像切换完毕且过完 24h 观察期，确保旧页在镜像滚动窗口内点击下载绝不 `404`。)*

#### Step 3 · `Sage-2.0` 官网下载页一键同步脚本规格与本地全门禁构建
在 Wave 2 施工包中新增纯标准库维护脚本 `scripts/sync-desktop-release.py`（输入 `--version <VER> --dmg-sha256 <64hex> --dmg-size-mb <int> --notes-zh "..." --notes-en "..."`），原子更新并强校验：
1. 更新 `build.py:51` 中英文 `download` 描述版号；
2. 更新 `src/pages/download.html` 中版号、DMG 文件名、体积、下载 `href`、`SHA-256` 与版本说明（按 `D-66` 追认条件对 `Sage ADR-0682` 的要求，在发行说明或更新提示中注明：`接入 Store V2 AccessPlan sage:// 一键桌面配对；旧版 <=0.2.11 客户端读取 v2 复核记录将按安全失败关闭，请升级至最新版`）；
3. 同步替换 `src/localize_en.py:846-866` 对应 6 组中英翻译键值对；
4. 自动执行 `python3 build.py --release` 重建 `pages/download(-en).html` 与 `dist/pages/download(-en).html`，并顺序跑通：
   - `node tests/bilingual-content-audit.cjs`（断言中英文零未翻译残留）；
   - `node tests/content-pages-audit.cjs` & `node tests/release-audit.cjs`（断言 320px～1920px 零横向溢出、ICP 备案页脚与焦点环完好）；
   - `SAGE_ENV=test .venv/bin/python tests/store-v2-contract-audit.py`（6 大断路器全绿）。

#### Step 4 · 官网镜像封版滚动发布与公网三端一致性终验
1. 提交代码改动获得新源码锚点 `<NEW_SHA>`，构建 `linux/amd64` 镜像并执行 `drafts/restricted-deploy/prod-20261107/package-deployment.sh <NEW_SHA> <OUT>` 产出离线签名部署包；
2. 按 `phase-a-procedure.md` 零停机滚动更新 `sage-preview-app-1` 与 `sage-preview-web-1`；
3. **公网三端闭环验收断言**：
   - `GET https://sagegogo.com/pages/download.html` 与 `download-en.html` 页面展示的 `SHA-256` 与宿主机 `Sage-<VER>-arm64.dmg` 实测 `sha256sum` 逐字符一致，`HEAD /downloads/Sage-<VER>-arm64.dmg` 返回 `200` 且 `Content-Length` 匹配；
   - `GET https://sagegogo.com/releases/latest-mac.json` 返回 `currentRelease == "<VER>"`、`Cache-Control: no-cache`，其 `sha256` 与宿主机 `Sage-<VER>-mac.zip` 实测 `sha256sum` 一致；
   - 在已安装新版 `Sage.app` 的 macOS 实机浏览器点击 `/store/my/access-plan/` 的「在 Sage 桌面端打开」（`sage://store/access-plan?code=AP-...`），验证系统弹窗精准唤起 `Sage.app` 并完成拉取、挂载与四态 `AccessReceipt` 回传。

---

## 5. Wave 2 三大工作包前置条件就绪度总表与执行依赖 DAG

```mermaid
flowchart TD
  R0["运维收尾：24h 后（>=12-19 16:02）\n归档并停机旧 8003 栈（释放 ~163 MiB）"]
  G0["共性前置：生产库开通 3 名互异 is_staff 账号\n（满足 /internal/store-official/ 三权分离硬门）"]
  C0["契约前置（D-68）：灵魂仓 docs/contracts/ 登记\nAccessPlan component_bundles 可选签名载荷契约"]

  W1A["WP-W2-01A：补齐 settings/compose v1.3 语料变量透传\n注入 LLM/Review 凭据 + 脱敏 JSONL 语料 + egress 白名单"]
  W1B["WP-W2-01B：6 条工作流经评审台五门核验 -> verified_ready\nstore_beta 白名单 0 credit 生产实跑验收"]
  W1C["WP-W2-01C：签认 Credits 单价解除 price_placeholder\n评审台 publish + store_workflow_status 强绑 ORV 单号"]

  W2A["WP-W2-02A：D-63 三查构建 Ed25519 签名 .sagepack\n与 AST 洁净 SKILL.md + AccessPlan 载荷桥接"]
  W2B["WP-W2-02B：评审台五门 publish 点亮非工作流资产\nSanbao 本地验签挂载 + 7 维门禁 + AccessReceipt 闭环"]

  W3A["WP-W2-03A：Sanbao (>=d8b04e272) Apple 签名公证\n产出 Sage-<VER>-arm64.dmg / -mac.zip / latest-mac.json"]
  W3B["WP-W2-03B：/opt/sage-downloads 二进制先行热更\nsync-desktop-release.py 同步官网中英下载页并滚动发版"]

  G0 --> W1B --> W1C
  W1A --> W1B
  C0 --> W2A --> W2B
  G0 --> W2B
  W3A --> W3B --> W2B
  R0 -.->|"独立运维窗口（零代码耦合）"| W1A
```

| 工作包 | 核心交付目标 | 已就绪底座（Ready） | 待补齐前置阻塞项（Blockers / Action Items） | 就绪度评级 |
| :--- | :--- | :--- | :--- | :--- |
| **旧 `8003` 栈退役** | 零数据丢失归档 + 停机释放 `~163 MiB` 内存 | • `store.sagegogo.com` 已 100% 切入 `9444`，近 30m 旧栈 `0` 请求<br>• 已证实与主站直连同一 `sage_preview` 库且独立卷 `0` 文件 | • 等待切流满 24h 观察期（`>= 2026-12-19 16:02+08:00`）及人工停机批准 | **95%（仅待 24h 观察窗）** |
| **`WP-W2-01`**<br>*(6 工作流点亮)* | 6 条 `RUNNABLE` 工作流经五门准入与受控试跑点亮（`0 RMB` 实扣） | • 6 条执行器代码、配额上限、未计费解冻、`/internal/store-official/` 三权分离 API 与 PG 不可变账本触发器均已上线 | 1. 生产库 `is_staff` 活跃用户当前为 **`0`**（需开通 3 名互异实名员工账号）<br>2. 线上 `EXECUTOR_CONFIGURED` 全为 **`False`**，且 `egress` 未配置 `SAGE_STORE_EGRESS_HOSTS`（需注入密钥、合成/公开脱敏 JSONL 语料并放行出站域名）<br>3. `settings.py` / `compose.store.yaml` 需补齐 `STORE_V13_*_JSONL` 变量透传；`store_workflow_status.py` 需加固 `--review-number` 强校验；正式 `listed` 前需业务签认 Credits 单价以解除 `price_placeholder=True` | **65%（框架已齐，待凭据/账号/单价签认）** |
| **`WP-W2-02`**<br>*(知识包 & 技能破零)* | 首批 `.sagepack` + `SKILL.md` 经五门上架并下发 `Sanbao` 挂载 | • `store_v2_registry.py` 六类目录、`CapabilityCandidateRecord` 动态 `runnable` 投影及 `Sanbao@d8b04e272` 本地 `importSagepack`（Ed25519 验签）/ `installSkillFiles`（AST 扫描）已就绪 | 1. 需按 `D-63` 三查离线制作脱敏内容并生成官方 Ed25519 签名密钥对（钉死公钥）<br>2. 需按 `D-68` 在灵魂仓登记契约并补齐 `Sage-2.0` `AccessPlan` 拉取接口的 `component_bundles` 签名包体下发桥（消除空壳占位挂载）<br>3. 依赖 3 名 `is_staff` 账号完成评审台 `publish` 及新版 `Sanbao` 客户端配对验证 | **70%（双端引擎已齐，待内容签名与载荷桥接）** |
| **`WP-W2-03`**<br>*(客户端与下载页拉齐)* | 新公证 `Sanbao`（含 `sage://`）同步 `/releases/latest-mac.json` 与 `/pages/download(-en).html` | • `Sanbao@d8b04e272` 已完成 `CFBundleURLSchemes=["sage"]` 注入与 `release-update-feed.sh` 脚本<br>• 宿主机 `/opt/sage-downloads` 只读挂载与容器 Nginx `/releases/latest-mac.json` 路由已在线运行 | 1. 需在 macOS 签名机使用 Developer ID（`KUCMBTLGS8`）与 `sage-notary` 产出新版公证 `.dmg` + `-mac.zip` + `latest-mac.json`<br>2. 需在 `Sage-2.0` 落地 `scripts/sync-desktop-release.py` 原子同步 `build.py`、`src/pages/download.html`、`src/localize_en.py` 三处版号/SHA-256 并滚动发版 | **85%（链路全通，待公证构建产物触发同步）** |
