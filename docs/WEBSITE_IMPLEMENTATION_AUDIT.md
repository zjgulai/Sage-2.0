---
title: 官网前后端实现审计与开发计划
date: 2026-10-06
updated: 2027-01-02
status: Wave WF-10A 准备就绪：桌面单一版本源升至 v0.4.4（430.2 MB、KUCMBTLGS8、Contract Epoch 1.6 51/51），同步 pricing/download/docs/README 的 908 项六大支柱可运行能力（852+40+8+4+2+2 / 0 筹备 / 6 explicit_gap）、原生 8 积木交付舞台、.xlsx 表格直传与 / 中文技能模糊检索双语文案及 4 份已核验交付物摘要，compose.sales.yaml 显式补齐 3 项公网收银与退款环境变量透传（默认 0）；生产公网收银总开关保持 0（checkout_enabled: false），所有计费/实扣开关代码默认值保持 False，STORE-09 验签描述严格保留
scope: 全官网、账户与 Sage Store V2 的商业上线演进；早期排除支付与录屏的范围仅为历史
---

# 结论与审计边界

## Wave WF-10A · Sage v0.4.4-Cloud 双公证切流、908 六大支柱双语文案同步与 compose.sales 3-Env 透传台账 · 2027-01-02

- **桌面版本与双语文案同步**：将唯一桌面版本源 `src/desktop-release.json` 切换至 `0.4.4`（`430.2 MB`、`KUCMBTLGS8`），对齐 Contract Epoch `1.6`（`51/51 pinned`），涵盖原生 8 积木交付舞台、40 条云端工作流 `.xlsx` 表格直传与 `/` 中文技能模糊检索；同步更新 `src/pages/docs.html`、`src/pages/docs-articles-v2.js`、`src/pages/docs-articles-en-v2.js`、`src/v2_en_dict.py`、`src/pages/download-v2.css`、`src/pages/download.html`、`src/pages/pricing.html` 与 `README.md`，统一 Sage Store 全店 `908` 项六大支柱可运行能力（`852` 款全岗位 Skill、`40` 条确定性云端工作流、`8` 项连接器与工具服务、`4` 套知识库、`2` 座工作台与 `2` 个扩展包，`0` 筹备占位，`6` 项 `explicit_gap`）与 `Sage v0.4.4` 协同口径。
- **已核验 0.4.4 交付物（4/4）**：
  - `Sage-0.4.4-arm64.dmg`：`451094590` bytes，SHA-256 `ea4aef11ade253c8153dff7ea9f1f972f3c0ef69ef65208a77d752725710ecaa`
  - `Sage-0.4.4-mac.zip`：`324894517` bytes，SHA-256 `8fda80d70b806ec1e7ad5d66360c5629d0c8c697e2170c4664a504ec22537ade`
  - `latest-mac.json`：`1007` bytes，SHA-256 `1f9b55f849859970bb18ffc4e90dc21764884999b3cfe787561f40bf55f18cc1`
  - `sanbao-v2-crowdtest-0.4.4.tar.gz`：`3978422` bytes，SHA-256 `14fdd8370c1f50613f001e906097b5db7d407ab5d4542950b38d691202b4b5e4`
- **构建与 Apple 公证凭证**：
  - `buildCommit`：`fb006598041561ff0397e168f939827048d00fbe`
  - `appSubmissionId`：`f1b9a82f-9842-4c6a-97f4-cbb407d1f02c`
  - `dmgSubmissionId`：`66af8276-4e3f-4509-8e8a-9aff01d92341`
- **部署透传与质量红线**：`drafts/restricted-deploy/compose.sales.yaml` 显式透传 `SAGE_BILLING_PUBLIC_CHECKOUT_ENABLED`、`SAGE_BILLING_ALIPAY_LIVE_REFUND_ENABLED` 与 `SAGE_BILLING_WECHAT_LIVE_REFUND_ENABLED`（默认均为 `0`），由 `tests/deployment-artifact-audit.py` 静态回归锁定；生产公网收银总开关与全部计费/实扣开关默认值保持关闭；`STORE-09` 验签描述严格保留 `AccessPlan HMAC-SHA256` 与 `.sagepack Ed25519`，中英文双语零泄漏且 `docs-articles` 保持 1:1 结构对齐，`pricing.html` 12 档冻结 SKU 价目、`#credits` 链接与中性 `<noscript>` 零改动。

## Wave WF-8A · Sage v0.4.3-Cloud 双公证切流、852+40 双语文案同步与商业治理合流台账 · 2027-01-02

- **桌面版本与双语文案同步**：将唯一桌面版本源 `src/desktop-release.json` 切换至 `0.4.3`（`431.8 MB`、`KUCMBTLGS8`），对齐 Contract Epoch `1.6`（`51/51 pinned`），收口 D-72 并发吊销收敛（有界 WeakMap 撤销账本、左下角账号菜单 1500ms 节流刷新与重新登录直达入口）；同步更新 `src/pages/docs.html`、`src/pages/docs-articles-v2.js`、`src/pages/docs-articles-en-v2.js`、`src/v2_en_dict.py`、`src/pages/download-v2.css`、`src/pages/download.html`、`src/pages/pricing.html` 与 `README.md`，统一 `852` 款全岗位 Skill 分级解锁（Free 24 / Pro 240 / Pro+ 540 / Ultra & Teams 852）、`40` 条八大商业引擎云端工作流与 `Sage v0.4.3` 协同口径。
- **已核验 0.4.3 交付物（4/4）**：
  - `Sage-0.4.3-arm64.dmg`：`452747703` bytes，SHA-256 `e67517145e874df024c2ab6c9d5248746c5b83584e12ad06ead72a2e046faf94`
  - `Sage-0.4.3-mac.zip`：`324870806` bytes，SHA-256 `5581940bcff604bf21bd5134d0264b8ccce3d937c5efaba216c4ac5cba1908ce`
  - `latest-mac.json`：`985` bytes，SHA-256 `80d638251f88465170b277668248c2e028a54278933e54afd5c9fa996b53fa58`
  - `sanbao-v2-crowdtest-0.4.3.tar.gz`：`3971368` bytes，SHA-256 `57d3f8d8f0e693f549b6078f7b5d4c7e6cbd8afd1ed5446f496302c8aff7d9db`
- **构建与 Apple 公证凭证**：
  - `buildCommit`：`20b52a8a7903c892212d0ce7c26a1a2c51ce612f`
  - `appSubmissionId`：`91efb758-39e3-4aab-9b73-8ec27a19ea2c`
  - `dmgSubmissionId`：`bdff3029-581e-4a9f-84b8-e81031f761f7`
- **商业治理合流**：并行纳入 `backend/commerce/management/commands/reconcile_manual_refund.py`（线下商户控制台人工退费幂等对账、订阅立即截断、`AuditEvent` 审计与同事务完整性/档位降级断言），与 `execute_approved_refund.py` 互补；生产公网收银总开关与全部收费/实扣开关代码默认值保持关闭。
- **质量与契约边界**：`STORE-09` 验签描述严格保留 `Store AccessPlan HMAC-SHA256 plan verification` 与 `.sagepack Ed25519 artifact signing`（不含 `AccessPlan Ed25519` 或 `Ed25519-verified Store AccessPlan`）；`notes.en`、`docs-articles-en-v2.js` 与 `*-en.html` 保持零中文泄漏，`docs-articles-v2.js` 与 `docs-articles-en-v2.js` 保持 1:1 结构对齐；`download.html` 与 `desktop-install` 均移除「仍要打开 / Open Anyway」指引，统一为 Apple 公证双击打开及 Developer ID `KUCMBTLGS8` 核对；`pricing.html` 完整保留 12 档冻结 SKU 价目、`#credits` 包链接与中性 `<noscript>`。

## Wave v0.4.2-Cloud + Billing-Prep · Sanbao v0.4.2 GA 切版与 Billing-0 P0/P1 硬化台账（Contract Epoch 1.6 51/51） · 2027-01-01

- **桌面版本与文档同步**：将唯一桌面版本源 `src/desktop-release.json` 切换至 `0.4.2`（`437.2 MB`、`KUCMBTLGS8`），同步更新 `src/pages/docs.html`、`src/pages/docs-articles-v2.js`、`src/pages/docs-articles-en-v2.js`、`src/v2_en_dict.py`、`src/pages/download-v2.css` 与 `README.md` 第 3/5 节。本次更新对齐 Contract Epoch `1.6`（`51/51 pinned`），涵盖 D-69.1 纯手机号/邮箱桌面首次登录自动建档 v2 与全中文商务 HTML OIDC 回调落地页、`/api/desktop/account` 单飞请求与 1500ms 聚焦节流、D-72 `desktop-token-revoked` 吊销状态透传与侧边栏重新登录入口，并延续 Atelier 3.0 `#F8FAFC` 冷白默认外观（零暖色串色）。
- **已核验 0.4.2 交付物（4/4）**：
  - `Sage-0.4.2-arm64.dmg`：`458444770` bytes，SHA-256 `615a77008349b2744d806f03f78e6b29e36bd2bf144c97653a26b7dcfd358630`
  - `Sage-0.4.2-mac.zip`：`324868294` bytes，SHA-256 `5c309102d52021bcda3304dff1944539c83d10563990b8ad40c1a65050238076`
  - `latest-mac.json`：`1007` bytes，SHA-256 `7f1532162d3695f3fcb648cf3b11bc25ec34b8e2b97cab8ac0bb1a7ca6f655cc`
  - `sanbao-v2-crowdtest-0.4.2.tar.gz`：`3970837` bytes，SHA-256 `b3f2e11b986dda5d9fc4b097c50bddc952bb0545b604d7b3e3bfde847cfb3a4c`
- **构建与 Apple 公证凭证**：
  - `buildCommit`：`3d21e1ad99f4e31d0e335a9e16e771d35f01bae4`
  - `appSubmissionId`：`768641be-14f0-43e2-9020-7e67afe4ecda`
  - `dmgSubmissionId`：`f7f7e362-086a-4d75-a11f-4cc0d90f10cf`
- **Billing-0 P0/P1 前端与发布开关收口**：
  - **P0-1 加油包 `pack=` 精确锁定**：`src/pages/pricing-v2.js` 为 `findPurchaseMatch` 补充 `item.kind === "subscription"`，新增 `findPackPurchaseMatch`（独立于订阅 `purchaseBlocked`），`renderCreditPacks()` 在开放/已匹配时指向 `?pack=<code>&product=<UUID>&seats=1`，未开放时指向 `?pack=<code>#credits`（同步更新 `src/pages/pricing.html` 静态 CTA）；`src/pages/billing.js` 为 `checkout()`、`purchaseCheckout()` 与 `pricing()` 加锁，4 档加油包（`credits_pack_1k` / `credits_pack_5k` / `credits_pack_10k_biz` / `credits_pack_50k_biz`）不再回落至 `plan_code: 'pro'`，并在无 hash 且携带 `pack=` 时于 `#credits` 高亮对应包（`data-selected-pack`）。
  - **P0-2 动态消费 `catalog.checkout_enabled`**：`src/pages/billing.js` 通过 `isCheckoutOpen()` 动态切换 `boundary`、身份行文案、参考结账页引导、`policies.subscription` 与套餐变更指引；关闭态文案保持逐字不变。生产公网收银总开关 `SAGE_BILLING_PUBLIC_CHECKOUT_ENABLED` 默认保持 `0`（`checkout_enabled: false`），所有计费/实扣开关默认 `False`。
  - **P1 轮询与可恢复性**：`purchaseCheckout` 保留 `#purchase-option` 选择（按 `channel:buyer_region`），`visibilitychange` 隐藏暂停/恢复且不在报价前破坏用户选择，`pagehide` 清理监听与定时器；`renderPaymentStart` 与 `#orders` 详情页均改为 3s 单飞轮询，遇终态/`paid_at`/QR 过期/15 分钟超时/`hashchange`/`pagehide` 清理。
  - **P1 `#session-retry` 与 `authHref`**：`src/pages/billing.js` 在 `sessionState === 'unavailable'` 时将 `#session-retry` 渲染至 `<main>` 内 `#session-alert`（v2 页面省略隐藏 `.billing-nav` 内重复 ID），`src/pages/homepage-v2-account.css` 补充扁平零渐变样式确保可点击；`src/pages/homepage-v2-shell.js` 的 `authHref()` 默认保留 `location.hash` 并在 `hashchange`/`popstate` 刷新未登录登录链接。
- **质量与契约边界**：`STORE-09` 验签描述严格保留 `AccessPlan HMAC-SHA256` 与 `.sagepack Ed25519`（不含 `AccessPlan Ed25519` 或 `Ed25519-verified Store AccessPlan`）；`notes.en`、`docs-articles-en-v2.js` 保持零中文字符，`docs-articles-v2.js` 与 `docs-articles-en-v2.js` 保持 1:1 结构对齐；`homepage-v2-account.css` 保持扁平零渐变。

## Wave Web-4 · Sage 官网 v2 全站重构收官、干净检出自动构建与 CI/Dockerfile 闭环发布台账（Contract Epoch 1.6 51/51 + Ego Lite 零 Chrome 门禁） · 2027-01-01

- **切版范围与锚点**：整合 `feat/homepage-redesign-v2` 分支三波重构成果——Wave Web-1（`1fcd2146`，`web-homepage/` Next.js 15 双语静态首页 `index.html`/`index-en.html`/`_next/static/` 与 4 阶段网关集成）、Wave Web-2（`20eb0f45`，5 对公开双语页 `team`/`enterprise`/`docs`/`pricing`/`download`，锁定 12 档商业 SKU、`v0.4.1` 单一版本源、53 席目录与实时咨询 API）、Wave Web-3（`e8d349e3`，8 对 Layer B 双语法律与账户页 `privacy`/`terms`/`auth`/`billing`/`checkout`/`profile`/`notifications`/`trial` 与 `#19–#21` 静态/双语审计门禁对齐）——并在 Wave Web-4 完成发布级收口：
  - `web-homepage/next.config.ts` 固定 `generateBuildId: async () => "sage-web-v2"` 并注入 `DeterministicEntrypointsPlugin` 对客户端 `compilation.entrypoints` 排序，消除随机 `buildId` 与 Next.js `ClientReferenceManifestPlugin` `(en)/(zh)` layout 入口竞态漂移，保证冷/热重复构建产出的 `index.html` 与 `index-en.html` SHA-256 100% 字节级一致（且保留 `build.py` `HOMEPAGE_FORBIDDEN_TOKENS` 零放宽）；
  - `build.py` 补齐 `ensure_web_homepage_export` 与 fail-closed `sync_homepage_static_tree`：干净检出按需自动执行 `npm --prefix web-homepage ci`、`typecheck`、`build` 并强制执行 `verify_homepage_static_export`，同时兼容 Docker 第二阶段无 `package.json` 的预构建导出复用；
  - `.github/workflows/gate.yml` 增加 `web-homepage/package-lock.json` 缓存键与 `Install web-homepage dependencies` 步骤；`Dockerfile` 第一阶段 `store-build` 升级为 `RUN npm run typecheck && npm run build`；同步更新 `README.md` 与本发布台账。
- **零越界与契约边界**：相对 `mine/main`（`13cf5654ef47075ebd43f8451bf51a827ed25e77`），`web-store/`、`backend/`、`src/legal/`、`contracts-pin.json`（保持 Contract Epoch `1.6` **51/51 pinned**、`soul_commit` `028c592d`）及 `scripts/gate.sh`（保持 22/22 步骤计数与 `audit_r2` 护栏正则）均为 **0 B diff**；`backend/settings.py` 全部计费/实扣开关（含 `STORE_WORKFLOW_LIVE_CHARGE_ENABLED`）默认值保持 `False`；桌面分发维持 `v0.4.1`（`KUCMBTLGS8`、`STORE-09` `AccessPlan HMAC-SHA256` 与 `.sagepack Ed25519` 文案不变）。
- **静态产物与破坏性演练口径**：`build.py --release` 从零生成 `dist/index.html`、`dist/index-en.html`、`dist/_next/static/`、`dist/pages/*.html`（26 个 v2 双语二级页 + 32 个 `/pages/store*.html` 保参跳转桥 + 1 个已退役 `product.html`）、`dist/store/`（72 页）与 `dist/internal/store-official/`（3 页），重复清理重建 `index.html`/`index-en.html` SHA-256 100% 一致。
- **发布锚点纪律**：严守 `headCommit === HEAD` 与 `worktreeClean === true` 铁律——先完成全部构建、破坏性清场与确定性双跑验证并提交唯一发布提交，再基于该提交 SHA 在隔离 PG16 上以 `SAGE_BROWSER_APP=ego-lite`（零 Google Chrome）执行全量 `22/22` 零跳过门禁；门禁通过后绝不追加提交或 `--amend`，生产 `web` 单容器滚动切流严格基于该提交 SHA 执行（生产 `app`/`db`/`egress` 保持零重建）。

## Wave D10-Cloud · Sage Cloud & Website v0.4.1 GA 发布台账（Atelier 3.0 商务默认 · 20 轮强化 96/100 + Ego Lite 零 Chrome 门禁 + Contract Epoch 1.5 48/48） · 2026-12-29

- **切版范围与锚点**：将官网桌面单一版本源 `src/desktop-release.json` 切换至 `0.4.1`（`429.4 MB`、`KUCMBTLGS8`），同步更新 `README.md` 第 5 节并重新渲染 `pages/download.html` / `pages/download-en.html`。本次波次零改动后端代码、`contracts-pin.json`（保持 Contract Epoch `1.5` **48/48**、`soul_commit` `388f5cc6`）、`backend/settings.py`（`STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False` 及全部收费/实扣开关默认值保持 `False` 不变）、compose 编排与 `web-store` 源码；生产 `app` 保持 `cd5bb0651a5ef77314acd4d8f315fa17760e4ca7` 重打标签不重建，仅做 `web` 单容器滚动与 `/releases/` 切流。
- **已核验 0.4.1 交付物（4/4）**：
  - `Sage-0.4.1-arm64.dmg`：`450210837` bytes，SHA-256 `64febfe2072bc303e6fa8600206453b185ba45bd112fbfc8afec9f62d1dcbdbb`
  - `Sage-0.4.1-mac.zip`：`324864963` bytes，SHA-256 `e68f918f5c200db4cc24ad7218f9a5d98babb1a3a435d692971011a0fa55c4d7`
  - `latest-mac.json`：`1018` bytes，SHA-256 `c2a2f36fbde12946c6125c926580550a6dd852f26ee19f693e73451b57f3f737`
  - `sanbao-v2-crowdtest-0.4.1.tar.gz`：`3969491` bytes，SHA-256 `6cd9fb0dd7836bdded29e6a89eb4d92264f6c99a16a0d94e6a37d0033392f42c`
