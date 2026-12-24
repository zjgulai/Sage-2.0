# STORE-16 · `mine/fix/credits-min-30` 分支差异与财务安全评估报告

- 评估日期：2026-12-24
- 评估方式：纯只读 Git 对比（未合入、未 cherry-pick、未改动 `backend/**` 或 `contracts-pin.json`）
- 评估分支：`mine/fix/credits-min-30` @ `da872d7dfbd9561b3c832df2a040c5382dad543f`
- 当前主线：`fix/stage2-audit-20261223` @ `5510bf1962355931f2eb87e385c409870acabc8b`
- 分叉基点（merge-base）：`55031df6e84f878e002fcbe4718ad34c72f8c9fb`
- 关联审计项：STORE-16（P1 · ADOPT-W2-LEDGER · ST-Q5 Option A）

## 1. 结论摘要

1. **不建议整分支合并或盲目 cherry-pick**：分支只有 1 个提交，但基点落后当前主线 **62 个提交**（任务书中的“58 个提交前”为早期口径；本次实测 `git rev-list --left-right --count HEAD...mine/fix/credits-min-30` = `62 1`）。主线自基点以来累计变更 625 个文件（`+66,886 / -2,600`），且分支触及的 8 个文件中有 6 个已被主线大幅改写。
2. **业务规则本身成立，结论为 ADOPT-W2-LEDGER / ST-Q5 Option A（选择性采纳）**：分支正确地把“网页手动加购 Sage Credits 单次不低于 ¥30（3000 minor）”落在 `public_purchase` 路径，保留企业自动充值/内部报价豁免，无数据库迁移、无账本写入，财务爆炸半径小。
3. **采纳方式**：在 `backend/**` 所有权切片内，以当前主线为基线**重新实现**同一规则与错误码（详见第 6 节清单），移植并补齐测试；**不合并、也不直接应用 `da872d7` 补丁**。本切片（Slice D）严格只读，未修改任何后端代码。
4. 当前主线尚未包含 `BELOW_MINIMUM_PURCHASE` / `CREDITS_PURCHASE_MINIMUM` 符号；主线 `_sale_gate` 的公开购买校验与微信支付 Native/固定期限方案均在基点之后有演进，需按当前结构重做校验与回归。

## 2. 分支提交与差异统计

### 2.1 提交元数据

- Commit：`da872d7dfbd9561b3c832df2a040c5382dad543f`
- 主题：`feat(billing): 网页手动加购 Sage Credits 单次不低于 30 元`
- 作者/提交日期：LL，2026-12-16 12:02:55 +0800（CommitDate 16:42:28 +0800）
- 父提交/merge-base：`55031df6e84f878e002fcbe4718ad34c72f8c9fb`
- 是否已被主线包含：否（`git merge-base --is-ancestor mine/fix/credits-min-30 HEAD` 退出码 `1`）
- 提交说明要点：个人与企业手动加购（公开目录、报价、下单、发起支付）低于 30 元拒绝，错误码 `BELOW_MINIMUM_PURCHASE`（HTTP 422）；低价目录包不可报价；规则生效前已有的低价报价/未付款订单不可再支付；自动充值等内部报价不受限；计费页补中英文提示；测试手动加购包改为 30 元。

### 2.2 规模与偏离

| 指标 | 分支相对 merge-base | 主线相对 merge-base |
| --- | ---: | ---: |
| 领先提交数 | 1 | 62 |
| 变更文件数 | 8 | 625 |
| 行变更 | +95 / -16 | +66,886 / -2,600 |

分支逐文件变更（`git diff --numstat merge-base..mine/fix/credits-min-30`）：

| 文件 | 变更行 | base blob | branch blob | mainline HEAD blob | 主线是否已改写 |
| --- | ---: | --- | --- | --- | --- |
| `backend/alipay_term_tests.py` | +1/-1 | `7640a78` | `3822373` | `7640a78` | 否 |
| `backend/commerce/billing.py` | +13/-1 | `5a49b89` | `f5e5017` | `399ff66` | 是 |
| `backend/commerce/tests.py` | +55/-7 | `a7220b0` | `216fb13` | `cacc117` | 是 |
| `backend/payments.py` | +5/-3 | `22aee91` | `1cabd70` | `63f4e56` | 是 |
| `backend/tests.py` | +17/-2 | `214be56` | `c360953` | `214be56` | 否 |
| `backend/views.py` | +2/-0 | `0bbbaa8` | `e345531` | `7f5ad53` | 是 |
| `pages/billing.js` | +1/-1 | `299665d` | `d311c0b` | `279df9c` | 是（生成镜像） |
| `src/pages/billing.js` | +1/-1 | `299665d` | `d311c0b` | `279df9c` | 是（生成源） |