- **构建与 Apple 公证凭证**：
  - `buildCommitSha`：`c8e80f105fedbc632ee4ffdb74608142d9da9e3c`
  - `promotionCommitSha`：`ab4f04b156707d47a8c1197eff613da38b3af2a4`
  - `appNotarySubmissionId`：`295a84b8-df4b-44b2-9c5e-633c9a2dd9c0`
  - `dmgNotarySubmissionId`：`4b9d5e5b-a38c-4c57-8c45-99db10499baa`
- **质量与契约口径**：`Contract Epoch 1.5 48/48` 锁定不变；`STORE-09` 验签文案严格保留：`src/desktop-release.json` 的 `notes.zh` / `notes.en` 及渲染后的 `pages/download.html` / `pages/download-en.html` 均包含 `AccessPlan HMAC-SHA256` 与 `.sagepack Ed25519`，且不含 `AccessPlan Ed25519` 或 `Ed25519-verified Store AccessPlan`。
- **发布锚点纪律**：严守 `headCommit === HEAD` 铁律——先完成全部构建与静态页渲染并提交唯一发布提交，再基于该提交 SHA 在 `:55433` 隔离 PG16 上以 `SAGE_BROWSER_APP=ego-lite`（零 Google Chrome）执行全量 `22/22` 零跳过门禁（不触碰本机 `:55432`）；门禁通过后绝不追加提交或 `--amend`，生产 `web` 单容器滚动严格基于该提交 SHA 执行。

## Wave L3-Finish-Web · Sage Cloud & Website v0.3.5 GA 发布台账（L2 P0 三项缺陷闭环 + Ego Lite 零 Chrome 门禁 + Contract Epoch 1.4 44/44） · 2026-12-26

- **切版范围与锚点**：将官网桌面单一版本源 `src/desktop-release.json` 切换至 `0.3.5`（`435.6 MB`、`KUCMBTLGS8`），同步更新 `README.md` 第 5 节并重新渲染 `pages/download.html` / `pages/download-en.html`。本次波次零改动后端代码、`contracts-pin.json`（保持 Contract Epoch `1.4` **44/44**、`soul_commit` `c2233e45`）、`backend/settings.py`（`STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False` 及全部收费/实扣开关默认值保持 `False` 不变）、compose 编排与 `web-store` 源码；生产 `app` 保持 `4d9a32b6d0fa1c209f8f0414d1f42bbd5a196530` 重打标签不重建，仅做 `web` 单容器滚动与 `/releases/` 切流。
- **已核验 0.3.5 交付物（4/4）**：
  - `Sage-0.3.5-arm64.dmg`：`456747447` bytes，SHA-256 `fdbebb751ee30e7e9e01cea9273a5f70051f5d56643c653f9e71113f9efa836f`
  - `Sage-0.3.5-mac.zip`：`324724366` bytes，SHA-256 `1699798201aacb3eedd269041e097bb49a442b780f5edc730167122501bd8eb1`
  - `latest-mac.json`：`829` bytes，SHA-256 `49f149266d1234044d58d9108ee3070a0735dafb8803421a01dfb20895d8a4d3`
  - `sanbao-v2-crowdtest-0.3.5.tar.gz`：`3880773` bytes，SHA-256 `6eb18280801ae212e322c50d3da5393250e56d9a294b90078eafcd48046a54e1`
- **构建与 Apple 公证凭证**：
  - `buildCommitSha`：`ea0c3406a15a8a5451b986eef413a703eca44771`
  - `promotionCommitSha`：`1d6447655f002e444dfa4670a4b6dfc213ad10b5`
  - `appNotarySubmissionId`：`4f1f1791-2480-425f-a861-b69b18908ffd`
  - `dmgNotarySubmissionId`：`f2925888-4e7c-4e94-90e2-f4a1239e12bc`
- **质量与契约口径**：`Contract Epoch 1.4 44/44` 锁定不变；`STORE-09` 验签文案严格保留：`src/desktop-release.json` 的 `notes.zh` / `notes.en` 及渲染后的 `pages/download.html` / `pages/download-en.html` 均包含 `AccessPlan HMAC-SHA256` 与 `.sagepack Ed25519`，且不含 `AccessPlan Ed25519` 或 `Ed25519-verified Store AccessPlan`。
- **发布锚点纪律**：严守 `headCommit === HEAD` 铁律——先完成全部构建与静态页渲染并提交唯一发布提交，再基于该提交 SHA 在 `:55432` 隔离 PG16 上以 `SAGE_BROWSER_APP=ego-lite`（零 Google Chrome）执行全量 `22/22` 零跳过门禁；门禁通过后绝不追加提交或 `--amend`，生产 `web` 单容器滚动严格基于该提交 SHA 执行。

## Wave V2-B1 · Sage Cloud & Website v0.3.4 GA 发布台账（G-02 商业闭环 + G-05/G-06 网关收口 + Contract Epoch 1.4 44/44） · 2026-12-26

- **切版范围与锚点**：将官网桌面单一版本源 `src/desktop-release.json` 切换至 `0.3.4`（`433.1 MB`、`KUCMBTLGS8`），同步更新 `README.md` 第 5 节并重新渲染 `pages/download.html` / `pages/download-en.html`；纳入 `G-02` 退费账本 / 部分交付结算 / 申诉举证裁决后端与 `G-05/G-06` Nginx 缓存及安全响应头收口。`contracts-pin.json` 保持 Contract Epoch `1.4` **44/44** 零改动（`soul_commit` `c2233e45`），`backend/settings.py` 全部计费/实扣开关默认值保持 `False` 零改动。
- **已核验 0.3.4 交付物（4/4）**：
  - `Sage-0.3.4-arm64.dmg`：`454188063` bytes，SHA-256 `57caa54aad7efafc55aaac9dc5f41788404833e3a974f254813f72056e4cc48c`
  - `Sage-0.3.4-mac.zip`：`324722068` bytes，SHA-256 `a57267ffb4512fec7216571118ad0fde7c1267f4f23ba9af01df15b8b9aace63`
  - `latest-mac.json`：`883` bytes，SHA-256 `705ef1bee33c83f1540ba28f5782a79d184e2cee029879191689f188e5544454`
  - `sanbao-v2-crowdtest-0.3.4.tar.gz`：`3880395` bytes，SHA-256 `d182b8e6880d830e5e5ea2835f07a3966e476cbd8e90b213e23284878d0ac0a3`
- **构建与 Apple 公证凭证**：
  - `buildCommitSha`：`1cf9eb784b837ffd1b3e6060cd5fbf3b2ef756e7`
  - `promotionCommitSha`：`3962d729aac5da18c40d8df0b4cf74d89f3f172a`
  - `githubGateRunId`：`51905374979`
  - `appNotarySubmissionId`：`adb7ddf5-489f-44e5-ab40-25638da3416e`
  - `notarySubmissionId`：`06fc5d91-ed75-411e-a12f-8c890fb4bce9`
- **质量与契约口径**：`Contract Epoch 1.4 44/44` 锁定不变；`STORE-09` 验签文案严格保留：`src/desktop-release.json` 的 `notes.zh` / `notes.en` 及渲染后的 `pages/download.html` / `pages/download-en.html` 均包含 `AccessPlan HMAC-SHA256` 与 `.sagepack Ed25519`，且不含 `AccessPlan Ed25519` 或 `Ed25519-verified Store AccessPlan`。
- **发布锚点纪律**：严守 `headCommit === HEAD` 铁律——先完成全部构建与静态页渲染并提交唯一发布提交，再基于该提交 SHA 执行 `:55432` 隔离 PG16 全量 `22/22` 门禁；门禁通过后绝不追加提交或 `--amend`，生产双容器切流严格基于该提交 SHA 执行。

## Wave U4-B1 · Sage Cloud & Website v0.3.2 GA 发布台账（UI/UX 全面精修版 + Contract Epoch 1.4 44/44） · 2026-12-25

- **切版范围与锚点**：将官网桌面单一版本源 `src/desktop-release.json` 切换至 `0.3.2`（`435.4 MB`、`KUCMBTLGS8`），同步更新 `README.md` 第 5 节并重新渲染 `pages/download.html` / `pages/download-en.html`。本次波次零改动后端代码、`contracts-pin.json`（保持 Contract Epoch `1.4` **44/44**、`soul_commit` `c2233e45`）、`backend/settings.py`（全部收费开关默认保持 `False`）、compose 编排与 `web-store` 源码；生产 `db` / `egress` / `app` 继续保持 `b78992c5ac9ae8a01f2fcd7cf9ad669989c71a8d` 不变，仅做 `web` 单容器滚动与 `/releases/` 切流。
- **已核验 0.3.2 交付物（4/4）**：
  - `Sage-0.3.2-arm64.dmg`：`456586481` bytes，SHA-256 `733bf5a46fa264e6e954f53f4c2f38a279dcba0f0e855f9b06eb76548044e468`
  - `Sage-0.3.2-mac.zip`：`324715172` bytes，SHA-256 `94fd23e69c81d3b78907e286d49878543cfc9a220c0e84fa4466c2dc9366815e`
  - `latest-mac.json`：`884` bytes，SHA-256 `b7f7707f1419d4cd2355afce032c18dbca400f74307fdeed7c8f4c949a36546f`
  - `sanbao-v2-crowdtest-0.3.2.tar.gz`：`3876245` bytes，SHA-256 `d9daeed7583a88ad19dc264987871315c40b0e00aafadaa7091c7b20d4c11af0`
- **构建与 Apple 公证凭证**：
  - `buildCommitSha`：`ac5c13de788e74df8e043c57bdb5119a0baca712`
  - `promotionCommitSha`：`36b60a2889b9b4c5d28890c7dd4c86cfb3c78867`
  - `appNotarySubmissionId`：`1a7cf294-1d77-4085-8ce8-1fe6b1eca13d`
  - `notarySubmissionId`：`24a15f28-f893-4798-8984-569f136fc650`
- **质量与契约口径**：`Contract Epoch 1.4 44/44` 锁定不变；`STORE-09` 验签文案严格保留：`src/desktop-release.json` 的 `notes.zh` / `notes.en` 及渲染后的 `pages/download.html` / `pages/download-en.html` 均包含 `AccessPlan HMAC-SHA256` 与 `.sagepack Ed25519`，且不含 `AccessPlan Ed25519` 或 `Ed25519-verified Store AccessPlan`。
- **发布锚点纪律**：严守 `headCommit === HEAD` 铁律——先完成全部静态页构建并提交唯一发布提交，再基于该提交 SHA 执行 `:55432` 隔离 PG16 全量 `22/22` 门禁；门禁通过后绝不追加提交或 `--amend`，生产发布严格基于该提交 SHA 执行。

## Wave H5-B1 · Sage Cloud & Website v0.3.1 GA 发布台账（Audit-R2 42/42 + Contract Epoch 1.4 44/44） · 2026-12-24

- **切版范围与锚点**：将官网桌面单一版本源 `src/desktop-release.json` 切换至 `0.3.1`（`445 MB`、`KUCMBTLGS8`），同步更新 `README.md` 第 5 节与 `drafts/restricted-deploy/compose.store.yaml`（在 `SAGE_STORE_SAGEPACK_PRIVATE_KEY_FILE` 后新增 `SAGE_STORE_SAGEPACK_KID: ${SAGE_STORE_SAGEPACK_KID:-sage-official-ed25519-2026-12}`，保留 `sagepack_private_key` secret 名称不变）。本次波次不改动 `contracts-pin.json`（保持 Contract Epoch `1.4` **44/44**、`soul_commit` `c2233e45`）与 `backend/settings.py`。
- **已核验 0.3.1 交付物（4/4）**：
  - `Sage-0.3.1-arm64.dmg`：`466494045` bytes，SHA-256 `8e8312d2292e4aaa385e8a475ce9678849ba4c6c53bc9a2092c8fd64c85a0b30`
  - `Sage-0.3.1-mac.zip`：`324693792` bytes，SHA-256 `581d3eae7062138ca8f5a7cac8d0da6a8d87268e80cc93f1cc2ce54c74ed829b`
  - `latest-mac.json`：`877` bytes，SHA-256 `1a230de92032e73177182d7a8bce3a270abc31ae2be7e0ababddc9f5ec09f4ac`
  - `sanbao-v2-crowdtest-0.3.1.tar.gz`：`3857573` bytes，SHA-256 `651b03bfca6b587896f102f83a28811d57c70e9c7a0396b1484a392f0f640859`
- **构建与 Apple 公证凭证**：
  - `buildCommitSha`：`f6b4cb9c9d41ce4d83d21bf6a42cc54ba8996c7e`
  - `promotionCommitSha`：`5b0dd8b076a2eeec73a0ed3aedac631ce57e1674`
  - `notarySubmissionId`：`22739dfb-fe2d-44f2-8b3e-396e41bf68dc`
  - `appNotarySubmissionId`：`bd225891-d071-493f-94da-d712917c801a`
- **质量与契约口径**：`Audit-R2 42/42`、`Contract Epoch 1.4 44/44`；`STORE-09` 验签文案严格保留：`src/desktop-release.json` 的 `notes.zh` / `notes.en` 及渲染后的 `pages/download.html` / `pages/download-en.html` 均包含 `AccessPlan HMAC-SHA256` 与 `.sagepack Ed25519`，且不含 `AccessPlan Ed25519` 或 `Ed25519-verified Store AccessPlan`。
- **发布锚点纪律**：后续生产发布将严格基于本提交 SHA 执行（门禁通过后不再追加提交）。

## Phase 2-Final Branch A DeepSeek 生产联调验证台账 · 2026-12-24

- **验证时间与变更范围**：`2026-12-24T00:19:14+08:00`（UTC `2026-12-23T16:19:14Z`）。仅执行 `up -d --no-deps --force-recreate app` 重建 `sage-preview-app-1`（`be17dd94daf6` → `5a5988390f2d`，running healthy、`restarts=0`）；`db`（`9bbb687ad169`）、`web`（`205af20347e2`）、`egress`（`22fbf3d56842`）容器 ID 不变且 `restarts=0`；`deployment.env` 与 cron 未改动，Branch B 未触发。本条为纯文档台账提交，不改变任何已上线镜像源码锚点。
- **DeepSeek 出口与连通性**：`app` 经 `egress` 代理隧道访问 DeepSeek API 主机 `api.deepseek.com:443`；`GET https://api.deepseek.com/models` 返回 **HTTP 200**（227ms，`model_count=2`）。
- **真实调用冒烟（结构化结果）**：`store_sentiment._call_llm_coding` 基于 3 条合成脱敏英文评论试跑返回 **SMOKE_OK**（1661ms），`coded_keys=['insights','summary','topics']`、`summary_present=True`、`summary_len=58`、`topics_count=5`、`insights_count=4`、`cost_micros=922`，不产生数据库/账本写入。
- **配置布尔值与评审隔离**：运行时 `store_sentiment.configured()=True`、`_llm_configured()=True`、`_reviews_source_configured()=True`；部署环境 `SAGE_STORE_SUPPLY_ACTIVATION_ENABLED=1` 对应运行时 `STORE_SUPPLY_ACTIVATION_ENABLED=True`；运行时 `STORE_WORKFLOW_LIVE_CHARGE_ENABLED=False`（`backend/settings.py:245` 硬编码保持关闭）。外部评审链路保持隔离：`store_review.configured()=False`、`_engine_configured()=False`、`REVIEW_KEY_ISSET=False`（未配置评审 MCP 凭据）。
- **只读不变量与应急回退**：DB 只读核验 `purchase-2026-12` `published=12`、`credits_verify_1c:1` `retired=1`、`django_migrations=81`，8 条 `StoreWorkflow` 维持 `preparing`；紧急回退命令为将部署环境变量置 `SAGE_STORE_SUPPLY_ACTIVATION_ENABLED=0` 后仅重建 `app`，`db`/`web`/`egress` 不受影响。

## Wave S4-B1 官网下载页 Sage.app 0.3.0 GA 切版、生产上线与公网实核台账（单一版本源 `src/desktop-release.json`） · 2026-12-23

遵循单一版本源与“先二进制、再 `latest-mac.json`、后官网镜像”切版顺序，本台账记录正式版 `0.3.0` 官网预切版验收（下方 Pre-switch 记录）及随后完成的 0.3.0 安装包交付、生产切换与公网实核（下方 Post-cutover 记录）；后续纯文档台账提交不改变已上线运行镜像源码锚点。

### 预切版记录（Pre-switch）

- **单一版本源更新（`src/desktop-release.json`）**：`version` 升至 `0.3.0`，`size_mb` 为 `425`（`445,186,776` bytes / 1048576 ≈ `424.56` → `425 MB`），`sha256` 为 `f00df9298fe3dc03383038cb6356771b53327a5f5a6a5d84f633888a754e9e98`，`developer_id` 保持 `KUCMBTLGS8`；`notes.zh` / `notes.en` 按 0.3.0 发布说明更新。`README.md` 当前版本与分发文件名同步至 `0.3.0`；`src/tests/scripts/build.py` 中无残留硬编码 `0.2.11` / `508 MB` / `a930f3b4` / `Sage-0.2.11` 断言。
- **公证安装包与更新源凭证（`/private/tmp/sage-ga-0.3.0-handoff/ga-handoff-manifest.json`，tag `v0.3.0`，promotion `d634ccfde7cdfa5a132ea54b35274d8a20d7a91a`，日期 `2026-12-23`）**：
  - `Sage-0.3.0-arm64.dmg`（`445,186,776` bytes，SHA-256 `f00df9298fe3dc03383038cb6356771b53327a5f5a6a5d84f633888a754e9e98`）；
  - `Sage-0.3.0-mac.zip`（`324,631,914` bytes，SHA-256 `db4a25a011045ccda9ebf254fd150e6b481b96f172968f582f9e8e4683f29a5f`）；
  - `latest-mac.json`（`642` bytes，SHA-256 `f6ff7d5d13ade875868ef565bffeca018821c8a3b2e1f5cf8400842085d6332d`，`currentRelease=0.3.0`，`pub_date=2026-12-23T11:24:09.744Z`）；
  - `sanbao-v2-crowdtest-0.3.0.tar.gz`（`3,839,688` bytes，SHA-256 `50f67116773a891c319b213138d06aee09af415a552abce7bd507ee11384a89a`）。
- **静态页重建与占位校验**：`python3 build.py --release` 生成 `pages/download.html`、`pages/download-en.html` 与 `dist/`；两页均含 `0.3.0` / `425 MB` / `f00df9298fe3dc03383038cb6356771b53327a5f5a6a5d84f633888a754e9e98` / `KUCMBTLGS8` / `Sage-0.3.0-arm64.dmg` 及静态兜底链接 `/releases/Sage-0.3.0-arm64.dmg`，`{{DESKTOP_*}}` 未解析占位为 `0`，无残留 `0.2.11`；保留 `/releases/latest-mac.json` 渐进增强。
- **预切版验证读数（全部 PASS）**：`npm --prefix web-store run typecheck` 通过、`npm --prefix web-store test` **20/20** 通过；`node ../Sage-Native-soul/scripts/dev/verify-pin.mjs contracts-pin.json ../Sage-Native-soul` **36/36 PASS**（`contracts-pin.json` 保持 `049ea001` 零改动）；`node tests/bilingual-content-audit.cjs`、`node tests/content-pages-audit.cjs`、`node tests/website-account-contract.cjs`、`env -u SAGE_DB_NAME SAGE_ENV=test .venv/bin/python tests/deployment-artifact-audit.py` 全绿；Playwright `backend.website_browser_tests` **2/2 OK**（Playwright 真实浏览器，19.308s）；`SAGE_URL=http://127.0.0.1:8896 node tests/release-audit.cjs`（本地 `dist/` 静态服务，真实浏览器）通过（含 `download.html` / `download-en.html` 320/390/1440 视口与全站链接 200）；`tmp/gate-result.json` 保持 Wave S3-Cloud 全量门禁 `mode=full` / `requireNoSkip=true` / 22/22 passed（未覆写），`backend/settings.py` 8 项 `BILLING_*_ENABLED` 与 `STORE_WORKFLOW_LIVE_CHARGE_ENABLED` 默认值保持 `False` 零改动。

### 生产切换与公网实核（Post-cutover） · 2026-12-23

遵循仓库铁律（**应用镜像源码锚点与后续纯文档运维台账 HEAD 分离**），已基于 `39de2319bb806d933b902a6ccdf1f1b3fbb06a42` 完成 0.3.0 生产切换与公网验收；本条纯文档台账提交不改变已上线 `sage-web` 运行镜像源码锚点 `39de2319...`（后端 `sage-app` 源码锚点保持 `36b464465627a76be005f404b3ce990f8448e0ea` 未改，仅重标 `sage-app:39de2319...`）。

- **UTC 时间线**：预冻结与备份 `2026-12-23T12:36:54Z` → `deployment.env` 与 `releases/current` 切换 `12:37:36Z` → 仅滚动 `web` 开始 `12:37:47Z`、healthy `12:38:19Z`（32s）→ 终态不变量检查 `12:39:12Z`。
- **镜像、回滚标签与发布布局**：纯净 `git archive 39de2319` 构建 `sage-web:39de2319bb806d933b902a6ccdf1f1b3fbb06a42`（Id `sha256:385ba2687bd837844f22ab2bbe74eef98374c49abbd7fde9dcdbe39ba9afd72f`，`linux/amd64`，`145,214,385` 字节，User `101:101`；基础镜像 `sage-web:base-39de...` Id `sha256:9db9b76e...`）；镜像归档 `/private/tmp/s4-b1-dist/sage-web-39de2319...tar`（`43,749,992` 字节，SHA-256 `c3be5f3a056a45fda61fbb82c8b9ace7b364e46beaa5d2860901afc620454b10`）上传后远端复核一致并 `docker load`，远端 Id 一致；`/srv/sage/dist/store` 精确 **72** 页、无 Node 残留，沙盒 `nginx -t` 输出 `configuration syntax is ok` / `configuration test is successful`。固化回滚标签 `sage-web:rollback-pre-0.3.0` → `sha256:1f557f3c04e185c85a9011551b7ea3bd75bf00e4ca4969676607e6d95d98bf93`，`sage-app:39de2319...` → `sha256:deb0d1a30ea19be33aa12af45dae131c8ca17ad7d2219db7ca96a18c39458695`；`/opt/sage-docker-preview/releases/39de2319.../drafts/restricted-deploy/` 按 S3 同构 23 文件（`sage-compose.sh` SHA-256 `6fe92a07583f818fcf4cfa9377be692e160eff826c1eeba70464a0b668d1b4ca`）。
- **配置切换与单容器滚动**：`deployment.env` 前 SHA-256 `5d4c73bbb8176edb2fd29b6ccd0c1c5db1e1c6eaabc1124a3cf92e306a8d4e37`（631B `600 root:root`），原子备份 `deployment.env.bak-pre-0.3.0-20261223T123654Z` 同哈希；切换后 SHA-256 `2e6e3ab13b83fb430fd9db1953f913d430819e90ee48d4d61919af9630ba7d37`，仅改第 1 行 `SAGE_IMAGE_TAG=39de2319...`，`SAGE_COMPOSE_OVERLAYS="alipay wechat sales"` 不变；`releases/current -> 39de2319...`。仅执行 `sage-compose.sh up -d --no-deps --no-build --force-recreate web`，新 `sage-preview-web-1` 容器 ID `205af20347e26b88c0422d0d919601ffddc1a720c932163d1db660dabdf06a14`（`running healthy`、`restarts=0`）；**db / app / egress 容器 ID 全程不变且 `restarts=0`**：`sage-preview-db-1` `9bbb687ad169f91e46848de375691e3d609cd7e30f98ccc8bab06afbb494f7ee`、`sage-preview-app-1` `50f0fe67200283d2b63c052e07565725bf7d4adc9abb74f4967efe1277f161b6`、`sage-preview-egress-1` `730df57f79f24481082807ed10cbc3e556c31005cdda7917f17dd1acbeeb09e2`；新旧 web 容器 `/etc/nginx/nginx.conf` 均 `63ef9647...` 不变，宿主 `/etc/nginx/nginx.conf` `8dcb91c4...` 不变，挂载 `/opt/sage-downloads -> /srv/sage/dist/downloads`（`rw=false`）不变。
- **众测包叠加与 `latest-mac.json` 原子切流**：`sanbao-v2-crowdtest-0.3.0.tar.gz`（`3,839,688` 字节，SHA-256 `50f67116773a891c319b213138d06aee09af415a552abce7bd507ee11384a89a`，327 文件）叠加至镜像两路径 `/usr/share/nginx/html/internal/app-crowdtest/` 与 `/srv/sage/dist/internal/app-crowdtest/`，`index.html` `6280dabdc6e506e382d42f7c8047b31ed6fff79209c606c7bd1c9d6cd3b294b3`（49,719B）、`harness.js` `f65a215d8c95aad1ff594a130bc7608dac05901d5c4a94b5e6e41d27c7f5d133`（3,470,909B）。`/opt/sage-downloads/latest-mac.json` 先上传 `.tmp` 校验 `642B` / `f6ff7d5d13ade875868ef565bffeca018821c8a3b2e1f5cf8400842085d6332d`（`currentRelease=0.3.0`，顶层与 `releases[0].updateTo.sha256` 均为 `db4a25a0...`）后原子 `mv -f`，切后哈希一致；旧 `.bak-0.2.11`（`fd173be4...`）、0.2.11 DMG/ZIP（`a930f3b4...` / `c038f7e1...`）及 0.3.0 DMG/ZIP（`f00df929...` / `db4a25a0...`）均完整保留在 `/opt/sage-downloads/`，无 `.part` 残留。
- **公网 23/23 核验全部 PASS（`https://sagegogo.com`）**：`GET /releases/latest-mac.json` `200`（642B，`f6ff7d5d...`，`currentRelease=0.3.0`，`Cache-Control: no-cache`）且 Range `bytes=0-99` → `206 bytes 0-99/642`；`HEAD /releases/Sage-0.3.0-arm64.dmg` `200`（`445,186,776B`，`Accept-Ranges: bytes`）与 Range `206`；`HEAD /releases/Sage-0.3.0-mac.zip` `200`（`324,631,914B`，`Accept-Ranges: bytes`）与 Range `206`；`/releases` `302 -> /releases/latest-mac.json`、`/releases/` `404`；`/pages/download.html`（`16,349B`，`efec4915...`）与 `/pages/download-en.html`（`16,488B`，`d5042790...`）均 `200`，含 `0.3.0`=12 / `425 MB`=1 / `f00df929...`=2 / `KUCMBTLGS8`=4 / `Sage-0.3.0-arm64.dmg`=5 / `data-desktop-release` / `/releases/latest-mac.json`，`{{DESKTOP`=0、旧 `0.2.11`=0；`/health/ready` `200`；`/` `200`（`388,176B`，`59c1fd51...`）；`/store/` `200`（`29,934B`）；`/api/billing/catalog` `200`（`version=2026-12-19.1`、`terms_version=purchase-2026-12`、`mode=development`、`checkout_enabled=False`、`currency=CNY`、`plans=6` + `credit_packs=4`，无 `credits_verify_1c` / `0.01`），`/pages/pricing.html` / `pricing-en.html` / `billing.html` / `billing-catalog.json` / `store.html` 均 `200` 无残留；库内只读核验 `published=12`（全部 `purchase-2026-12`）、`credits_verify_1c:1 retired=1`、`django_migrations=81`；匿名内部面 `/internal/app-crowdtest`、`/internal/app-crowdtest/`、`harness.js`、`/internal/store-official/` 均 `401`（`Basic realm="Sage internal"`；crowdtest/index 与 `harness.js` 为 `X-Frame-Options: SAMEORIGIN` + `X-Robots-Tag: noindex, nofollow, noarchive` + CSP `frame-ancestors 'self'`，其余 `DENY`）；同镜像合成口令只读沙盒授权访问 `/internal/app-crowdtest/` `200`（`index.html` `6280dabd...` 含 `<meta name="sage-app-version" content="0.3.0">`、`harness.js` `f65a215d...`，`Cache-Control: private, no-cache`），生产容器两路径 crowdtest 哈希与 0.3.0 包一致；`/api/desktop/account` 无令牌 `401`（`desktop-bearer-required`）；`/api/payments/webhooks/alipay` 与 `wechat` `GET` `405`（`Allow: POST`）。独立只读复核与 `../Sage-Native-soul/scripts/check-evidence-sync.mjs` 均 PASS（`gate-ok(22/22, requireNoSkip=true)`，`contracts-pin.json` 保持 `049ea001` 零改动，本地 `tmp/gate-result.json` 保持 `9eea360e...` 未覆写）。

## Wave S3-Cloud：SQLite 测试根因修复、官网下载页单一版本源与 `36b4644` 生产零停机滚动台账 · 2026-12-23

遵循仓库铁律（**应用镜像源码锚点与后续纯文档/运维台账 HEAD 分离**），本条纯文档台账提交不改变已测运行镜像源码锚点 `36b464465627a76be005f404b3ce990f8448e0ea`（该提交已推送 `mine/main`，`origin` 零触碰）。

- **SQLite 测试 `sqlite3.InterfaceError` 根因与修复**：根因是默认内存共享 SQLite（`file:memorydb_default?mode=memory&cache=shared`）下 `LiveServerTestCase` 请求线程复用同一 `sqlite3` connection，并发访问 `/api/auth/session`、`/api/billing/organization` 时触发 `sqlite3.InterfaceError: bad parameter or other API misuse` 与结果行错乱（`IndexError`）导致 500/401。`backend/settings.py` LOCAL 分支将测试库改为文件型 `tmp/sage-local-test.sqlite3`（`timeout=30`、`transaction_mode=IMMEDIATE`、`PRAGMA journal_mode=WAL; synchronous=NORMAL`），使每个请求线程持有独立连接；`AccountBrowserTests` + `BusinessManagementBrowserTests`（11/11 Playwright）连跑 3 次 `Ran 11 tests, OK`，零 flaky、零 500。
- **官网下载页正式版一键切版机制**：新增唯一桌面版本配置源 `src/desktop-release.json`（`version/size_mb/sha256/developer_id/notes`）；`src/pages/download.html` 改用 `{{DESKTOP_*}}` 占位符，由 `build.py` 与 `src/localize_en.py` 统一渲染中英文 `pages/download.html`、`pages/download-en.html` 与 SEO/OG 描述。静态 HTML 保留当前线上真实存在的 `0.2.11` 兜底链接（`/releases/Sage-0.2.11-arm64.dmg`，JS 未执行零 `404`），同时渐进增强请求 `/releases/latest-mac.json`，当版本严格高于静态兜底且 `HEAD /releases/Sage-<新版本>-arm64.dmg` 返回 `200` 时平滑替换版本/文件名/按钮链接/SHA-256（清单无 `dmg_sha256` 时隐藏旧校验行）；切版唯一顺序见下节。
- **双栈全量门禁读数**：默认 SQLite 模式 `scripts/gate.sh full` 为 **22/22 passed、failed=0、ok=true、requireNoSkip=true**（`backendModuleCount=50`），后端 `Ran 1288 tests in 149.382s`、`OK (skipped=78)`（78 项均为 PostgreSQL-only 锁/回滚用例在 SQLite 的预期 skip），`verify-pin.mjs` **36/36 PASS**（`contracts-pin.json` 保持 `049ea001` 零改动）、`web_store_test` **20/20**；隔离 PostgreSQL 16（本地 `127.0.0.1:5433`、`SAGE_DB_NAME=sage_cloud_s3`）`scripts/gate.sh full` 为 **22/22 passed、failed=0、ok=true、requireNoSkip=true**，后端 `Ran 1288 tests in 459.386s`、`OK`（`# skipped 0`，含 11/11 Playwright 真实 Chrome），clean-room / deployment-artifact / egress-config / egress-proxy / engine-interface-registry / expand-only-migration / store-infra-bridge / store-v2-contract / billing / billing_rules / bilingual-content / content-pages / website-account-contract 审计与 web-store typecheck/test/build/build:internal/verify m1/m2、`build.py --release` 全绿。
- **镜像、众测包与部署包凭证**：以纯净 `git archive 36b46446` 多阶段构建 `sage-app:36b464465627a76be005f404b3ce990f8448e0ea`（`sha256:deb0d1a30ea19be33aa12af45dae131c8ca17ad7d2219db7ca96a18c39458695`）与 `sage-web:base-36b464465627a76be005f404b3ce990f8448e0ea`（`sha256:98fe888a33d13bebd138701acea1c53cdd2c28d739ed94ab2f878d57fce11943`）；叠加最新众测包 `sanbao-v2-crowdtest-6193a99.tar.gz`（SHA-256 `9fdc435e643098fb5569418a072ad78682445fc2eed32fa39fa4175108de78c5`，327 文件、无 `._*`；`index.html` `f8ba06978563c440f018a2d4980396e4a6b56e3d52109be19e99426839e32188`，`harness.js` `5f8f721fb939647621615622df83417b6652749093d2e25ae2a0a67c62b51b0a`）至 `/usr/share/nginx/html/internal/app-crowdtest/` 与 `/srv/sage/dist/internal/app-crowdtest/`，产出最终 `sage-web:36b464465627a76be005f404b3ce990f8448e0ea`（`sha256:1f557f3c04e185c85a9011551b7ea3bd75bf00e4ca4969676607e6d95d98bf93`）；两镜像均为 `linux/amd64`、零 Node 残留，`/srv/sage/dist/store` 精确 **72** 页，沙盒 `nginx -t` 输出 `[notice] configuration syntax is ok` 与 `[notice] configuration test is successful`（`--network none --add-host app:127.0.0.1` + 合成 secrets）。部署包 `sage-docker-36b464465627a76be005f404b3ce990f8448e0ea-deployment.tar.gz`（`160,624,966` 字节，SHA-256 `f28e4b4b10efeeaa3d207ba9e23af82b40fd43986b52d7d7b454441d9a09029a`；`images-linux-amd64.tar.gz` `160,543,783` 字节 / `1dc70d1360f624464b45b88d156623fdde792baa7f177f327b6b3a635d6fb588`）25 项清单全 `OK`、无 `._*`、首页 SHA-256 `59c1fd511840a51a1b29bf2a17556aaffd034ab1dd611b3d03a1d6111a8f0d6b`。
- **生产机零停机滚动与红线读数（`81.68.192.59` · `sage-preview` `9444` 栈）**：升级前固化回滚标签 `sage-app:rollback-pre-s3`（`sha256:47ff5037aaebd70cf42ada9e38f279e966ce8d8192a3f1b08314a4866f4c209a`）与 `sage-web:rollback-pre-s3`（`sha256:5f62faf3b8147f8779561041725c7f5e790dd71b09bd81e505ebc1fd0be42a97`），配置备份 `/opt/sage-docker-preview/deployment.env.bak-pre-s3-20261223T090453Z`，PG16 在线热备 `/var/backups/sage/pre_s3_20261223T090453Z.dump`（`657,816` 字节，SHA-256 `7ed05ddb6e79a021b8981a18cade41cb429de30e8ea079f6235f34b96f1d8316`，`pg_restore --list` 1,203 项）；`migrate --plan`（新镜像 `--no-deps`）确认 `No planned migration operations.`，随后仅将 `SAGE_IMAGE_TAG` 切至 `36b46446...`、切换 `releases/current -> 36b46446...` 并以 `--no-deps` 串行滚动 `egress`（`730df57f...`，11s healthy）、`app`（`50f0fe67...`，12s healthy）、`web`（`801d3d69...`，31s healthy）；终态四容器全部 `Up (healthy)` 且 `restarts=0`，`sage-preview-db-1` 容器 ID `9bbb687ad169...` 与 `restarts=0` 全程不变，`django_migrations=81`，库内 `purchase-2026-12` `published=12`、`credits_verify_1c:1` `retired=1`。宿主机 `/opt/sage-downloads/latest-mac.json`（`fd173be4...`）与 `shared/secrets/billing_sales.json`（`8f196d6b...`）逐字节未动；容器内 `/etc/nginx/nginx.conf`（`63ef9647...`）、宿主机 `/etc/nginx/nginx.conf`（`8dcb91c4...`）与既有配置一致；两路径 crowdtest 文件哈希均与包内一致；`backend/settings.py` 8 项 `BILLING_*_ENABLED` 与 `STORE_WORKFLOW_LIVE_CHARGE_ENABLED` 代码默认值保持 `False`（未改 `contracts-pin.json` 与 `SAGE_COMPOSE_OVERLAYS="alipay wechat sales"`）。
- **公网实核读数（12 组端点全部 PASS）**：`/health/ready` `200`；`/` `200` 且首页 SHA-256 `59c1fd51...` 与 candidate 一致；`/pages/download.html`（`16,284B`，`b717b372...`）与 `/pages/download-en.html`（`16,410B`，`94d5df76...`）均 `200` 且含 `0.2.11` / `508 MB` / `KUCMBTLGS8` / `/releases/Sage-0.2.11-arm64.dmg` / `a930f3b4...` / `data-desktop-release` / `/releases/latest-mac.json`，`{{DESKTOP` 未解析占位为 `0`；`/releases/latest-mac.json` `200`（`currentRelease=0.2.11`，`650B`）且 Range `206`（`bytes 0-99/650`）；`HEAD /releases/Sage-0.2.11-arm64.dmg` `200`（`532,221,845B`，`Accept-Ranges: bytes`）；`/api/billing/catalog` `200`（`terms_version=purchase-2026-12`、`mode=development`、`checkout_enabled=False`、`plans=6` + `credit_packs=4`、无 `credits_verify_1c`）；`/store/` `200`；`/internal/app-crowdtest`、`/internal/app-crowdtest/`、`/internal/app-crowdtest/harness.js`、`/internal/store-official/` 匿名均 `401`（`Basic realm="Sage internal"`，crowdtest 带 `X-Frame-Options: SAMEORIGIN`）；同镜像合成口令只读沙盒授权访问 `/internal/app-crowdtest/` `200`（`index.html` `f8ba0697...`、`harness.js` `5f8f721f...`，`Cache-Control: private, no-cache`、`X-Robots-Tag: noindex, nofollow, noarchive`、离线 CSP `frame-ancestors 'self'`）；`/api/desktop/account` 无令牌 `401`（`desktop-bearer-required`）；`/api/payments/webhooks/alipay` 与 `wechat` `GET` 均 `405`（`Allow: POST`）。