> 备注：`git diff merge-base..mine/fix/credits-min-30 | git apply --check -` 在本工作树退出码为 0（仅说明文本上下文可打补丁），**不等于语义/测试/财务路径安全**；分支仍不应直合。

## 3. 分支实现逐项拆解

### 3.1 统一门槛与错误码（`backend/commerce/billing.py`）

- 新增常量 `CREDITS_PURCHASE_MINIMUM_MINOR = 3000`（单位：分，即 ¥30.00）。
- 新增 `_credits_purchase_minimum(product)`：当 `product.unit_amount_minor < 3000` 时抛出 `ValueError('BELOW_MINIMUM_PURCHASE')`。
- 在 `_sale_gate(...)` 的 `if public_purchase:` 内的积分分支（`else: _credits_purchase_gate(account, now)` 之后）调用 `_credits_purchase_minimum(product)`。由于 `public_purchase` 仅在公开购买路径传入 `True`（`create_quote` 以 `terms_digest is not None` 判定），自动充值/内部报价（默认 `public_purchase=False`）不套用最低价。
- 在 `purchase_catalog(account)` 的 `product.kind == 'credits'` 分支调用 `_credits_purchase_minimum(product)`，使低价包在公开目录中 `quote_available=False`、`unavailable_reason='BELOW_MINIMUM_PURCHASE'`。
- 在 `purchase_quote_detail(account, quote_id)` 的异常白名单新增 `'BELOW_MINIMUM_PURCHASE'`，使规则生效前创建的低价报价返回 `can_order=False` 与原因，而不是把异常抛成 500/未处理错误。

### 3.2 HTTP 错误映射（`backend/payments.py`、`backend/views.py`）

- `backend/payments.py`：在 `_PAYMENT_ERROR_CODES` 加入 `BELOW_MINIMUM_PURCHASE`；`finish_payment` 与 `_finish_wechat_payment` 的捕获映射均把 `BELOW_MINIMUM_PURCHASE` 映射为 HTTP 422。
- `backend/views.py`：`value_error_response(request, code)` 增加 `BELOW_MINIMUM_PURCHASE` → HTTP 422，消息为 `'单次加购金额不能低于 30 元。'`。

### 3.3 前端与测试

- `src/pages/billing.js` 与生成镜像 `pages/billing.js`：`requestError` 增加 `BELOW_MINIMUM_PURCHASE` 中英文提示（“单次加购金额不能低于 30 元。” / “Each Credits purchase must be at least ¥30.”）。
- `backend/commerce/tests.py`：
  - `fixture_product(audience="personal", amount=731)` 保持默认 731，新增 `MANUAL_PACK = 3000`，并把公开手动加购相关夹具改为 `MANUAL_PACK`（避免旧手动流程误触新门槛）。
  - 新增 `cheap_pack(amount=2999)` 辅助；
  - 新增 4 个用例：个人手动加购最低 30 元（2999 拒、3000 可报价/下单）；企业手动加购最低 30 元；规则生效前创建的低价报价/订单在查报价、下单、`prepare_payment_attempt` 阶段均被拒；内部积分报价（如自动充值，`public=False`）不受最低价限制。
- `backend/tests.py`：夹具金额改为 `MANUAL_PACK`；新增 API 用例 `test_public_credits_quote_below_thirty_yuan_is_refused`：2999 分产品在 `/api/billing/purchase-catalog` 返回 `quote_available=False`/`BELOW_MINIMUM_PURCHASE`，`POST /api/billing/purchase-quotes` 返回 HTTP 422 且不落 `Quote`。
- `backend/alipay_term_tests.py`：固定期限测试的 500 分额度包改为 3000 分。

## 4. 主线自基点后的相关演进

主线在基点后对同一批文件有 9 次以上相关变更（节选）：`2f18bc2`（WeChat Pay Native 固定期限方案）、`a7ae9c0`（合入微信固定期限/关闭/退款）、`a5e0eab`（结算失败解冻 P0-2）、`0e49002`（站点外壳/Store 切换）、`b5670bf`、`9a3663c`、`0004106`、`8fc775b`、`b1cef0f`（Wave H1-Cloud 修复）等。当前主线关键语义（只读核验）：