## Wave S4 官网下载页正式版一键切版步骤（单一桌面版本源 `src/desktop-release.json`） · 2026-12-23

`src/desktop-release.json` 是官网下载页唯一的桌面版本配置源（`version` / `size_mb` / `sha256` / `developer_id` / `notes.zh` / `notes.en`）；`src/pages/download.html` 使用 `{{DESKTOP_*}}` 占位符，`build.py` 与 `src/localize_en.py` 在构建时统一渲染中英文 `pages/download.html`、`pages/download-en.html` 及 SEO/OG 描述，不再散落硬编码版本号、DMG 文件名、体积或 SHA-256。静态 HTML 始终输出当前线上真实存在的 `0.2.11` 兜底链接（`/releases/Sage-0.2.11-arm64.dmg`），JS 未执行或无网络时零 `404`；页面同时以渐进增强方式请求 `/releases/latest-mac.json`，当 `currentRelease/version` 为更高正式版本且 `HEAD /releases/Sage-<新版本>-arm64.dmg` 返回 `200` 时，平滑更新版本展示、文件名与下载按钮指向最新公证安装包（若清单未提供 `dmg_sha256` 则隐藏旧版 SHA-256 行，避免展示错误校验值）。

**切版唯一顺序（严守“① 先二进制 → ② 再 `latest-mac.json` → ③ 最后官网静态页重建与滚动”）：**
1. 将公证通过的新版 `Sage-<VERSION>-arm64.dmg`（及 `Sage-<VERSION>-mac.zip`）上传宿主机 `/opt/sage-downloads/`，本地与远端复核 `shasum -a 256` 与字节数，公网 `HEAD https://sagegogo.com/releases/Sage-<VERSION>-arm64.dmg` 返回 `200`。
2. 生成新 `latest-mac.json`（`currentRelease`/`version`/`url`/`sha256` 指向 `Sage-<VERSION>-mac.zip`；可选附带 `dmg_url`/`dmg_sha256`/`dmg_size_mb` 供下载页动态切换 SHA-256 与体积），原子替换 `/opt/sage-downloads/latest-mac.json` 并保留 `.bak-0.2.11` 备回，确认公网 `GET /releases/latest-mac.json` 返 `200` 且 `currentRelease` 正确。
3. 在本仓编辑唯一配置 `src/desktop-release.json`：更新 `version`、`size_mb`、`sha256`（`.dmg`）、`notes.zh`、`notes.en`（`developer_id` 不变时保持 `KUCMBTLGS8`）。
4. 执行 `python3 build.py --release`（`scripts/gate.sh full` 内也会执行），生成 `pages/download.html` / `pages/download-en.html` 与 `dist/`，确认 `grep -c '{{DESKTOP' pages/download*.html` 为 `0` 且中英文页面均含新版本、新 DMG 链接、新 SHA-256，无残留旧版本硬编码。
5. 跑 `scripts/gate.sh full` 双栈门禁（含 `content-pages-audit.cjs` / `website-account-contract.cjs` / `release-audit.cjs`），提交并推送 `mine main`，再从 `<SHA>` 纯净 `git archive` 构建 `sage-web` 滚动替换 `sage-preview-web-1`；上线后公网复核 `/pages/download.html`、`/pages/download-en.html` 展示新版本且 `HEAD /releases/Sage-<VERSION>-arm64.dmg` `200`、`/releases/latest-mac.json` `200/206`。

## Wave S2-Cloud 首发排雷、`0026` 迁移与四层 `sage-web` 零停机升舱台账 · 2026-12-23

遵循仓库铁律（**应用镜像源码锚点与后续纯文档/运维台账 HEAD 分离**），已在本地隔离 PG16（`SAGE_DB_NAME=sage_cloud_s2`）通过全量门禁后，以纯净 `git archive` 从 `8fc775b437534a444370a4e0ea14717fcb3c514b` 构建 `linux/amd64` 镜像并完成生产主站（`81.68.192.59` · `sage-preview` `9444` 栈）零停机滚动升舱；本条纯文档台账提交不改变已测运行镜像源码锚点 `8fc775b437534a444370a4e0ea14717fcb3c514b`。

- **阶段 1 首发日排雷与门禁读数（`b4600f8..8fc775b`）**：① 未配外部 LLM 密钥时，`SYN0000101..0103` 合成示例试跑由确定性内置基准数据完整产出报告/评论/主题三件套（`30d=32` / `90d=128` 行，`cost_micros=0`、零扣费、可重复），正式计费运行仍严守 `assert_supply_activation_enabled()`，未配真实工作流返回零黑话 `409 WORKFLOW_NOT_READY`，并新增激活清单 `docs/STORE_WORKFLOW_ACTIVATION_CHECKLIST.md`；8 项 `BILLING_*_ENABLED` 与 `STORE_WORKFLOW_LIVE_CHARGE_ENABLED` 默认值保持 `False`。② 补齐并核销桌面深链锚点：`billing.html#credits`（`#quota` 视图别名）、`enterprise.html#contact`、`profile.html#organization`、`team.html#members`、`pages/store.html#apply` 与 `/store/` `#apply` 落点，并加固 `build.py` 对陈旧 `web-store/out` 的重建检查；`download.html` / `download-en.html` 下载入口复核无断链。③ `DV-3` 净化：`src/pages/catalog.js` 客户可见文案改为渲染专家花名 `p.name`，构建后客户可见 DOM 文本零 `BVS-xx` / `AGT-0xx` / `MGT-0xx` 裸露（内部键名保留），仓根 `README.md` 同步更新为当前 `sagegogo.com` 架构。④ 隔离 PG16 `scripts/gate.sh full` **22/22** 步骤通过、后端 **Ran 1288 tests, OK**（`0 failed, 0 skipped`；含 `11/11` Playwright 真实 Chrome 用例）；`verify-pin.mjs` **36/36**（`contracts-pin.json` 保持 `049ea001` 零改动）、`store-v2-contract-audit.py` **6/6**、`clean-room-audit.py` / `engine-interface-registry-audit.py` / `expand_only_migration_check.py` / `deployment-artifact-audit.py` 全绿；其中单测因系统时钟跨入未发布 2027 工作日历而在 `b98fc1e` 冻结测试夹具时钟至 2026-06-15（生产 `_business_due` fail-closed 逻辑未改动）。
- **镜像、四层 `sage-web` 资产与防丢失预检**：`sage-app:8fc775b437534a444370a4e0ea14717fcb3c514b`（`sha256:47ff5037aaebd70cf42ada9e38f279e966ce8d8192a3f1b08314a4866f4c209a`）与基础 `sage-web:base-8fc775b437534a444370a4e0ea14717fcb3c514b`（`sha256:15e28245c2746b650d03c4c3e92a0c6ff248a2f1129dc8e01908275057c741cb`）均由纯净 `git archive` 多阶段构建；在此基础上叠加众测 V2 包 `sanbao-v2-crowdtest-e0b752dc5.tar.gz`（SHA-256 `c8289e976f3ecfe7b3810ae8a4b3d553750a7e41531fb26d349ff6f87cdbbe54`，327 文件；`index.html` `f8ba06978563c440f018a2d4980396e4a6b56e3d52109be19e99426839e32188`，`harness.js` `77dae95d12c4bcf48552b452c06aa825974b47c0774a80f1cff8294e157c6345`）至 `/usr/share/nginx/html/internal/app-crowdtest/` 与 `/srv/sage/dist/internal/app-crowdtest/`，产出最终 `sage-web:8fc775b437534a444370a4e0ea14717fcb3c514b`（`sha256:5f62faf3b8147f8779561041725c7f5e790dd71b09bd81e505ebc1fd0be42a97`），并通过 `--network none` + `--add-host app:127.0.0.1` 沙盒 `nginx -t`。部署包 `sage-docker-8fc775b437534a444370a4e0ea14717fcb3c514b-deployment.tar.gz`（`160,551,846` 字节，SHA-256 `6ee8c6a9a8d669fdac346c96cf7c934d92a699b622fe5cf519bb4cd987b65a59`）25 项清单全 `OK`，无 `._*` 残留；`/srv/sage/dist/store` 静态 HTML 精确 **72** 页，`/srv/sage/dist/install/market.md`（`7,496B`，`034869c2...`）、`pages/billing.html`（`6c7167a5...`）、`downloads/latest-mac.json`（`fd173be4...`）与宿主机只读挂载 `/opt/sage-downloads -> /srv/sage/dist/downloads` 四层资产共存。
- **回滚锚点、在线热备与 `0026` 零停机滚动**：升级前按实际运行镜像固化回滚标签 `sage-app:rollback-pre-0026`（`sha256:e1916cf1e191465e7e6bb48d74366024ef0f91173225a156b504255f6baff135`，原运行 `sage-app:cc86a07fe...`）与 `sage-web:rollback-pre-0026`（`sha256:b2398beebffc78f054d49437f0f2c5cc09bf83836f38c141c28f558bb4eec26a`，原运行 `sage-web:crowdtest-e0b752dc5-billing-276bd81`）；配置备份 `/opt/sage-docker-preview/deployment.env.bak-pre-0026-20261222T200647Z`（原 `SAGE_IMAGE_TAG` 记录为 `276bd81b...`），仅将 `SAGE_IMAGE_TAG` 切至 `8fc775b437534a444370a4e0ea14717fcb3c514b` 并切换 `releases/current` 软链。在线热备 `/var/backups/sage/pre_0026_20261222T200647Z.dump`（`653,251` 字节，mode `0600`，SHA-256 `516bc5a5f0b29a86b9da57a8d16fda0e24350a01773a60d62fb647436ec6f81b`，`pg_restore --list` 含 1,185 项 TOC）；经 compose `migrate` 服务 `--no-deps` 应用 `backend.0026_w2_revocation_and_voc_file`（`django_migrations` 80 → 81，DDL 由 `sage_migrate` 执行），随后依次 `--no-deps` 滚动 `egress`、`app`、`web` 达到 `healthy`。终态 `sage-preview-db-1` 容器 ID `9bbb687ad169...` 与自 `2026-12-19T09:57:27Z` 起零重启完全一致（`restarts=0`），四容器全部 `Up (healthy)` 且 `restarts=0`。
- **容器内与公网实核读数（全部 PASS）**：容器内 `revoke_desktop_token`（无 `--confirm` dry-run）正常返回 `{"dry_run": true, ...}`，`store_draft_review --list-pending` 返回 `{"pending": []}`；`/etc/nginx/nginx.conf` 哈希 `63ef9647...` 保持一致，crowdtest 双路径 `index.html` / `harness.js` 与备份包逐字节一致；库内 `purchase-2026-12` `published` 精确 **12** 档、`credits_verify_1c:1` `retired` = **1**。公网 HTTPS：`/health/ready`、`/pages/pricing.html`、`/pages/billing.html`、`/store/`、`/releases/latest-mac.json`、`https://store.sagegogo.com/install/market.md`（`7,496B`）均 `200`，`/releases/latest-mac.json` Range 请求返 `206`；`POST /api/desktop/token/revoke` 未认证返 `401`（`desktop-bearer-required`，非 `404`，证明新路由在线）；`/api/payments/webhooks/alipay` 与 `wechat` `GET` 均返 `405`；`/api/billing/catalog` 返 `200`（`plans=6` + `credit_packs=4` 共 12 档挂牌、精确 `unit_amount_minor=1` 为 **0**、无 `credits_verify_1c` / `0.01` 残留；`mode=development`、`checkout_enabled=False` 与收费开关关闭一致）；`/internal/app-crowdtest/` 匿名返 `401`（`Basic realm="Sage internal"`），同镜像合成口令只读沙盒授权访问返 `200` 且 `index.html` 哈希 `f8ba0697...`、带 `SAMEORIGIN` / `private, no-cache` / `noindex, nofollow, noarchive` / `frame-ancestors 'self'` 响应头（沙盒与临时口令已清理）。

## 众测 V2 包（`e0b752dc5`）热更新、`credits_verify_1c:1` 退役与 12 档正式套餐全面挂牌台账 · 2026-12-20

遵循仓库铁律（**应用镜像源码锚点与后续纯文档运维台账 HEAD 分离**），生产主站（`81.68.192.59` · `sage-preview` `9444` 栈）已在 `sage-preview-db-1`、`sage-preview-egress-1`、`sage-preview-app-1` 全程零重启的前提下，串行完成众测 V2 静态层热更新与 12 档正式商业套餐切流挂牌：

- **已上线运行镜像锚点（冻结）**：`app` 与 `egress` 运行 `sage-app:276bd81b9ac67195e3afc8dcacd4a832b23752f1`；`web` 基于 `sage-web:crowdtest-356a52069-billing-276bd81`（`sha256:10d88cb9c138f847a84271c611ab03d67710a5bbff33fc95dc81a7c3dcb7c5e6`，保留作秒级回滚标签）仅热替换 `/usr/share/nginx/html/internal/app-crowdtest/` 为 `sanbao-v2-crowdtest-e0b752dc5.tar.gz`（本机与远端 `/var/backups/sage/` 双端复核 SHA-256 均为 `c8289e976f3ecfe7b3810ae8a4b3d553750a7e41531fb26d349ff6f87cdbbe54`；解压后 `index.html` `49,670B` SHA-256 `f8ba06978563c440f018a2d4980396e4a6b56e3d52109be19e99426839e32188`，`harness.js` `3,345,151B` SHA-256 `77dae95d12c4bcf48552b452c06aa825974b47c0774a80f1cff8294e157c6345`），构建并切换至 `sage-web:crowdtest-e0b752dc5-billing-276bd81`（`sha256:b2398beebffc78f054d49437f0f2c5cc09bf83836f38c141c28f558bb4eec26a`，`2026-12-20T14:16:16Z` `--no-deps` 启动达 `healthy`，`/etc/nginx/nginx.conf` 与全部 `276bd81b` 计费静态页逐字节零变化）。
- **跳过 `¥0.01` 官网建单、`credits_verify_1c:1` 退役与 12 档正式套餐挂牌（`2026-12-20T14:17:19Z`）**：按创始人指令跳过官网 `¥0.01` 建单扫码环节（切流前实测 `sage_preview` 库 `Quote / Order / PaymentAttempt / PaymentFact / CreditBatch` 均为 `0`），在原子事务内将 `credits_verify_1c:1`（`9bbdb27c-9f5d-408f-9087-a88ce432e7c2`）置为 `retired`（严禁物理 `DELETE`），并通过 `publish_billing_products --apply` 原子挂牌全部 **12 档 `purchase-2026-12` 正式商业套餐**（`pro:1`/`pro:2` `19900`/`199000` 分、`2000` Credits/服务月；`pro_plus:1`/`pro_plus:2` `49900`/`499000` 分、`6000` Credits/服务月；`ultra:1`/`ultra:2` `199000`/`1990000` 分、`26000` Credits/服务月；`teams:1`/`teams:2` `69900`/`699000` 分/席、`8000` Credits/席/服务月；个人加油包 `credits_pack_1k:1` `11900` 分/`1000` 点、`credits_pack_5k:1` `54900` 分/`5000` 点；企业加油包 `credits_pack_10k_biz:1` `99000` 分/`10000` 点、`credits_pack_50k_biz:1` `469000` 分/`50000` 点）。硬断言生产库 `published` 总数精确等于 `12`、`draft = 0`、个人登录态 `/api/billing/purchase-catalog` 精确返回 8 档个人可购项且不含 `credits_verify_1c`。
- **公网 HTTPS 双线实核与四容器健康读数**：公网匿名访问 `/internal/app-crowdtest`、`/internal/app-crowdtest/`、`harness.js` 均返 `401`（`Basic realm="Sage internal"`），同镜像 `SNI=sagegogo.com` 合成口令沙盒返 `200` 且哈希与 `SAMEORIGIN` / `private, no-cache` / CSP 响应头一致；`/pages/pricing.html`、`pricing-en.html`、`billing.html`、`/pages/billing-catalog.json`、`/api/billing/catalog` 均返 `200`（完整展示 12 档正式套餐价格，`0` 处残留 `credits_verify_1c` 或 `0.01`）；对已下架 UUID `9bbdb27c-9f5d-408f-9087-a88ce432e7c2` 发起 `POST /api/billing/purchase-quotes` 公网匿名返 `403`、登录态拦截拒绝（`CONFIG_INCOMPLETE`，库内 `Quote = 0`）；`/api/payments/webhooks/wechat` 与 `/api/payments/webhooks/alipay` `GET` 均返 `405`；`/store/`（`200`）、`/releases/latest-mac.json`（`200`，`0.2.11`）、`/health/ready`（`200`）全部零回归；`sage-preview-db-1`（自 `2026-12-19T09:57:27Z` 起 `restarts=0`）、`egress`、`app`、`web` 四容器全部 `Up (healthy)`。

## 统一 `main` 汇合（微信 Native / 支付宝固定期限支付就绪 + Wave 2）与旧 `8003` 栈退役台账 · 2026-12-19

- **Git `main` 汇合与现网冻结边界**：已在本地 `main` 将远端 `83846b9`（`a7ae9c0` 微信支付 Native + 支付宝固定期限套餐/关单/退款、`compose.wechat.yaml`、`api.mch.weixin.qq.com` 出口白名单及交接清单）与 `4e123da6b4180553264822dde41d86403c10ae2c`（Wave 2 `W2-1` + `Sage.app 0.2.11` 双公证下载页 + `/internal/app-crowdtest/` 众测层）无损合并并通过隔离 PostgreSQL 16 全量实库与浏览器全门禁回归；**生产现网运行容器（`db / app / web / egress`）零触碰、镜像严格冻结在 `4e123da6b4180553264822dde41d86403c10ae2c`**（代码中 8 项 `BILLING_*_ENABLED` 默认值保持 `False`，待创始人敲定定价与条款后再部署统一 `main`）。生产宿主机零流量旧 `8003` 独立 Store 栈（`sage-store-web-1` / `sage-store-app-1`）已完成配置与日志归档（`/var/backups/sage/legacy-8003/`）并执行纯 `stop` 停机（未删卷、未触碰共享 `sage_preview` 库，释放 ~`163 MiB` 内存）。

## Wave 2 全栈合流与 Sage.app 0.2.11 生产滚动上线台账 · 2026-12-19

遵循仓库铁律（**应用镜像源码锚点与后续纯文档运维台账 HEAD 分离**），已完成 `W2-1`（`90714715`）与官网 `Sage.app 0.2.11` 双公证下载页更新（`4e123da6`）纯快进合入 `main` 并零停机滚动升级腾讯云生产主站（`81.68.192.59` · `9444` 栈）：

- **已上线应用镜像源码锚点（冻结）**：`4e123da6b4180553264822dde41d86403c10ae2c`（`sage-app:4e123da6b4180553264822dde41d86403c10ae2c` 镜像 `sha256:de1a7ce76c5d24ebe00a2c88698b0f607af591e4e400fd6d1c11a4d23154f05d`；干净母本 `sage-web:4e123da6b4180553264822dde41d86403c10ae2c` / `sage-web:crowdtest-clean-base` 镜像 `sha256:6181a2a10712680d9e6e3301052e5600933ba27d8e8d401cacb6035e23d71db2`；运行中 `web` 叠加镜像 `sage-web:crowdtest-356a52069-w2-4e123da` 镜像 `sha256:1b09b58ecebf9375cd9ed387aa57148e79b8866d517db6ceba6b636e3c95078a`）。本条纯文档运维记录提交**不改变**上述运行镜像源码锚点。
- **双公证 `0.2.11` 安装包与更新源凭证**：宿主机 `/opt/sage-downloads/` 先行落盘并远端复核 SHA-256（保留 `0.2.7` 旧包及 `latest-mac.json.bak-0.2.7` 备回）：`Sage-0.2.11-arm64.dmg`（`532,221,845` bytes，`a930f3b46b5ca535ab53743560ed2a77b5d0012bea2d5e8bbf96f26199578cc0`）、`Sage-0.2.11-mac.zip`（`359,322,277` bytes，`c038f7e1578cc1844d6f962d225f89f5c0edc1e72fa4c0040c8be42865517f4d`）、`latest-mac.json`（`650` bytes，`fd173be43b19e545421c7f1fcde382e1449a82c2665dcc8c133bb37825760673`，`Cache-Control: no-cache`）。
- **部署包、热备、回滚锚点与迁移检查**：纯净 `git archive` 部署包 `sage-docker-4e123da6b4180553264822dde41d86403c10ae2c-deployment.tar.gz`（SHA-256 `e54680744a4b50711d30deaf3d941f43c1029a54129e426e44a87dc73904f037`，22 项清单全 `OK`，`app`/`web` 零 Node 残留）；PG16 在线热备 `/var/backups/sage/pre_w2_20261219_175314.dump`（`629K`，SHA-256 `3e500d2bace8b530fdd56fd37e5d2c4fe44610ad7d309e8a7630d33a950b3849`，TOC `111` 项 `TABLE DATA`）；回滚标签 `sage-app:rollback-pre-w2`（`6d5d97e5489e`）与 `sage-web:rollback-pre-w2`（`16716e239a5d`）；`migrate --plan`（对 `4e123da` 镜像 `--no-deps`）确认 **0 迁移**（注：首次 `run migrate` 未加 `--no-deps` 曾因 `docker-init.sql` 挂载路径变更触发 `sage-preview-db-1` 瞬时重建并立即恢复 `healthy`，后续 `app`/`web` 均带 `--no-deps` 且 `egress` 全程 9 天零重启）。
- **公网七维核验与红线读数**：`GET /`（`200`，`59c1fd51...`）、`/pages/download.html` 与 `/pages/download-en.html`（`200`，展示 `0.2.11` / `508 MB` / `Developer ID: KUCMBTLGS8` / `/releases/Sage-0.2.11-arm64.dmg` / `a930f3b4...`）、`HEAD /releases/Sage-0.2.11-arm64.dmg`（`200`，`532221845`）、`HEAD /releases/Sage-0.2.11-mac.zip`（`200`，`359322277`）、`GET /releases/latest-mac.json`（`200`，`currentRelease=0.2.11`）、`/health/ready`（`200`）、`POST /api/auth/oidc/start`（`201`）、桌面 Bearer 无令牌（`/api/desktop/account`、`/api/desktop/store/accounts`、`/api/desktop/store/access-plans/AP-PROBE-000` 均 `401`）、`/store/`（`200`）、`/api/store/v1/catalog`（`200`，`18/18 D04-05` 零命中）、`store.sagegogo.com/install/market.md`（`200`）、`/internal/store-official/` 与 `/api/store/internal/official/reviews` 与 `/sales/`（`401`）；生产 `app` 进程内 7 项 `BILLING_*_ENABLED` 均 `False`、`StoreWorkflow` 8 条均 `preparing`、`active_staff=0`、`store_v2_supply_admission`/`store_v2_wave2_bundles` 及 `store_supply_activate`/`store_workflow_status` 就绪。
- **众测层无缝保活与旧 `8003` 只读审计**：运行中 `sage-preview-web-1` 内 `app-crowdtest/index.html`（`f8ba0697...`）、`harness.js`（`c6eafd7c...`）、`nginx.conf`（`63ef9647...`）与 `rollback-pre-w2` 逐字节一致；公网匿名 `/internal/app-crowdtest`、`/`、`harness.js` 均 `401` 且带 `X-Frame-Options: SAMEORIGIN` 与 `frame-ancestors 'self'`；以线上提取产物在本地合成口令容器（零触碰生产鉴权）跑无头 Chrome `viewport=800x840` 实测 `iframe` 渲染 `.sage-desktop` 返 `200`、侧栏折叠 `52px`、`0` 页面/`console` 错误。另对旧 `8003` 栈完成纯只读审计（未停机删数据）：`sage-store-web-1`（`10.27MiB`）+ `sage-store-app-1`（`152.7MiB`）共占 `162.97MiB`，直连同一 `sage_preview` 库、独立卷 `0` 文件，自 `2026-12-18 16:00+08` 起双方均 `0` 日志流量，`StoreDemandSignup/StoreApiKey/StoreRun` 为 `0`、`StoreDeviceAuth` 为 `1`、`StoreWorkflow` 为 `8`。

## 离线众测工作台二道门薄静态层挂载台账 · 2026-12-19

在不改变生产核心应用源码锚点（`sage-app:5e46681c464802a6064cd2ac7859301b1aacad9d`）且对 `sage-preview-db-1`、`sage-preview-app-1`、`sage-preview-egress-1` 及宿主机 `/etc/nginx/` 零触碰、零重启的前提下，已将 `Sanbao@356a52069` 封版离线众测包挂载至 `https://sagegogo.com/internal/app-crowdtest/`：

- **众测静态包与薄叠加镜像凭证**：离线包 `sanbao-crowdtest-356a52069.tar.gz` SHA-256 为 `bcc1df46e867b13e4044591c426f87398f4e99af781926f49cf4b4c0e661a78c`（无内联脚本）；基于现网 `sage-web:5e46681c464802a6064cd2ac7859301b1aacad9d` 固化 `sage-web:crowdtest-clean-base` 与回滚锚点 `sage-web:pre-crowdtest-rollback`，叠加更新 `/etc/nginx/nginx.conf`（唯一差异为 `/internal/app-crowdtest` Basic Auth 二道门、`private` 缓存分级与离线沙盒 CSP `default-src 'self'; script-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'`）及 `/usr/share/nginx/html/internal/app-crowdtest/` 静态目录，构建运行镜像 `sage-web:crowdtest-356a52069`（`sha256:a5898f3ff82ee0087ad8eaed3cb9629b5b68684a93ea9bafadbc93dbeacc3e4b`），经一次性只读沙盒预检（`nginx -t` + 零 Node 残留）后仅对 `web` 单容器执行 `--no-deps` 热替换。
- **公网 HTTPS 与无头 Chrome 六维实测**：公网匿名访问 `/internal/app-crowdtest`、`/internal/app-crowdtest/`、`harness.js` 均返 `401`（`Basic realm="Sage internal"`）；主站 `/`（`200`）、`/store/`（`200`）、`/api/store/v1/catalog`（`200`）、`/internal/store-official/`（`401`）及 `https://store.sagegogo.com/install/market.md`（`200`）全部零回归；授权态下 `index.html`、`harness.js`（`private, no-cache`）、`.woff2` 与 `.webp`（`private, max-age=86400`）均返 `200` 且携带离线 CSP 与 `noindex, nofollow, noarchive`，真实无头 Chrome 直连实测 `A05c-sentiment-3step-quote`、`a08f-calculators-pass-and-abstain`、`55b-excel-cell-diff` 三剧本 `.sage-desktop` 正常渲染，`0` CSP 拦截、`0` `console.error`。
- **同源窄窗 `iframe` 响应头热修（`r2`）**：基于 `sage-web:crowdtest-clean-base` 仅将 `/internal/app-crowdtest/` 调整为 `X-Frame-Options: SAMEORIGIN` 与 `frame-src 'self'; frame-ancestors 'self'`（主站与 `/internal/store-official/` 维持 `DENY` / `'none'` 不变），上线 `sage-web:crowdtest-356a52069-r2`（`sha256:16716e239a5d6944bf3c5ddcf059768ea62045d818545cce177e9ca489917010`），无头 Chrome 实测 `viewport=800x840` 外层 `.sage-wh-iframe` 成功挂载同源 `.sage-desktop` 且 `.product-sidebar` 折叠为 `52px`（`0` CSP/XFO 报错，`db / app / egress` 零重启）。

## Store V2 生产主站零停机滚动上线台账 · 2026-12-18

遵循仓库 `README.md` 铁律（**应用源码锚点、部署配置提交和运维记录分别核验，不能用后续文档 HEAD 替换已测镜像来源**），生产宿主机（`81.68.192.59` · 主站 `sage-preview` 栈，宿主机 Nginx 反代 `127.0.0.1:9444`）已完成 Store V2 零停机滚动发布与现网冒烟验收：

- **已上线应用镜像源码锚点（冻结）**：`5e46681c464802a6064cd2ac7859301b1aacad9d`（`sage-app:5e46681c464802a6064cd2ac7859301b1aacad9d` 构建镜像 `sha256:6d5d97e5489e7cb2e2d1a65bf6a229d5275d95bef23b9a9010d17bff1870581f`；`sage-web:5e46681c464802a6064cd2ac7859301b1aacad9d` 构建镜像 `sha256:d0cd17d3cf1ccc9151315bd2435acab0c30ddaeb4d6a199b8584cc54769bc09a`）。**明确声明**：分支后续追加的离线契约测试/CI 门禁提交（`1d09336`、`54ae5ab`）及本条纯文档运维记录提交均**不改变**线上已测运行镜像源码锚点 `5e46681c464802a6064cd2ac7859301b1aacad9d`。
- **部署包、PG16 热备与回滚锚点凭证**：
  - 纯净 Git 归档部署包 `sage-docker-5e46681c464802a6064cd2ac7859301b1aacad9d-deployment.tar.gz`（`152,851,658` 字节）SHA-256 为 `20a80adba09324c78b6c237b28823250cde6c88e60be97a9b2634f324167afa3`（包内 `images-linux-amd64.tar.gz` SHA-256 为 `f757cf1357385c51b59a9d8628e91c117b723a97be9c219ec5f6ee6436fa26b3`，22 项清单 `sha256sum -c` 全 `OK`，一次性容器预检 `artifact_verified` 零 Node 残留，cron 脚本 `0755` 执行位已加固）；
  - PG16 在线一致性热备路径 `/var/backups/sage/pre_store_v2_20261217_210805.dump`（`573 KB`），SHA-256 为 `b4a797902e0f1fe27513c6e2d66e0a0ef55fa3208a67c762ba87afd6da6147cb`（`pg_restore -l` 存量 `store_*` 表清单完整，替换前访问日志经 `sage-log-archive.sh` 快照归档）；
  - 回滚镜像标签已固化：`sage-app:rollback-prev` → `aa2e478ba7a1`（`sha256:aa2e478ba7a1f70db1f013b45f78b4461e0cdc7fd63e9f780677283d04305b22`，原 `a1c07118...`），`sage-web:rollback-prev` → `187c9ce6df7c`（`sha256:187c9ce6df7c44f2a43cf5e59526e5a85c5eb7df45121457d0db50e4bef11984`，原 `87373e97...`）；配置快照 `/opt/sage-docker-preview/deployment.env.bak-pre-store-v2-20261217_210805`，原软链记录 `/tmp/sage_prev_release_20261217_210805.txt`。
- **增量迁移与零停机切流顺序**：严格按 `DB 增量迁移 → app → web` 滚动执行，`sage-preview-db-1` 与 `sage-preview-egress-1` 全程零中断；`migrate`（`sage_migrate` 角色）经 `--plan` 校验仅含 2 项纯增量建表后执行 `--noinput`，依次应用 `backend.0024_store_v2_catalog_gaps_access`（`OK`）与 `desktop_governance.0002_ud04_capability_ledger`（`OK`），随后滚动替换 `sage-preview-app-1`、`sage-preview-web-1` 至 `healthy` 并切换 `/opt/sage-docker-preview/releases/current` 软链。
- **公网六维冒烟读数（全部 PASS）**：
  1. **公开页面与缓存头**：`https://sagegogo.com/` 返 `200`（SHA-256 `59c1fd511840a51a1b29bf2a17556aaffd034ab1dd611b3d03a1d6111a8f0d6b` 与构建包逐字节一致）；`https://sagegogo.com/store/` 返 `200` + `Cache-Control: no-cache` + `X-Robots-Tag: noindex, nofollow, noarchive` + `深圳市众妙之门科技有限公司` / `粤ICP备2026173751号`；`/store/_next/static/css/fd920cd0b6efb3f4.css` 返 `200` + `Cache-Control: public, max-age=31536000, immutable`；
  2. **Catalog V2 与卖家面脱敏**：`GET /api/store/v1/catalog`、`/api/store/v1/catalog/content-review`、`/api/store/v1/gaps/registry` 均返 `200`，响应体零内部研发编码与成本字段泄漏；
  3. **旧路由保参跳转桥**：`/pages/store.html`、`/pages/store-device.html?user_code=TEST`、`/pages/store-confirm-en.html?quote=Q12345`、`/pages/store-industrial-content-audit.html` 均返 `200` 并携带 `window.location.replace` 同源保参脚本；
  4. **内部面双门锁死**：匿名访问 `https://sagegogo.com/internal/store-official/`、`/api/store/internal/official/reviews` 及 `/sales/` 均返 `401`；
  5. **主站全站防漂移与 `store.sagegogo.com` 双栈统一收口**：主站 `https://sagegogo.com/install/market.md` 返 `200`（`text/markdown`），主站 `POST /oauth/device` 返 `200` 且 `verification_uri` 指向 `https://sagegogo.com/store/device/`，合式 `POST /api/auth/oidc/start` 返 `201`，`/releases/latest-mac.json` 返 `200`，`/api/desktop/account` 未带令牌返 `401`，`/health/ready` 返 `200`；随后经批准对宿主机 `/etc/nginx/conf.d/store.sagegogo.com.conf` 完成零停机热重载收口（原配置备份于 `/etc/nginx/backups/store.sagegogo.com.conf.pre-9444-20261218_160134`，不动 `8003` 旧容器），实测 `https://store.sagegogo.com/` 返 `301 -> https://sagegogo.com/store/`、其他网页路径 `301 -> https://sagegogo.com$request_uri`，而 `/install/market.md`（`200` / `text/markdown` / `7496B`）、`/oauth/device`、`/oauth/token`、`/mcp/v1`（无令牌 `401` 返回 `keys_url: https://sagegogo.com/store/console/keys/`）四路径已全部统一命中 `127.0.0.1:9444` 主站 `5e46681c` 栈，彻底消除 `store_files` 跨卷隔离与镜像代际差；
  6. **Append-Only 锁与商业扣费开关红线**：生产库已挂载 `trg_immutable_capabilitycandidaterecord`、`trg_immutable_competencyevidencerecord`、`trg_immutable_dutyslotevent` 不可变触发器；8 条 `StoreWorkflow` 全部维持 `preparing`；线上 `sage-preview-app-1` 进程内四个商业扣费开关 **`BILLING_SALES_ENABLED=False`、`BILLING_CREDITS_PURCHASE_ENABLED=False`、`BILLING_ALIPAY_LIVE_ENABLED=False`、`BILLING_WECHAT_LIVE_ENABLED=False`** 全部实测为 `False`。

## Store V2 前后端重构与全栈门禁验收记录（2026-12）

基线自 `main`（`6892bd2`）切出独立特性分支 `feat/store-v2-modernization`，完成 Sage Store V2 前后端现代化重构、平滑切流与全栈门禁封版验收：

- **前端静态导出与公私物理隔离**：`web-store/` 基于 Next.js 15 App Router（`output: 'export'`、Apple HIG 零渐变语义令牌、亮暗双模、`tabular-nums`）交付 **52 条双语核心公开路由门禁**（五大支柱 + 控制台 18 条子路由 × 中英 + 8 条标准工作流详情 × 中英，连同 Wave 2 与桌面兼容别名预渲染共输出 72 个 `dist/store/**/*.html` 静态页），以及 32 个 `/pages/store*.html` 中英同源保参（`?query` + `#hash`）轻量跳转桥；官方供给内部评审台 `store-official` 独立编译输出至 `dist/internal/store-official/`，挂载于 `/internal/store-official/` 并受容器 Nginx Basic Auth 与 Django `is_staff` + 三权分离（提报 / 复核 / 裁决互斥）五道准入硬门双重保护，公开产物树、`⌘K` 与 `sitemap.xml` 零内部路由或 `BlueprintInspector` 泄漏。
- **后端增量迁移、Clean-Room 范围与三轨 API**：新增向后兼容迁移 `backend/migrations/0024_store_v2_catalog_gaps_access.py` 与控制面事件账本迁移 `backend/desktop_governance/migrations/0002_ud04_capability_ledger.py`（严守「Store 不建第二企业经营状态账本」）；原生 Clean-Room 实现六维经营范围校验器 `backend/store_operating_scope.py` 与标准合成夹具 `backend/fixtures/store_synthetic_v1.json`（2 个合成租户、3 个测试实例，显式 `"synthetic": true`）；交付 Web 同源会话轨 `/api/store/v1/catalog*`、`/api/store/v1/gaps/*`、`/api/store/v1/trials/synthetic`、`/api/store/v1/runs/<number>/governance|stop|bind-matter|confirm-matter-receipt`、`/api/store/v1/access-plans*`、`/api/store/v1/governance/*`，桌面宿主 Bearer 轨 `/api/desktop/store/access-plans/*`（Claim-Check 一次性短效票据兑换与宿主签名四态 `AccessReceipt` 回传），以及内部评审轨 `/api/store/internal/official/reviews*`，同时平滑切换官网导航、账户中心控制台快捷入口与 OAuth/MCP/运行确认回调 URL。
- **全栈自动化门禁实测证据**：① 隔离 PostgreSQL / Django 测试中 **153 项** Store 与桌面治理单测（含 `store_v2_m1/m2/m3_tests.py`、`desktop_governance_tests.py`、`desktop_store_tests.py` 及既有 Store 全套用例）全部通过，0 失败、0 跳过；② **Playwright E2E**（`tests/store-v2-e2e.cjs`、`tests/store-ui.cjs`）覆盖 1280×900 桌面与 390×844 移动视口、亮暗主题、五大支柱、32 个旧页保参跳转桥、`⌘K` 寻源、商品编码琥珀色一键脱敏、7 维门禁灯排障展开、离线签名接入回退与 `#WO-108` 共享依赖退出锁，0 页面错误、0 控制台错误；③ **6 大 CI 静态与动态契约断路器**（`tests/store-v2-contract-audit.py` 及其 `--self-test` 6 项负例注入自检）6/6 全绿，验证零渐变、Clean-Room 禁词零命中、公私产物隔离、卖家接口与 DOM `D04-05` 零内部研发编码、合成夹具纯净度、全量 `noindex,nofollow` 与法定主体 `深圳市众妙之门科技有限公司` / `粤ICP备2026173751号` 100% 覆盖及 Kander ≤1000 行门禁；④ **Docker 四阶段构建与 16 阶段容器安全审计**（`Dockerfile` 编译期 `store-build` 阶段 + 运行态 `db + app + web` 三容器只读根文件系统，`tests/store-infra-bridge-audit.py`、`tests/deployment-artifact-audit.py` 与 `tests/docker-audit.py` 16 阶段全绿）。
- **安全与商业发布红线**：`BILLING_SALES_ENABLED`、`BILLING_CREDITS_PURCHASE_ENABLED`、`BILLING_ALIPAY_LIVE_ENABLED`、`BILLING_WECHAT_LIVE_ENABLED` 维持 `False`；**真实人民币扣费与外部店铺高危写穿透保持关闭，未自动部署公网**，本轮仅在本地 `feat/store-v2-modernization` 分支完成原子提交封版，未执行远端推送或生产库迁移。