- `backend/commerce/billing.py`：
  - `_sale_gate`（107–158 行）：`public_purchase` 内先分流 `product.kind == 'subscription'` 与 `else`（积分 `_credits_purchase_gate`，158 行）；尚未有最低价校验。
  - `create_quote`（200–209 行）：`public_purchase=terms_digest is not None`；手动公开购买与内部报价即由此区分。
  - `create_quote` 第 212 行：个人或 `kind == 'credits'` 强制 `seat_quantity == 1`，因此额度包金额即 `unit_amount_minor`，不会出现“单包 2999 分 × 多席绕开门槛”。
  - `purchase_catalog`（282–334 行）：逐个产品用 `_sale_gate(... public_purchase=True)` 探测可售渠道（315 行），故门槛校验会自然令低价包 `quote_available=False`。
  - `purchase_quote_detail`（337–371 行）：355–357 行以 `terms_document_digest` 决定 `public_purchase`；360–363 行仅放行现有 `CONFIG_INCOMPLETE`/`CREDITS_SUBSCRIPTION_REQUIRED`/`UNPAID_ORDER_EXISTS`，若不一并放行 `BELOW_MINIMUM_PURCHASE`，旧低价报价会抛异常。
  - `create_order`（374–409 行）：394–395 行再次 `_sale_gate(... public_purchase=bool(terms_document_digest))`，阻止旧低价报价下单。
  - `prepare_payment_attempt`（1773–1803 行）：1799–1801 行对 credits 且有 `terms_document_digest` 的订单以 `public_purchase=True` 重新校验。
  - `claim_payment_dispatch`（1806 行起）：1913–1915 行在派发前再次以 `public_purchase=credits 且 has terms_document_digest` 复核（这是支付末段的关键防线）。
- `backend/payments.py`：
  - `_alipay_configuration`（234–237 行）对订单调用 `_sale_gate` 时**未显式传 `public_purchase=True`**（默认 `False`），最低价拦截发生在后续 `claim_payment_dispatch`（会抛 `BELOW_MINIMUM_PURCHASE`，由 `finish_payment` 捕获映射）。
  - `_wechat_native_configuration`（360–388 行）对含 `terms_document_digest` 的 credits 订单以 `public_purchase=True` 调用 `_sale_gate`（381–385 行）。
  - `finish_payment`（280–305 行）与 `_finish_wechat_payment`（455–470 行）的异常状态映射当前仅含 `AUTH_REQUIRED`/`ACCOUNT_CHANGED`/`FORBIDDEN`/`NOT_FOUND`/`CONFIG_INCOMPLETE`/`CREDITS_SUBSCRIPTION_REQUIRED`，尚无 `BELOW_MINIMUM_PURCHASE`。
- `backend/commerce/subscriptions.py`：
  - `claim_automatic_topup`（1191–1246 行）第 1236 行调用 `_sale_gate(order.quote.product, account, now, ...)` 时不传 `public_purchase`（默认 `False`）；因此把最低价校验放在 `_sale_gate` 的 `public_purchase` 分支内，自动充值不会被误伤。
- `backend/views.py`：`value_error_response`（1084 行起）尚无 `BELOW_MINIMUM_PURCHASE` 分支。
- 前端：当前主线的 `src/pages/billing.js` 比分支基点多 24 行改动，`pages/billing.js` 为其生成镜像；只插入一行错误文案可保留主线其他改动，但不能用分支旧文件覆盖。

## 5. 财务安全评估

### 5.1 入口覆盖（分支方案）