## 当前代码整合同步 · 2026-10-20

用户本轮授权整合已验收成果并同步GitHub的main和feat/billing-accounts；两分支无分叉冲突，数字员工素材已包含。合同采购咨询允许1人提交，正式套餐起购条件不变。最新1099项本地PG/HTTP浏览器、16套页面检查和发布文件核对见`BILLING_DEVELOPMENT.md`最新记录；旧“仅开发分支、不合main”限制属于先前批次。当前仍未部署本轮源码、迁移生产数据库或开放收费/公网，真实渠道和商业清单另行验收。

## 当前代码同步入口 · 2026-10-13

用户已授权核实后提交推送开发分支，准确范围和本轮新鲜测试以`BILLING_DEVELOPMENT.md`顶部记录为准。下文2026-10-11及更早的“未提交”、550项等是历史批次事实，不代表本轮状态。代码同步不合并主分支、不执行生产迁移、不部署或开放网站；真实供应商、正式协议、支付及同伴场景仍单独验收。

## 当前执行收口 · 2026-10-11

当前核验对象是 `feat/billing-accounts` 的已批准本地工作区，不是 GitHub 或生产。逐项执行步骤、完成标准、风险及统一材料清单见 `BILLING_DEVELOPMENT.md` 的“各阶段详细执行顺序”和“执行中统一材料登记”。以下历史条目中的“尚无独立注册/Google/手机号/邀请码调用方”已被本轮本地实现覆盖；历史测试数不作当前全量证据。

邮箱资料→必须设密码→CAPTCHA→验证码→首页、密码登录、原身份找回及全部会话撤销、Google托管代码/加密身份验证及三个账号分支、+86手机注册/密码登录/恢复已开发并分别独立审查通过。邀请码最终锁行复核已接入邮箱、手机及Google首次注册，不改既有用户归因；旧普通OTP绕行关闭。原生密码管理器的HTML语义/粘贴/显隐已测，真实设备生成、保存与再次选择仍未实测。没有真实供应商或生产完成声明。

头像“实际文件已写、DB持续失败或提交结果不确定”缺口已最小修复：先独立提交清理资格，再持锁完成保存/事务；异常不盲删当前文件，清理只按持久队列定点执行。独立隔离PG60项/17.801秒/0跳过及预测性锁窗口负对照通过。新增存储验证门禁默认关闭，真实媒体挂载、同锁主机与调度还需现场验收，不能据本地POSIX测试开启未知NFS/多主机存储。

整站新鲜前端fixture：邮箱176、Google64、手机64布局；原24删除弹窗、8资料、6用量布局保留；地球实际运行与暂停/恢复、90批员工/场景、12视口组合、26入口及中英40篇文档通过，0页面错误。两次源码副本release构建150公开文件/17,157,753字节逐文件相同。头像与邮件窄修独立冻结后最终隔离PG550项/182.372秒/OK、0跳过，包括真实本地Chrome→Django→PG；迁移往返/无漂移、独立pg_dump/pg_restore全行/序列/schema与恢复重放通过，测试容器已清理。证据`tmp/auth-implementation/final-postgres-recovery-r2.log`。供应商仍为隔离替身，不代表真实送达、资金调用或生产部署。

仍未完成：云入站实际隔离/受限部署，真实CAPTCHA/Google/SES/SMS联调，正式协议/邀请码运营材料，支付渠道和未批准商业参数、两个同伴执行端、订阅企业及售后相关缺口、安装包/录屏和正式开放。已发现SMS部署E005旧模板依赖；三个运行时用途仍逐项拒绝缺配置，部署按全部用途或批准用途分期的策略集中待确认。未自动commit、push、生产迁移、真实发送或deploy。

## 邀请码基础增量 · 2026-10-10

已按综合PRD的确认规则实现服务端清单规范化/校验、人工CSV原子导入（默认dry-run）、永久博主映射、新用户创建与归因的最终锁行事务、受限`/sales/`只读四列列表/筛选/CSV导出。清单默认未就绪，不配置不假成功；空码不依赖清单，非空无效/停用明确提示“无效邀请码，请检查”，服务故障与无效码区分。无用户奖励、邀请码设置页或自动佣金，普通销售权限不自动拥有归因权限。

最终新鲜证据：隔离PostgreSQL全量408项／123.121秒／0跳过，包括26项邀请码及3项真实并发；迁移往返、无漂移、备份恢复及停用码/历史归因保留通过。check、JS语法及diff检查通过，详细日志`tmp/invitation-postgres-verified.log`，使用内存邮箱，不证明真实送达。独立审查发现内部显式User主键可能覆写旧行，反例由红转绿、独立限定复核批准后重新完成上述全量；不使用修前407项作终版证据。具体命令与边界见`BILLING_DEVELOPMENT.md`。

本轮仅邀请码独立基础切片。旧合并OTP入口仍缺完整必设密码/CAPTCHA注册链，因此没有把邀请码接到旧接口；正式独立注册与Google首次注册还未调用新事务。真实“邀请码—博主”清单、正式授权人员和生产配置尚未提供/执行。新增backend迁移0008只用于隔离测试，无生产变更、提交、部署或真实发送。不能宣称邀请码正式注册全流程或完整认证计划已完成。

## 认证密码增量 · 2026-10-10

按综合官网PRD确认的新规则完成网站设置/重置密码的8–16位四类可见ASCII校验与单框输入；认证页和个人设置共用双语错误提示、持久说明及输入框内显隐。所有空白/Unicode/控制字符拒绝，超长输入不截断；保留Django常见及用户资料相似性检查，管理员原长度不放宽。历史有效密码登录不套新规则，原邮箱验证、一次消费、撤销全部会话及注销安全边界保留。

新鲜证据：专项23项，隔离PostgreSQL全量382项／0跳过，迁移往返及备份恢复通过；中英前端fixture和整站release回归通过，首页地球/员工目录无退化。构建及源码合同通过；详细命令、日志和浏览器输入边界见`BILLING_DEVELOPMENT.md`及`design-qa.md`最新密码条目。

只完成完整认证计划中的密码子项。独立注册及必须设密码的完成链、密码→真实CAPTCHA、Google三分支、手机密码、原生密码管理器实际保存、真实邮件送达仍待开发/验收。使用内存邮箱和fixture，不代表正式服务联通。现有工作区与分支保留，未commit、push、生产迁移或deploy。

## 账户中心视觉接续 · 2026-10-10

用量明细和我的账单已按用户提供的Qoder整页截图结构重构，采用Sage品牌、居中导航、浅蓝按钮／底色和统一字号，不引入Qoder促销、产品专属入口或未批准报价。用量保持用户已确认的模拟模式，筛选、热力图、趋势和记录可交互，但不形成实际消费。账单沿用现有账户／订阅／订单接口，未订阅、空订单、加载失败明确呈现，不伪造付费状态；高级账务功能保留于折叠菜单。

个人设置移除重复页头并缩小头像／正文；全站顶部“咨询和演示”改为“下载”，正文咨询入口与表单不变；语言及账户hover展开，保留键盘和触屏，账户无下拉箭头。本轮新鲜前端fixture：个人设置8组、用量6组、删除弹窗24组、双语密码流程；账单概览12组含200%文字；首页双语12种视口组合，全部无页面错误。源码构建、资源合同与同画布视觉核对通过，详见`BILLING_DEVELOPMENT.md`及`design-qa.md`最新条目。

仅本地前端交付与只读fixture预览，未提交或部署。本轮未改或重新验收后端；下方PostgreSQL377项为此前密码功能记录。真实任务、邮件送达、支付和正式公网验收仍独立推进。

## 开发接续 · 2026-10-10

个人设置第3版与已确认的Qoder式内容交互已落地：右侧头像编辑／更换／移除、名称行内保存、邮箱只读复制，设备分页与hover注销及批量注销，通知默认开启且保留明确关闭，高级设置依次为通知、删除账号、重置密码。原官网导航替代“返回官网”，桌面居中、窄屏折叠；官网其他已确认页面未重设计。删除余额、企业责任及人工处理规则沿用10月9日记录，生产门禁仍关闭。

完整密码登录与原邮箱验证设置／重置流程已接入前后端。重置撤销所有设备与先前验证码、不自动登录、不复活已删除账号；新用户不通过密码暗中注册。后台迁移0007为新增purpose、用户绑定和通知默认值，未执行生产迁移。真实邮箱送达及SES专用密码模板仍需提供与验收，不把内存邮箱和SDK fixture当真实发送。

新鲜证据：隔离PostgreSQL377项全部通过、0跳过；迁移往返及备份恢复不变量通过。浏览器中英、4种屏宽整页、24组删除弹窗文字缩放与密码负向／成功流程fixture通过。实现和设计同画布比较见`design-qa.md`最新条目；详细测试、限流修正与发布边界见`BILLING_DEVELOPMENT.md`顶部。工作保留在`feat/billing-accounts`未提交，不等于GitHub或生产已更新。

## 开发接续 · 2026-10-09

个人注销与企业成员停权已增量实现，最终验证以`BILLING_DEVELOPMENT.md`本日记录为准。个人设置新增专用邮件验证码、未默认勾选的确认、简单注销及复杂申请进度；企业管理新增owner限定的移除成员弹窗及不可覆盖历史。两项功能独立，不把席位解绑当企业停权，不因注销自动清零购买额度。已取消此前强制放弃额度的设计。

真实账号注销默认关闭，正式保留政策、邮箱送达、处理人员、节假日工作日历及定时清理尚待上线准备。企业停权可立即撤销网站与账务访问，但真实任务执行系统不在本次实现范围，待交接不是交接已完成。未改首页、AI团队、企业服务的已确认设计；没有生产发布或GitHub提交。下方2026-10-06删除功能未开发的表述仅为历史快照。

## 开发接续 · 2026-10-06

用户确认保留既有工作区变更作为基线。本轮在 `feat/billing-accounts` 增量实现：邮箱 SMTP/腾讯云 SES 模板接入、腾讯云 SMS 审核与配置门禁、个人名称/私有头像/通知偏好、真实会话撤销、匿名咨询接收及受限销售管理、完成后90天咨询清理命令。姓名和头像持久化，邮箱只读；位置没有定位来源时显示未知，不伪造城市。头像旧文件删除失败进入持久重试队列，不能静默遗留。

前端使用真实同源接口；示例用量仍不产生订单、付款或 Credits 消费。英文 AI 团队、企业服务及40篇文档已同步，中英正文共用交互结构，失效文章地址显示明确未找到。两个真实试用执行器仍关闭，下载入口不改文案且不虚构安装包。

账号删除只实现资格检查与关闭门禁：正式保留规则未确认，未实施实际删除或删除验证码流程。SES/SMS 的SDK接收回执不等于收件箱或手机真实送达；本轮没有真实发送、生产迁移或正式部署。实现提交 `a7659d2`，包含用户确认保留的既有后端基线；只交付开发分支，不合并main。部署配置与测试证据见 `BILLING_DEVELOPMENT.md` 顶部。下方“初始审计”与未勾选TODO保留作历史基线，不可将其旧状态或计划设计当成当前验收。

## 初始审计（开发前历史快照）

中文官网已实现可构建的页面、统一导航与配色，以及部分会话、账户和账务接口。不能认定正式前后端交付完成：咨询不发送、试用不能启动真实任务、个人设置不能编辑、分享站未接通账户API，英文三页仍是旧内容。

本次不修改业务代码，不接支付，不迁移生产数据库。下方开发计划已依据用户逐项确认更新；未确认的实施细节和外部配置不得冒充已就绪。数字员工头像和职责目录不等于50个可执行Agent；企业服务架构图也不是已接通ERP、CRM、HR系统的证明。

## 版本证据

本轮分享版本25已由托管平台返回 `succeeded`：https://sage-billing-preview.lillian-lige.chatgpt.site 。只发布静态官网，公开范围沿用原站public。独立发布源SHA `d8cef04966d917fe2d0a6f154631602544e216aa`；141文件/16,926,720字节；产物hash `sha256:51de7d559ff10b9dc4cd3a5f0fdffc01106784eb29198c2c3a7004f051006178`。部署ID `appgdep_6ac4a3a0656081919a61ce69865b824c`。发布前分享checkout的dist与本地dist逐文件一致；没有公开后端、文档、数据库或测试数据。平台成功状态是本轮发布证据，不宣称已经公网验收账户/任务。

- 当前工作区：`feat/billing-accounts`，本地HEAD `36b2f3d`。大量官网源码修改及整个 `backend/`、`manage.py`、开发文档和新增测试尚未纳入该工作区提交。
- 2026-10-06只读 `git ls-remote origin`：GitHub HEAD/main为 `1422cbd04f28d29d595510f9ebc84162f083e8ec`，未返回同名 `feat/billing-accounts` 远端分支。
- 当前已有 `origin/main` 对象与远端该SHA一致，顶层包含静态官网，不含 `backend/`、`manage.py`、`docs/`。本地当前实现不能当作GitHub main已实现。
- 本次静态分享从当前 `dist` 同步到独立Sites源仓库，不提交或推送用户GitHub仓库。独立发布提交不是Sage-2.0业务仓库提交。
- 本次静态合同测试：`node tests/content-pages-audit.cjs`通过，7类页面、21共享路由、50岗位、8专业域、9场景45阶段、40篇文档；不是浏览器或生产闭环证明。
- 本次纯逻辑测试：`PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p test_billing_rules.py`，21项通过；`git diff --check`通过。没有本轮重跑完整PostgreSQL/SMTP/真实任务测试。
- 最近本地浏览器已检查首页“提交预约”、共享咨询弹窗及页面加载；以前的账户fixture与PG测试作为历史证据保留，不能合并为本轮真实登录验收。

## 七类页面覆盖

注册和登录是同一个验证码验证页面，按七类页面审计；个人设置、订阅与账单、下载入口作为用户旅程依赖另查。

| 页面 | 已有实现 | 未闭环/需要完善 | 当前证据 |
| --- | --- | --- | --- |
| 首页 | 星空地球、场景展示、导航随背景切换、完整内容、咨询滚动、首页表单 | 咨询仅本地提示未发送；“下载Sage”落点没有安装包 | `src/index.template.html:89,104`、`src/app.js:52`、`src/pages/download.html:3` |
| AI团队 | 首屏插图、专业内容、50岗位八域目录、头像资源、响应式布局 | 目录展示不是Agent执行；英文内容未同步；需完整中英键盘/放大验收 | `src/pages/ai-team.js:5-24`、`build.py:35-40` |
| 企业服务 | 业务架构图、六阶段切换与键盘、共享居中咨询弹窗 | 咨询未接收；图示不代表企业系统集成已交付；英文仍旧版 | `src/pages/enterprise-page.js:5-40`、`src/pages/site-shell.js:69-74` |
| 价格 | 方案、周期切换、统一按钮；已有账务页目录/报价/条款/建单代码 | 正式金额、额度、条款版本需批准；部分客户管理操作关闭；真实支付排除 | `src/pages/billing.js`、`backend/views.py:355-469`、`backend/settings.py:91-101` |
| 文档 | 40篇中文正文、目录、标题正文搜索、空结果、历史导航、手机目录 | 英文正文未同步；正文依赖JS；失效slug回退概述；没有反馈接收闭环 | `src/pages/docs-page.js:227-278`、`src/pages/docs.html:9` |
| 免费体验 | 场景/示例展示、登录返回、读取资格与原任务、已存报告阅读与JSON下载 | 启动按钮禁用；无公开启动/恢复接口、真实执行器、完整任务进度闭环 | `src/pages/experience.js:59-61,181,198-229`、`backend/trials.py:1-4` |
| 注册登录 | 会话/验证码申请/验证前端、同源返回白名单、邮箱OTP后端、首次验证创建账户 | 真实邮件送达与公网联调未验收；手机号关闭；正式协议/隐私仍待确认 | `src/pages/auth.js:9-23,75,104,120`、`backend/views.py:109-240` |

## 后端实际能力与缺口

### 账户与个人设置

邮箱OTP已有有效期、错误次数、Session绑定、一次性消费、IP/身份限流、摘要存储及SMTP发送代码。配置未就绪会503，手机号登录始终关闭，不能把手机号输入UI视作短信实现。会话、当前计费账户切换、CSRF退出已有接口。

个人设置目前只读；会话返回 `display_name=''`，无资料更新路由。现有页面不能支撑用户设置自己的显示名。共享退出POST后重新读取会话确认已经实现，但跨标签、页面恢复与真实服务联调仍需专项验收。

证据：`backend/views.py:109-136,156-240,289-302,321-354`；`src/pages/site-shell.js:20-46`。

### 咨询与预约

官网表单字段为公司、手机号、选填邮箱、问题描述，首页和弹窗都阻止提交，不发送或保存。

后端已有 `billing/purchase-inquiries`，但面向已登录owner/billing_admin，字段是company、seats、requirements、contact_email，并非官网咨询契约。不能直接将匿名四字段表单接到该接口，也不能说完全没有任何询单能力。已有采购询单包含限流、10分钟相同输入去重及审计，可参考并复用已存在的工具函数，不先加Service/Manager层。

缺少公开咨询接收、受权销售查看/处理、明确责任人和通知；“提交预约”应表示提交咨询请求，不应伪造已约定日期或销售已联系。

证据：`src/app.js:52`；`src/pages/site-shell.js:69-74`；`backend/views.py:249-283,289-302`。

### 免费体验和真实任务