| 入口/阶段 | 当前主线行为 | 分支规则落点 | 评估 |
| --- | --- | --- | --- |
| 公开目录 `/api/billing/purchase-catalog` | `_sale_gate(public_purchase=True)` 探测渠道 | `_sale_gate` 公开积分分支 + `purchase_catalog` 直接调用 | 低价包展示为不可报价，避免误导下单 |
| 创建公开报价 | `create_quote(terms_digest != None → public_purchase=True)` | `_sale_gate` 公开分支校验 3000 分 | 入口拦截，无法生成低价公开报价 |
| 内部/自动充值报价 | `create_quote(terms_digest=None → public_purchase=False)` | 不进入公开分支，`purchase_catalog` 手动入口不受理 | 保留自动充值豁免；需注意自动充值包若也出现在公开目录会被标不可报价，但内部调用不受限 |
| 查询旧报价 | `purchase_quote_detail` 重新 `_sale_gate`（按 `terms_document_digest`） | 异常白名单放行并返回 `can_order=False` + 原因 | 规则生效前旧报价软阻断，不抛 500 |
| 旧报价下单 | `create_order` 394–395 行重新 `_sale_gate` | 抛出 `BELOW_MINIMUM_PURCHASE`（views 映射 422） | 阻止旧低价报价继续下单 |
| 发起支付尝试 | `prepare_payment_attempt` 1799–1801 行重新 `_sale_gate(public_purchase=credits 且 has terms_digest)` | 抛出 `BELOW_MINIMUM_PURCHASE` | 阻止旧低价未付款订单发起支付 |
| 支付派发前复核 | `claim_payment_dispatch` 1913–1915 行再次 `_sale_gate(public_purchase=...)` | 抛出 `BELOW_MINIMUM_PURCHASE`；`payments.py` 映射 422 | 最后一道财务门禁，防止更早创建的 attempt 绕过 |
| 支付宝支付完成路径 | `finish_payment` 调 `_alipay_configuration`（默认 `public_purchase=False`）+ `claim_payment_dispatch` | `claim_payment_dispatch` 抛出，`finish_payment` catch 映射 422 | 理论上被 claim 门禁拦截并返回 422 |
| 微信支付完成路径 | `finish_payment` → `_finish_wechat_payment` → `_wechat_native_configuration`（`public_purchase=True`，`except ValueError: return None`） | 配置阶段异常被吞成 `None`，调用方先返回 503 `CHANNEL_UNAVAILABLE`；只有走到 `claim_payment_dispatch` 才会被 catch 映射 422 | **残余体验/语义缺口**：旧低价订单在微信完成路径可能得到 503 而非 422；重新实现时应显式识别并阻断（见 5.3） |
| 订阅/企业合同/自动充值 | 订阅走另一分支；自动充值 `public_purchase=False` | 仅积分公开购买分支触发 | 无误伤；但需回归企业订阅与自动充值用例 |
| 账本/退款/余额 | 未修改 | 分支无 DB 迁移、无账本写入、无退款路径改动 | 爆炸半径小，不引入账务一致性风险 |

### 5.2 数值与边界

- 门槛判定为严格小于 `3000` 分：2999 分（¥29.99）拒绝，3000 分（¥30.00）允许；与“单次不低于 30 元”一致。
- 币种由既有 `_sale_gate` 强制 `product.currency != "CNY"` 拒绝；金额类型校验（`type(...) is int`、`> 0`、前端安全整数上限）均在既有代码；不存在浮点误差。
- 手动积分购买 `seat_quantity` 仅允许 1（`create_quote` 212 行），故 `unit_amount_minor` 即单次实付金额，不存在按量/按席绕过。
- 未改动 `BILLING_*_ENABLED` 开关与 `contracts-pin.json`；规则只是新增校验，不会开闸任何收费功能。硬编码 3000 分为产品规则常量，后续若需配置化应走产品/计费契约评审，不应在本分支隐式加开关。

### 5.3 移植主线时的风险与待补测试