已有资格/原任务/报告持久化内核、同用户任务幂等与完成后消费资格。当前公共API只有GET trial；内部start/event函数不是任务执行器，没有网页抓取与公开完成。示例和哈希不能替代真实报告质量验证。

官网开发必须覆盖启动、进度、刷新恢复、失败、报告阅读下载和一次体验资格闭环；执行器所需输入、数据授权、模型/工具边界须先确认。接收Shopify链接时，现有语法检查不足以替代网络层SSRF、DNS、重定向与内网地址隔离。

证据：`backend/trials.py:19-44,77-151`；`backend/views.py:298,333-337`；`src/pages/experience.js:59-61,181-229`。

### 账务非支付部分

已存在批准商品目录、报价/条款、幂等建单/恢复、订单与订阅、站内通知、Credits流水、企业成员/席位只读和内部额度预占/结算/释放。不是全静态，也不是已可售。企业编辑、发票、部分订阅变更能力关闭；跨期任务结算主动拒绝未定规则。真实渠道、扣款、退款、自动扣款本次不列开发项。

本轮只保留正式商品内容、权限、账户隔离、读取与用户反馈验收；不借此次官网计划改变原D01-D16商业门禁，也不把财务历史计划重复勾为已完成。

证据：`backend/views.py:355-469`；`backend/commerce/billing.py:973-1060`；`backend/commerce/subscriptions.py:436-491,1023,1163-1179`。

### 发布与全站质量

已存在Django生产安全配置、Host约束、secure cookie、CSRF/HTTPS/HSTS、live/ready、request_id与失败响应；没有本次公网账户API验收。生产明确禁止Django本地静态服务，须部署同源静态/API、正式进程及持久化PostgreSQL，不能公网暴露runserver。

生产代理下OTP读取REMOTE_ADDR，必须按实际代理链确定可信客户端来源，否则可能共用限流；不得直接盲信外部X-Forwarded-For。readiness只证明库与迁移，不证明邮件/执行端。

中文/英文三页不等价：`build.py:35-40`保留旧英文team/enterprise/docs，旧英文导航登录链接也未匹配共享账户入口选择器。当前无统一canonical/hreflang/OG；部分页无description；文档失效地址无明确404策略。SEO和分享meta需在正式域名确定后输出，预览与账户页面单独定索引策略。

证据：`backend/settings.py:9-88`、`backend/apps.py:8-34`、`backend/views.py:34-55,171,508-519`、`build.py:35-40`、`src/pages/site-shell.js:8`。

# 已确认开发计划与TODO

本节是2026-10-06逐项确认后的执行基线，覆盖上一次未确认计划。当前实现状态以上方开发接续及开发记录为准；以下未勾选内容不代表已验收。未获确认的保留规则和外部配置不得自行补全。

## 一、交付目标与不做事项

本期目标：在现有设计上完成可提交、可复建、可测试的官网与账户系统，打通邮箱登录、个人设置和咨询接收；免费体验保留介绍，等待同伴交付执行器。开发完成并测试后，提交、推送GitHub开发分支；不合并main，不部署腾讯云正式环境。

代码完成与外部联调分开验收：没有发信配置时可以交付通过隔离测试的接入代码，但不能标注“真实邮箱验证已验收”。域名晚提供不阻塞本地开发、测试和代码提交。

明确不做：真实支付/扣款/退款渠道、产品录屏、下载安装包、50个Agent执行平台、ERP/CRM/HR真实系统接入、完整CRM、同伴负责的两个场景执行器。不上线伪任务，不把测试付款或模拟用量当真实账务。正式部署材料准备不等于获准部署。

## 二、已确认决策清单

| ID | 已确认规则 | 验收约束 |
| --- | --- | --- |
| D01 | 先交付代码，域名由用户另行提供；腾讯云服务器已购买 | 不因域名未就绪停下独立代码工作；不自行部署/改DNS |
| D02 | 两个真实体验场景由同伴开发，尚未就绪 | 保留介绍/示例，启动按钮“即将开放”并禁用，不重复开发执行器 |
| D03 | 咨询可匿名提交，四字段保持现有设计 | 公司/品牌、必填手机号、选填邮箱、问题描述；不强迫注册 |
| D04 | 咨询保存数据库并进入受权销售后台 | 成功为“预约申请已提交”；不宣称已约定时间或销售已联系 |
| D05 | 销售后台最小闭环 | 查看、分配负责人、待处理/跟进中/已完成、内部备注、审计；不扩展CRM |
| D06 | 咨询完成后90天清除个人信息，授权人员可提前删除 | 清除联系方式/问题全文及含同类信息的备注；审计不保留原文 |
| D07 | 邮箱验证优先，腾讯云SES；腾讯云短信最后开发 | 真实送达未验收前不模拟成功；短信未就绪不开放手机号登录 |
| D08 | 个人信息包含名称、头像、邮箱 | 名称/头像可修改，邮箱只读并可复制；不开发更换邮箱 |
| D09 | 头像支持上传/移除 | JPG/PNG/WebP，2 MB以内；方形裁剪、圆形显示；后端解码重编码，拒绝SVG/动图 |
| D10 | 活跃会话显示客户端、位置、IP、创建时间 | 单个和批量注销其他设备，保留当前会话；位置粗略，未知则“未知”，不采集精确定位 |
| D11 | 产品更新/使用技巧通知默认关闭 | 用户主动开启；验证码/安全及必要服务通知不受影响 |
| D12 | 删除账号需邮箱验证码及条件检查 | 有效订阅、未结订单、企业唯一管理员责任先处理；全会话失效，清可删除资料，保留必要账务 |
| D13 | 用量默认本人，企业汇总仅受权管理员 | 未接任务可展示“示例数据 · 不产生实际扣费”；不写账本、不变余额 |
| D14 | 我的账单复用现有账务 | 当前方案/订阅状态/订单/Credits流水按权限；无真实账单为空，支付操作禁用 |
| D15 | 中文英文同步交付 | 七类官网页和个人设置/用量/账单功能、内容边界一致；40篇文档同步 |
| D16 | 首页保留“下载 Sage”，点击暂无反应 | 暂不可用语义，不导航、不下载、不弹出假成功 |
| D17 | 开发与测试完成后提交推送开发分支 | 保留原改动，按清单提交；不合并main、不部署生产 |

## 三、优先级、依赖和责任

P0表示本期关键闭环/安全门禁，P1表示同次代码交付中的内容和体验完善，P2表示最后执行的短信。P2不是永远不做；外部材料不足时单独标“接入代码已实现/真实验证待材料”，不能阻塞邮箱版本。

| 工作包 | 优先级 | 前置依赖 | 主要产物 | 责任 |
| --- | --- | --- | --- | --- |
| W00 基线与版本治理 | P0 | 当前工作区核对 | 范围清单、隔离测试/复建方法 | Codex；用户处理归属争议 |
| W01 邮箱登录 | P0、首先保障 | W00；SES资格/域名用于真实验收 | 接入、登录回原页、失败边界 | Codex；用户提供云侧配置 |
| W02 会话管理 | P0 | W01会话契约 | 会话清单/撤销/跨标签保护 | Codex |
| W03 资料与头像 | P0 | W01/W02 | 个人设置页面、资料/头像读写 | Codex |
| W04 咨询与销售后台 | P0 | W00；后台受权账户依赖W01 | 匿名接收、销售处理、清理机制 | Codex；用户指定接收人 |
| W05 通知偏好与账号删除 | P0 | W01–W04、账务只读事实 | 偏好、目的绑定验证、删除门禁 | Codex；用户确认未决保留细则 |
| W06 用量/账单/体验边界 | P1 | 身份/账户隔离 | 示例用量、真实账单、体验禁用 | Codex；同伴提供未来任务契约 |
| W07 双语和官网收口 | P1 | W01–W06按模块稳定 | 双语官网/文档/设置，meta | Codex |
| W08 回归与代码交付 | P0贯穿、主版本收口 | W00–W07 | 测试证据、开发分支提交/推送 | Codex |
| W09 腾讯云短信 | P2、最后开发 | 主版本邮箱/账户/咨询通过 | 手机验证码接入和独立验收 | Codex；用户提供短信审核材料 |
| H01 未来真实体验联调 | 外部依赖、非本期执行器任务 | 同伴的两个场景就绪 | 启动/状态/报告/资格联调 | 同伴负责执行；双方联调 |
| H02 腾讯云正式发布 | 本次不执行 | 域名/环境/负责人/单独授权 | 部署/恢复/HTTPS验收 | 用户另行确认 |

默认由Codex实施和记录证据；用户负责云账号、域名、发信/短信资质与接收人授权。没有资料不伪造配置。W02/W03/W04可在身份契约稳定后拆分并行；W05必须先解决账户删除与会话撤销的竞态。英文随每包同步，不推到最后才发现布局问题。

## 四、实现原则与现有能力复用

沿用静态HTML/CSS/JS构建 + Django 5.2 LTS + PostgreSQL，不迁移框架、不新增应用平台。优先修改现有模型/路由/脚本和测试，不增加Manager/Service/Factory等抽象。只有独立真实数据生命周期才加小模型；沿用当前User，避免开发中更换AUTH_USER_MODEL。

- OTP复用LoginChallenge、AuthThrottle、LoginIdentity与现有验证流程；确需新增的“删除账号验证”必须明确purpose并绑定当前用户，登录码不得被通用验证端点误用于删除。
- Session复用Django服务端会话；仅增加用户可查询的会话元数据与撤销关联，不遍历解析所有用户Session来拼列表。不把原始session key暴露给客户端。
- 资料优先复用现有User名称字段；头像路径、推广偏好和注销状态以最小增量落库，不复制用户身份表。
- 官网匿名咨询不能强塞进当前PurchaseInquiry：该模型必有account/created_by/seats/邮箱，与访客表单不一致。保留既有采购询单和权限，新增最小咨询记录/处理历史，复用校验和限流工具。
- 销售后台首选Django自带admin的窄权限页面，不另建CRM。当前INSTALLED_APPS未启用admin，必须实施后再宣称有后台；启用admin需要完整权限、CSRF、登录和静态资源配置，不能公开内部财务模型。
- 用量现有my-usage主要表示席位/共享额度限制，不是完整本人任务流水；保留其能力，真实任务明细未来接执行记录。当前示例由只读展示数据生成，不新建模拟账务表。
- 账单/订单/流水直接复用现有接口；推广通知偏好与账务事件记录不同，不能关掉偏好就停止保存账务审计。

## 五、页面与接口实施合同

以下路径是建议合同，开发时先再次定位现有调用点，必要时调整路径并更新本表；不能据此判断已经存在。

| 能力 | 现有/拟补接口 | 权限和结果 |
| --- | --- | --- |
| 邮箱登录 | 现有GET auth/session、POST auth/challenges、POST auth/verify、POST auth/logout | 同源、CSRF/限流、purpose正确、注销账户不可登录 |
| 资料 | 拟GET/PATCH /api/account/profile | 本人；名称、avatar_url、只读email；不允许更新邮箱/角色 |
| 头像 | 拟POST/DELETE /api/account/avatar | 本人、CSRF；独立multipart合同，不接受任意远端URL |
| 会话列表 | 拟GET /api/account/sessions | 本人；不透明id、client、location、ip、created_at、is_current，分页 |
| 会话注销 | 拟POST /api/account/sessions/revoke | 本人；单个或other_sessions，保留当前；幂等，返回实际处理结果 |
| 通知偏好 | 拟GET/PATCH /api/account/preferences | 本人；product_updates布尔值，默认false，不修改必要通知 |
| 删除评估/确认 | 拟GET /api/account/deletion-eligibility；POST挑战及POST /api/account/delete | 本人；邮箱近期验证、目的/用户绑定；重查阻塞后事务执行 |
| 官网咨询 | 拟POST /api/consultations | 匿名可用但非无防护；四字段、限流、请求幂等键、返回receipt_id |
| 销售处理 | 拟受权Django admin页 | 专用销售权限；查看/负责人/状态/备注；无客户或财务管理员自动授权 |
| 用量 | 复用GET /api/billing/my-usage与将来的真实任务明细 | 当前用户/账户隔离；示例是独立只读前端源，真实失败不回退示例 |
| 我的账单 | 复用billing/account、subscriptions、orders、credits/transactions | 已有角色/账户保护；个人不跨户，企业汇总只对受权人员 |
| 免费体验 | 保留现有GET /api/trial | 当前未开放POST启动；按钮禁用不发送任务请求 |
| 短信 | 后续复用auth/challenges/verify | 服务端能力开关确认后才允许phone；不猜供应商成功结果 |

个人设置页面以已查看的Qoder布局为参考：侧栏“个人信息／用量明细／我的账单”；个人信息内包含资料、活跃会话、高级账号设置。复用Sage logo、导航、字体、蓝色按钮、淡底色和边框，不复制Qoder品牌或不需要的知识库/集成/发布等入口。退出下拉仍只“个人设置／退出登录”。

## 六、逐包开发TODO与验收

复选框按完整验收勾选，不把已确认决定当完成。当前工作包状态见下表，部分代码就绪但尚未覆盖全部验收项的包保留未勾选；外部验收另记。

| 工作包 | 本轮实际状态 | 剩余项 |
| --- | --- | --- |
| W00 | 既有变更经确认保留，固定依赖、隔离测试入口及配置记录已补；255文件明确暂存，无tmp/数据库/密钥 | 远端交付状态以最终SHA核验为准 |
| W01 | SMTP/SES共用OTP、能力门禁、可信代理IP已实现并本地测试 | 真实SES主体/域名/模板资格与送达验收 |
| W02 | 元数据、分页、真实撤销、跨户隔离；账务POST同事务撤销锁已通过真实PG回归 | 未知位置保留未知，不伪造城市 |
| W03 | 名称/私有头像、解码重编码、旧文件持久清理队列 | 存储写成功且数据库持续中断时可能残留未登记文件；未做孤儿存储盘点工具 |
| W04 | 匿名接收、幂等限流、受限销售后台、90天清理命令已实现 | 正式销售账号授权、每日调度/告警、备份恢复后清理操作验收 |
| W05 | 偏好默认关闭且持久化；删除条件检查并保持关闭 | 正式保留规则、删除验证码/停用清理/重新注册隔离均未实施 |
| W06 | 个人设置用量/账单入口、示例零收费隔离 | 同伴真实任务启动、完整执行合同联调仍待交付 |
| W07 | 英文三页和40正文、无JS完整文档、共同交互已实现 | 正式域名meta及法律文本；其余隐藏scenario目录翻译未全面整理 |
| W08 | 最终PG324项、迁移往返/恢复、静态、账户Chrome及真实HTTP测试通过；实现已提交，Git archive干净输入复建一致 | 完整七类页面200%验收；远端交付见最终SHA核验 |
| W09 | 官方SMS最小接入及8项隔离测试通过，默认关闭 | 真实签名/模板/国家范围批准及受控真实送达 |

### W00 基线与版本治理

- [ ] W00-01 核对现有未提交变更、源头/生成物/后端/测试归属；列明确提交清单，不git add全部工作区。
- [ ] W00-02 记录本地HEAD和远端main；保留当前开发分支，核对远端差异，不reset、不覆盖或强推。
- [ ] W00-03 固定Python与依赖安装方法；检查现有Django安全补丁，不自行扩大主版本升级。
- [ ] W00-04 建立独立PostgreSQL测试入口和HTTP/浏览器验收入口，禁止指向业务数据库。
- [ ] W00-05 明确环境配置项与缺失行为；配置文档只写名称/用途，不写凭证。
- [ ] W00-06 更新测试矩阵和开发记录；确认本期不接真实支付、不部署生产。

验收：每项差距有工作包，不跟踪密钥/真实库，现有设计与计费规则未被无关重构改变。

### W01 邮箱验证，最高优先级

- [ ] W01-01 核实SES认证主体、开通时间、地域、可用发送方式和发信域名/地址状态。
- [ ] W01-02 可用SMTP时复用Django现有邮件backend；若账户无SMTP权限，最小函数接官方SES API，仍复用同一OTP内核，不增加多供应商框架。
- [ ] W01-03 给登录、注册、失败、超时、重发、错误次数、过期及首次开户路径补测试；供应商接受请求不等于用户收件成功。
- [ ] W01-04 使会话capabilities反映实际配置；未配置503/准确提示，不向页面或日志输出验证码。
- [ ] W01-05 保留5分钟有效、5次错误、60秒重发的现有基线；验证码绑定浏览器和目的，一次消费。
- [ ] W01-06 支持首次验证注册/已有账户登录、同源返回原页/查询/锚点、双语；防枚举及账户重复创建。
- [ ] W01-07 配置可信代理来源与应用限流；拒绝任意外部转发头，不能让所有访客共用一个代理IP限额。
- [ ] W01-08 获授权后用受控测试邮箱验真实送达/失败，并记录脱敏证据；材料未就绪明确挂起此项，不挂起其余代码。

验收：隔离测试证明接口链路与事务；真实邮箱验收另证明实际收码→登录→原页。两种证据分别记录。

### W02 活跃会话与退出

- [ ] W02-01 增加最小会话元数据和用户关联：不透明id、客户端、可信IP、创建时间、撤销状态，与真实Django Session一致。
- [ ] W02-02 会话列表只取本人未过期/未撤销记录；标“当前”；历史记录不误列活跃，日期显示时区。
- [ ] W02-03 解析客户端但不伪造不存在的桌面App；粗略位置采用受许可本地数据优先，查不到显示未知，不发送访客IP到未批准服务。
- [ ] W02-04 实现单个撤销/批量other_sessions，服务端拒绝撤销他人id；当前会话始终保留。
- [ ] W02-05 撤销和敏感写入处理竞态，后续请求必须鉴权拒绝；只清表格或等待cookie过期不算注销成功。
- [ ] W02-06 保留退出POST后读取确认，失败显示未知；跨标签广播只触发重新读取，不充当身份事实。
- [ ] W02-07 返回前进/页面恢复清理旧资料，迟到响应不覆盖新会话；移动表格可读并支持键盘。
- [ ] W02-08 测两浏览器会话、跨户id、过期、重复撤销、批量保当前、注销后API401。

验收：注销其他设备后该设备真实受保护请求被拒绝；当前设备继续可用，不泄漏会话凭证。

### W03 个人资料与头像

- [ ] W03-01 个人信息读写名称、头像；邮箱完整值仅本人资料接口可见，公共会话保持脱敏；复制失败有反馈。
- [ ] W03-02 名称非空、去首尾空白、服务端长度限制并与UI一致；文字安全显示，不解析HTML，不改变计费账户名称。
- [ ] W03-03 名称保存后重新读取并更新导航；重读/刷新持久化，校验或网络失败不伪造成功。
- [ ] W03-04 开发JPG/PNG/WebP上传、方形裁剪预览和圆形展示；支持取消及移除、首字默认头像。
- [ ] W03-05 后端检查2 MB、真实格式、像素总量、动画帧、解码失败；重编码并去EXIF等元数据，拒绝SVG/动图/伪装文件。
- [ ] W03-06 为安全解码重编码核实图像库；确需Pillow时记录新增依赖理由，按包管理器更新清单，不手改lockfile。
- [ ] W03-07 上传使用独立multipart请求，代理总请求限制与2 MB文件上限协调；保留普通JSON小体积限制，不全局无限放宽。
- [ ] W03-08 存储使用现有Django存储接口与明确media配置，不与dist混存；随机文件名，不能执行；仅服务端批准URL可展示。
- [ ] W03-09 DB成功后清旧头像；存储失败不覆盖原记录，失败上传清临时文件；并发保存/删除不移除新头像。
- [ ] W03-10 覆盖头像替换/移除、超限、错误MIME、解码炸弹、路径穿越、越权、CSRF及实际刷新。

验收：资料真实落库，头像正确显示且旧文件生命周期受控；邮箱不存在修改入口/接口。

### W04 匿名咨询与销售处理

- [ ] W04-01 新建最小匿名咨询数据：四字段、创建时间、负责人、状态、完成时间、清除时间；保留原PurchaseInquiry不破坏采购链路。
- [ ] W04-02 明确手机号国际格式/校验策略：不以强制中国11位数限制出海访客；策略实施前记录，不擅自增加客户必填字段。
- [ ] W04-03 请求体/字段长度/邮箱语法/限流/CSRF与同源校验；幂等键处理超时重试，重复提交不重复建单。
- [ ] W04-04 返回实际持久化receipt_id，不返回公开可枚举的联系人查询接口；用户反馈“预约申请已提交”。
- [ ] W04-05 首页和共享弹窗接同一合同，标题“咨询和演示”、按钮“提交预约”；busy、错误、重试、关闭/焦点恢复一致。
- [ ] W04-06 接通后替换“不会发送或保存”的预览提示为真实用途/保留说明；接口未开仍准确提示，不能提前删除事实边界。
- [ ] W04-07 受权后台提供分页查看/负责人/三种状态/内部备注；记录操作者、时间、操作类型，不在审计抄联系人和问题全文。
- [ ] W04-08 配专用销售权限，普通用户/财务角色不能自动读咨询；后台账号由用户指定，禁止硬编码管理员密码。
- [ ] W04-09 完成状态事务写completed_at/purge_at；重开已清除记录不能恢复原文；未完成不套完成后90天规则。
- [ ] W04-10 增加清理命令：默认dry-run，明确apply，重复执行幂等；清联系人、问题、含PII备注、临时副本和相关可逆索引。
- [ ] W04-11 为授权提前删除提供确认、范围及审计；无关账务记录不受影响。
- [ ] W04-12 准备每日受控调度、失败告警与备份恢复后二次清理方案；不在当前任务创建生产定时器。
- [ ] W04-13 测匿名成功/429/畸形输入/数据库失败/重试、后台越权/并发编辑、89/90天边界、dry-run零写与重复清理。

验收：访客提交真实落库，销售可处理，失败不假成功；清理覆盖完整PII而非只清表单字段。

### W05 通知偏好与账号删除

- [ ] W05-01 推广偏好默认false，GET/PATCH持久化；刷新/重新登录保持，撤回同意可用。
- [ ] W05-02 发产品更新/使用技巧之前检查偏好，保存同意/撤回时间；不把修改开关自动变成营销群发。
- [ ] W05-03 OTP、必要安全/服务通知独立于推广开关；账务事件照常保存，不把“通知关闭”误成“账务不记账”。
- [ ] W05-04 删除前展示真实影响/阻塞；订阅有效、未结订单、企业唯一管理员阻止删除，状态未知也拒绝。
- [ ] W05-05 删除验证码限定purpose、当前用户/邮箱/浏览器、短时有效、一次性；发送也限流，不复用已消费登录码。
- [ ] W05-06 用户验证后明确最终确认；服务端同事务加锁重新检查条件，防评估后新增订单/改变管理员责任。
- [ ] W05-07 停用账号并撤销全部会话/挑战，清名称头像偏好和可删除个人资料；PROTECT关联账务不硬删。
- [ ] W05-08 区分登录标识、账务保留与匿名化映射；不得以保留User账务关联为由保留可继续登录的身份，也不得新注册自动继承旧账务。
- [ ] W05-09 必要账务/安全审计最小化保留及期限待正式规则确认；不自行发明法定年限；前台清晰说明保留项。
- [ ] W05-10 头像/异步清理失败显式记录，提供可重入清理；绝不在清理未完成时宣称全部数据已删除。
- [ ] W05-11 测验证码目的混用/过期/重放/CSRF、阻塞三类事实、并发变化、全设备失效、PII清理、保留账务和重新注册隔离。

验收：偏好真实保存；删除符合条件且全会话失效，清理与保留项均有证据；测试只操作隔离账户。

### W06 用量、账单和免费体验边界

- [ ] W06-01 个人设置侧栏加入用量明细/我的账单，当前页、刷新、返回前进和中英入口一致。
- [ ] W06-02 本人用量显示任务/场景、时间、状态、Credits；企业汇总复用已授权能力，普通成员不得查看其他成员/企业资金。
- [ ] W06-03 未接真实任务时显示清晰示例标识和只读示例，范围与统计均注明是示例；不POST、不改变余额、不生成账单/发票。
- [ ] W06-04 示例/真实来源显式隔离；后续接通默认真实，示例单独查看；真实接口失败显示错误/未知，不能兜底成模拟。
- [ ] W06-05 我的账单复用当前方案、订阅、订单、Credits流水；角色/账户隔离，付款能力关闭，无真实记录为空。
- [ ] W06-06 不把取消处理中显示已解约，不把订单/模拟数据当实收；缺少正式商品版本不填猜测金额。
- [ ] W06-07 两个免费体验场景保留介绍/示例，启动统一“即将开放”并禁用；不创建任务、不消耗资格。
- [ ] W06-08 保留已有资格/报告恢复内核；示例报告与真实报告标识分开，不伪造同伴任务结果。
- [ ] W06-09 给同伴整理现有trial输入/原任务/报告/完成消费合同与未来启动/状态需求，列SSRF/幂等/断线恢复联调点，不实现其执行器。
- [ ] W06-10 测示例零财务写、余额不变、角色/跨户隔离、真实读取失败不示例回退、试用点击零任务请求。

验收：用量有可看示例且不影响账务，账单真实空态，任务未开放的边界可直接核验。

### W07 双语与官网一致性

- [ ] W07-01 保留已确认首屏星空地球、AI团队插图/50人紧凑排版、企业框自然高度、文档传统章节，不重做设计方向。
- [ ] W07-02 同步英文team/enterprise/docs，40篇文档及脚本文案；移除英文旧页保留路径，构建使用统一内容/结构来源。
- [ ] W07-03 统一七页logo/居中导航/标题/字体/按钮/淡蓝配色、语言切换与账户菜单；AI团队/企业服务/价格标题规范保持一致。
- [ ] W07-04 登录、资料、会话、通知、删除、销售反馈、用量和账单全部中英，切语言保留同页/查询/锚点。
- [ ] W07-05 “下载 Sage”文案不改，当前点击无动作；语义暂不可用，不产生空下载或跳旧占位页。
- [ ] W07-06 复用文档正文搜索/目录/历史；补有效与失效文章地址明确表现、直接正文可读，不退概述掩盖失效。
- [ ] W07-07 页面title/description/分享信息/中英关联；正式域名提供后配置canonical，预览/账户noindex策略分开，不写localhost作正式URL。
- [ ] W07-08 数据收集用途、推广开关、删除保留说明与实际代码一致；正式法律文案需用户提供/审定，不把介绍文案当协议。
- [ ] W07-09 文档反馈新接收系统、安装包和录屏不在本期擅自增加；修已有失效入口，不承诺未实现能力。

验收：中文英文功能和边界一致；有效链接正确，旧版本不回流，未改用户保留的设计。

### W08 测试、迁移、提交与交付

- [ ] W08-01 源码改动只通过构建生成pages/index/dist，记录内容哈希；干净checkout验证构建，不手改生成物。
- [ ] W08-02 运行静态合同、JS语法、纯逻辑、后端集成和PostgreSQL并发测试；原测试不删不跳，新问题先红后绿。
- [ ] W08-03 新模型迁移往返/无漂移、样本数据保全；加字段优先兼容旧数据，回滚需导出新数据并保留停用/删除事实。
- [ ] W08-04 新API错误统一：401/403/400/429、413上传超限、超时/配置缺失可解释，响应不含凭证/验证码/PII日志。
- [ ] W08-05 可见浏览器测七类页面＋个人设置/用量/账单，320/768/1440px、中英、200%文字、键盘、Escape、焦点、减动态与对比度。
- [ ] W08-06 隔离HTTP测登录→资料→头像→会话撤销→偏好→用量/账单→退出；匿名咨询→销售处理→清理；账户删除独立隔离路径。
- [ ] W08-07 外部验收只用授权邮箱/号码，结果脱敏；标明fixture/本地HTTP/隔离PG/真实SES，不能混成生产验收。
- [ ] W08-08 复建手册、配置清单、清理调度说明、迁移/回滚与已知未就绪项随代码同步。
- [ ] W08-09 基于审阅清单暂存源码/迁移/测试/文档及项目约定生成物，排除tmp/库文件/凭证，提交开发分支。
- [ ] W08-10 推送前核远端分支/差异，不强推、不合并main；推送后验证远端SHA，给用户提交链接和测试摘要。
- [ ] W08-11 本期不执行腾讯云部署；域名到位后只更新待发布配置/材料，正式部署另获授权。

验收：代码可复建，全部本期安全功能有新鲜证据；交付表逐项标已实现/未外部验收，不靠“全部完成”掩盖云配置。

### W09 腾讯云短信，最后执行

- [ ] W09-01 邮箱/主版本验收后，再核短信认证主体、应用、地域范围、签名/验证码模板审核与额度。
- [ ] W09-02 在既有auth合同增加腾讯云SMS最小发送函数，复用挑战/限流/摘要存储/验证；无供应商框架或硬编码密钥。
- [ ] W09-03 手机号规范化与国内/国际支持范围由实际开通能力确认，UI和服务端一致，不默认为全世界送达。
- [ ] W09-04 超时/拒绝/未知发送结果不自动重发造成骚扰或费用，重复申请受控；严格错误次数/过期/重放。
- [ ] W09-05 明确手机首次登录与现有邮箱账户的关联安全：不能凭浏览器输入邮箱自动合并账户；绑定/合并未确认则不开放隐式合并。
- [ ] W09-06 材料未就绪phone_login=false，邮箱保持正常；代码隔离测试与真实授权号码送达分别验收。
- [ ] W09-07 短信追加测试/文档/开发分支提交，不因短信晚完成推翻已交付邮箱主版本。

验收：真实手机号验证仅在服务/政策就绪后开放；不能靠mock宣称真实短信可用。

## 七、数据、权限和回滚门禁

拟新增资料/会话/咨询/偏好/删除相关迁移，开发前再次评估最小schema。本期计划不操作数据库。

权限边界：本人只管理本人资料/会话；销售权限不等于计费owner；企业资金/用量汇总依现有受权规则。匿名咨询仅能提交，不能查询别人记录。审核/角色不能由前端字段决定。所有敏感写CSRF保护与服务端鉴权，缓存no-store；头像展示路径安全，业务PII不出现在静态分享包。

完成后90天清除是已批准咨询规则，未完成咨询的最长保留期、备份到期、账号删除后必要账务保留细则仍待正式政策，不自行扩大90天到全部数据。备份恢复不得复活已撤销会话或已清除PII，恢复后二次清理和停用事实需验证。业务删除不是普通DB硬删；保留的PROTECT关系不等于继续可登录。

代码回退只能回退兼容代码，不能把已删除/停用身份恢复活跃。新敏感数据迁移若需撤回，先保留可审计快照并受权限保护；仅空测试库迁移往返不算生产回滚验证。没有生产操作授权时只交付脚本/步骤，不执行。

## 八、测试与完成口径

每包记录：任务ID、源码差异、数据库迁移、运行命令、结果、截图/接口证据、外部依赖与未完成项。完成勾选必须有当前证据，决定已确认/代码存在/测试通过/真实送达/生产部署分别记录。

| 验证层 | 验证内容 | 不能证明 |
| --- | --- | --- |
| 静态/构建 | 模板、路由、50岗位、40文档、资源版本及双语完整 | 登录、撤销、咨询或真实任务成功 |
| 单元/fixture | 校验、状态、错误、示例隔离、供应商响应边界 | 实际送达/真实DB竞态 |
| 隔离PostgreSQL/HTTP | 权限、事务、幂等、并发、迁移、实际页面/API交互 | 正式服务或真实客户使用 |
| 授权SES/SMS测试 | 指定测试收件端真实收到并完成验证 | 全用户/全地域可用或正式部署 |
| 生产验收 | 腾讯云同源HTTPS、Host/CSRF、监控/备份等 | 本期未授权执行，不能提前勾选 |

现有可复用检查：python3 build.py --release；node tests/content-pages-audit.cjs；node --check对应变更脚本；python3 -m unittest discover -s tests -p test_billing_rules.py；git diff --check。完整后端回归按现有隔离PG入口扩展；浏览器测试先核工具/环境，不读真实账户/数据库或发送未授权消息。

## 九、外部依赖与待细化事项（不是重复询问已确认方向）

| 项目 | 尚缺材料/规则 | 是否阻塞本地代码 | 开放门禁 |
| --- | --- | --- | --- |
| 域名/腾讯云正式环境 | 用户提供域名、访问方式、DB/media/备份负责人 | 否 | 正式部署另行授权 |
| SES真实验证 | 认证主体、SMTP资格或API权限、验证域名/发信地址、凭证安全注入、授权测试邮箱 | 否；可测接入代码 | 未真实验收不能称可用 |
| 销售处理 | 首批授权用户/负责人名单 | 否；测试账户可验 | 未指定人员不开放公网后台 |
| 资料存储 | 正式头像存储/media域名与备份配置 | 否；隔离本地存储可测 | 公网URL与非可执行服务先验收 |
| 删除与保留 | 必要账务/会话IP保留期限、未完成咨询保留策略、隐私文案 | 需分项；不阻塞名称等功能 | 未确认的删除保留行为不猜测开放 |
| SES通知 | 必要通知事件与已验证发信能力 | 偏好保存不阻塞 | 不扩展未批准营销群发 |
| 同伴执行器 | 两场景接口、认证、报告/状态/错误/幂等合同 | 不阻塞本期代码 | 交付后单独联调再启用 |
| 价格与条款 | 正式商品/额度/条款内容 | 不阻塞只读UI | 不猜金额、不启用收费 |
| 腾讯云短信 | 签名/模板/地域/授权号码；与邮箱身份绑定规则 | 放最后 | 缺配置保持关闭 |

腾讯云SES官方指南明确：2026-03-02后新开通的个人认证账户不支持SMTP发信，可采用企业认证或API方式。因此“采用SES”已确认，但SMTP路径尚需资格核验，不能保证现有SMTP配置直接可用。[腾讯云SES SMTP指南](https://cloud.tencent.com/document/product/1288/65749)、[SES发送邮件API](https://cloud.tencent.com/document/api/1288/51034)。

头像上传需按Django的multipart/上传处理和用户上传内容安全规则实现，不能只信客户端Content-Type或前端2 MB判断。[Django 5.2文件上传](https://docs.djangoproject.com/en/5.2/topics/http/file-uploads/)。Session能力复用既有服务端机制。[Django 5.2 Session](https://docs.djangoproject.com/en/5.2/topics/http/sessions/)。短信真实开通需签名/模板资质。[腾讯云短信签名管理](https://cloud.tencent.com/document/product/382/37794)。

## 十、里程碑及交付清单

- M0：W00完成，已有改动清单/复建方法确认，无业务实现完成声明。
- M1：W01邮箱内核接入完成并本地通过；真实SES单独标送达待材料/已验收。
- M2：W02/W03/W05账户中心完成，含头像、真实会话撤销、推广偏好和受条件约束的删除。
- M3：W04匿名咨询→销售后台→90天清理完成，隔离端到端通过。
- M4：W06/W07示例用量/真实账单/体验禁用/中英40文档与官网收口完成。
- M5：W08本期回归、代码审阅、提交推送开发分支；提供SHA、PR/比较入口（如创建PR须另明确任务）、测试和未外部验收清单；不合main、不部署。
- M6：W09最后开发并追加提交；短信缺材料只交付代码/测试和阻塞清单，邮箱主版本不回退。
- 后续H01/H02：同伴场景准备好和正式环境获授权后另行联调/部署，不冒充本期已完成。

每个里程碑结束简短报告“实际改动／验证／未完成”。不以文件数量或主观百分比估算完成度。当前计划尚未进行工期估算：先核SES路径、头像库与现有测试运行基线，才能给有依据的工作量；不以确定日期承诺外部审核或同伴交付。

本期最终交付：同一开发分支的前后端源码、迁移、双语构建产物、自动化测试、账户/咨询/删除安全说明、配置/复建/回滚手册、同伴联调合同和未验收项清单。

## 全量商业上线范围与阶段1核对 · 2026-10-10

用户已确认完整商业上线七阶段计划，并授权本次仅追加现有记录、不修改既有代码。详细优先级、TODO、新鲜本地验证、腾讯云观察和更新后的部署/回退清单集中在`BILLING_DEVELOPMENT.md`末尾“全量商业上线计划与阶段1接续”；后续任务必须先读。本文frontmatter及旧“真实支付/录屏/执行器排除”仅描述原官网开发阶段，不是最终商业上线排除项；保留历史，不据其缩减已确认总目标。

当前阶段顺序：P0基线/安全 → P0完整认证/邮箱/受限部署 → P0真实支付/两个真实场景 → P1订阅/企业管理 → P1售后/财务/运营 → 最后接入手机号/上线素材 → 全站及生产最终验收。P1项目仍须上线前完成；顺序不是自动延期，所有未决业务规则逐项确认。域名、SES、商户/正式商品参数、执行器合同和实际处理负责人并行准备，不用外部条件缺失掩盖仍可开发的代码缺口。

阶段1本地核对和复建通过，现有分支大量变更未提交；同日已有382项隔离PG证据属于此前密码规则任务，本次没有重跑。独立注册、完整密码设置链、真实CAPTCHA、Google、手机密码及邀请码来源/关联尚有缺口，不能将认证剩余工作仅写作SES配置。模拟用量不代表真实任务消费，内部支付事实不代表真实收款。

腾讯云本轮只读实例详情核实上海五区、TencentOS Server 4、16核/64GiB及运行状态；绑定默认安全组IPv4入站`0.0.0.0/0 → ALL → 允许`，安全组层面尚未隔离。未核实主机防火墙/监听、其他关联资源、免密管理和回退通道；不能声称所有端口实际开放或正式站已上线。阶段1整体仍未完成，未改云配置、生产迁移、提交推送或部署。仅追加记录不等于批准任何安全敏感操作。