1. **微信支付完成路径的 422 语义**：主线 `_wechat_native_configuration` 在 `try/except ValueError` 中调用 `_sale_gate`，低价异常会变成 `None` → `CHANNEL_UNAVAILABLE` 503；分支的 `_finish_wechat_payment` catch 映射覆盖不到这一步。Option A 落地时应明确：要么在配置探测阶段区分 `BELOW_MINIMUM_PURCHASE` 并保留原因返回 422，要么在 `finish_payment` 启动前先校验订单金额门槛；并补“旧低价订单在支付宝/微信 finish 路径均被拒绝且不向渠道发起支付”测试。
2. **支付宝 finish 路径**：`_alipay_configuration` 以默认 `public_purchase=False` 调 `_sale_gate`，实际依赖 `claim_payment_dispatch`（open transaction 前）抛错；应补测试确认旧低价订单在 `prepare_payment_attempt` 已被拦，以及已存在 attempt 时 `claim_payment_dispatch`/`finish_payment` 不会发起外部请求并返回 422。
3. **生成镜像同步**：`pages/billing.js` 由 `src/pages/billing.js` 拷贝生成；主线已改两者（+24 行），移植时应改 `src/pages/billing.js` 后执行构建脚本同步，禁止拿分支旧 `pages/billing.js` 覆盖。当前主线 `src/pages/billing.js` 与 `pages/billing.js` blob 同为 `279df9c`，保持二者一致即可。
4. **测试夹具冲突**：主线 `backend/commerce/tests.py` blob 为 `cacc117`（分支基于 `a7220b0`），若直接套用分支测试补丁可能丢失主线新增用例；应只移植语义断言，重新确认 `fixture_product` 默认 731 对其他低价/异常用例的影响（分支用 `MANUAL_PACK=3000` 隔离手动公开流程，属合理做法）。
5. **`purchase_quote_detail` 白名单**：主线 360–363 行异常白名单必须加入 `BELOW_MINIMUM_PURCHASE`，否则旧低价报价查看接口会 500/未映射错误；`backend/views.py` 的 `value_error_response` 需同步加 422 文案。
6. **回归范围**：移植后至少跑 `backend.commerce` 计费测试、支付宝固定期限测试、账户 API 测试、微信 Native 支付/固定期限测试，以及前端 `tests/billing-audit.cjs` 相关静态断言（若适用），确认无既有手动加购流程回归。

## 6. Option A 采纳清单（交 backend 所有权切片执行）

> 本切片只读，以下为建议修改点，供后续 `backend/**` 切片实施，不在本切片落地。

1. `backend/commerce/billing.py`：新增 `CREDITS_PURCHASE_MINIMUM_MINOR = 3000` 与 `_credits_purchase_minimum(product)`；在 `_sale_gate` 的 `public_purchase` 积分分支、`purchase_catalog` 积分分支调用；在 `purchase_quote_detail` 的异常白名单加入 `BELOW_MINIMUM_PURCHASE`。
2. `backend/payments.py`：`_PAYMENT_ERROR_CODES` 加入 `BELOW_MINIMUM_PURCHASE`；`finish_payment` 与 `_finish_wechat_payment` 的 ValueError 状态映射加入 `BELOW_MINIMUM_PURCHASE: 422`，并处理 5.3 第 1 条微信配置阶段的错误透传。
3. `backend/views.py`：`value_error_response` 加入 `BELOW_MINIMUM_PURCHASE` → 422，消息 `'单次加购金额不能低于 30 元。'`。
4. `src/pages/billing.js`：`requestError` 增加中英文提示；经构建/同步生成等价 `pages/billing.js`。
5. 测试：移植 4 个业务测试 + 1 个 API 测试，并新增支付宝/微信 finish 路径旧低价订单防支付测试、自动充值豁免回归；不改动计费开关默认值（保持 False）与 `contracts-pin.json`。
6. 严格禁止：直接 merge `mine/fix/credits-min-30`、直接 `git cherry-pick da872d7`、用分支旧文件覆盖当前主线 `pages/billing.js` 或 `payments.py`。

## 7. 只读核验命令记录

```text
git show --stat --format=fuller mine/fix/credits-min-30
# commit da872d7dfbd9561b3c832df2a040c5382dad543f; 8 files changed, 95 insertions(+), 16 deletions(-)

git merge-base HEAD mine/fix/credits-min-30
# 55031df6e84f878e002fcbe4718ad34c72f8c9fb

git rev-list --left-right --count HEAD...mine/fix/credits-min-30
# 62	1

git diff --shortstat 55031df6e84f878e002fcbe4718ad34c72f8c9fb..mine/fix/credits-min-30
#  8 files changed, 95 insertions(+), 16 deletions(-)

git diff --shortstat 55031df6e84f878e002fcbe4718ad34c72f8c9fb..HEAD
#  625 files changed, 66886 insertions(+), 2600 deletions(-)

git merge-base --is-ancestor mine/fix/credits-min-30 HEAD
# exit 1

git diff 55031df6e84f878e002fcbe4718ad34c72f8c9fb..mine/fix/credits-min-30 | git apply --check -
# exit 0（仅文本上下文可应用，不代表可安全合入）

git show mine/fix/credits-min-30 -- backend/commerce/billing.py backend/payments.py backend/views.py backend/commerce/tests.py backend/tests.py backend/alipay_term_tests.py src/pages/billing.js pages/billing.js
# 逐 hunk 核验见第 3 节
```
