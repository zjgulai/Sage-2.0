# G4/G5/G6 生产门禁实测与待办 · 初版 2026-12-08，实况见第 12～13 节（2026-12-11）

- 基线：Sage-2.0 `feat/logto-connectors-g3` @ `c14c0c2`（含本次未提交的显示名修复，8 个提交未进 `main`）
- 契约：Sage 仓 `docs/specs/2026-11-25-account-identity-contract.md` §11；决策 `ADR-0541` D9
- 本文只记录**实际命令输出**与**未闭合门禁**。未运行的项标「未运行」，不得当作通过。
- **状态更新（2026-12-11）**：第 1～11 节是 2026-12-08 的实测，已被后续执行部分覆盖，据本文下判断前先读第 12 节；**登录相关的结论以第 13 节为准——A4 已实跑且未闭合：生产 OIDC 起流曾 503、当晚已修为 201，但真实登录留痕仍未跑，且漂移未结构性消除**。基线 `c14c0c2` 现为 `main` 的祖先，「8 个提交未进 `main`」已过期；两者间隔的具体提交数随 `main` 推进而变（写下的当时值同样会腐烂），需要时用 `git rev-list --count c14c0c2..main` 现算。

## 1. 线上只读实测（2026-12-08，本机 curl）

| 探针 | `auth.staging.sagegogo.com` | `auth.sagegogo.com` |
| --- | --- | --- |
| discovery 可达 | 200 | 200 |
| `issuer` | `https://auth.staging.sagegogo.com/oidc` | `https://auth.sagegogo.com/oidc` |
| `/oidc/jwks` key 数 | 1 | 1 |
| `/console` 公网 | 404 | 404 |
| 根路径 | 302 → `/unknown-session` | 302 → `/unknown-session` |
| `/api/status` | 未运行 | 204 |

官网能力位（`GET /api/auth/session` → `capabilities`）：

| 站点 | `oidc_login` | `legacy_login` | 注册类 | `registration_terms_version` |
| --- | --- | --- | --- | --- |
| `staging.sagegogo.com`（staging，原名 voc） | true | false | 全 false | null |
| `www.sagegogo.com` / 顶点域（生产） | true | **true** | 全 false | null |

**勘误**：`drafts/restricted-deploy/README.md` 记载「生产官网/App 未切换」与实测不符——生产官网已启用统一登录（OIDC），旧密码登录同时保留，属双轨窗口；生产登录页 `/pages/auth.html` 与 `/pages/auth-oidc.js` 均已发布。生产 App 未切换：未运行验证。

**更正（2026-12-11 只读实测，双环境）**：上面这段勘误本身又过期了一部分。生产 `GET /api/auth/session` 现为 `oidc_login=true` 且 **`legacy_login=false`**——`SAGE_AUTH_LEGACY_LOGIN_ENABLED=0` 已在 2026-12-09 的 STEP-3 落地（ticket 0542 执行备注），所以「旧密码登录同时保留」的双轨窗口在生产侧**已经收口**，上表 `www.sagegogo.com` 那行的 `legacy_login=true` 作废；staging 侧同为 `false`，与上表一致。`/api/status` 两侧实测均 204，上表 staging 那格的「未运行」作废。

> **该 204 的出处需限定**（2026-12-11 复核）：这是 **IdP 自身**的状态端点 `https://auth.sagegogo.com/api/status` → 204，不是 Sage 站点的 `/api/status`。后者在应用层没有路由，从宿主探测任意未登记 `/api/*` 都会先被宿主 nginx 以 `401`（`Server: nginx/1.26.3`）挡下，属边缘规则而非应用故障——别把这两个端点读成同一个。

由此产生一条新的风险，此前不存在：**生产已无密码回退路径，而统一登录至今没有做过一次真实端到端验收**（写下这句时 A4 仍待授权，随后已实跑并在同晚修复起流，见第 13 节）。两者叠加意味着 OIDC 若在生产的真实用户态下失效，没有降级可用。第 11 节「G7 前保留旧登录入口」指的是代码与数据保留，不等于线上可用——别把两者读混。

> **该风险已在 2026-12-11 成为事实**：A4 实跑未通过，生产 OIDC 起流即 503，详见第 13 节。上面这句「若失效则无降级」当时应读作「已失效且无降级」。
>
> **2026-12-11 23:56（CST）已修：起流恢复**。经授权在生产窗口内把 app 容器叠上 `compose.egress.yaml`，`oidc/start` 由 503 变 **201 + `authorization_url`**，授权端点 303 正常跳登录页（第 13.6 节）。但**「无降级」这半句仍然成立**：`SAGE_AUTH_LEGACY_LOGIN_ENABLED` 仍是 `0`，且根因里的配置漂移**没有结构性消除**——下一次只带 `compose.yaml` 的 `up` 会把出网配置再抹掉（第 13.7 节）。A4 的真实登录留痕因缺验收口令仍未闭合。

## 2. 后端测试实测与基线对照

同一环境（`SAGE_ENV=test`、SQLite 隔离设置、无网络、无生产凭据）跑 `backend/*_tests.py` 全部 24 个模块：

```text
Ran 652 tests in 56.600s
FAILED (failures=18, skipped=51)
```

按原因分类：

| 类别 | 数量 | 判定 |
| --- | --- | --- |
| 缺 `PLAYWRIGHT_MODULE`／浏览器模块目录 | 11 | 环境门禁。`main` 基线同样 11 项全失败，非本分支引入 |
| `invitation_tests` 4 项、`sms_tests` 3 项返回 503 `LEGACY_AUTH_DISABLED` | 7 | **真实回归，已闭合**（见 3A）。本分支修复前：`Ran 44 tests ... FAILED (failures=7, skipped=3)`；`main`（`11e8d3f`）同环境同两模块：`OK (skipped=3)`——说明由本分支引入。收窄开关后复跑恢复 `Ran 66 tests ... OK (skipped=3)`（含新增边界断言） |
| 显示名兜底新增断言 | +2 项 | 修复前 Red（`'' != 'logto-uname'`、`'' != 'logto-pref'`），修复后 Green；`backend/oidc_rp_tests.py` |

## 3. 阻塞生产切换的项（A 已闭合，B/C 未闭合）

### A. 旧登录开关的范围过宽（P0，已裁决并落地 2026-12-08）

原实现把 18 条路径一起纳入 `LEGACY_LOGIN_PATHS`（`backend/views.py`），`AUTH_LEGACY_LOGIN_ENABLED=0` 时统一 503。除登录入口外还连带关掉了找回密码、账号注销、邀请校验、改密挑战——与契约 §11 的 G6 判据（账号删除端到端通过）直接冲突，也正是上面那 7 个失败测试的成因。

**裁决（用户 2026-12-08）**：开关只关 `password-login`、`register/*`、`captcha`、`resend`。已落地为五项集合，其余 13 条路径脱离开关。

新增两条锚定边界的测试（`backend/oidc_rp_tests.py::OidcLegacySwitchTests`），不是放宽判据而是把裁决写死：

- `test_switch_closes_sign_in_entries_only`：五项逐条必须 503 + `LEGACY_AUTH_DISABLED`。
- `test_account_maintenance_stays_reachable_when_switch_is_off`：`cancel`、`recovery/start|verify|complete`、`invitation-check`、`challenges`、`verify`、`google/start` 逐条必须**不是** 503。全部用 POST 发，避开「方法不匹配先 405、根本没走到开关」的假绿。

全量：`SAGE_ENV=test manage.py test backend --pattern "*_tests.py"` → `Ran 942 tests ... FAILED (failures=11, skipped=79)`，11 项全在 `browser_tests`／`website_browser_tests`，与 `main` 基线同集合（缺浏览器模块），无回归。

**遗留一处需你确认**：按这条裁决，`auth/google/*` 那 8 条不再受开关约束，也就是留着一条不经统一 IdP 的登录路。生产与 staging 都没启用 Google 登录，所以今天无实害；但如果这个开关的语义是「关掉所有非统一 IdP 的登录」，Google 应该并进来，或单开一个 `AUTH_LEGACY_GOOGLE_ENABLED`。当前代码按你的字面裁决执行，未擅自加集合。

### B. 登录意图可静默建档且不记条款（P0，待裁决，附建议）

现状三条串起来就是一条通路：

- `backend/oidc_rp.py:236`：只有 `intent='register'` 要求条款版本，`intent='login'` 不要求。
- `backend/identity_link.py:107`（`_record_agreement`）：`version` 为空直接 `return None`，不落 `AccountProfile.agreement_version`。
- `pages/auth-oidc.js:66`：前端只在 `mode === 'register'` 时才带 `agreement_acceptance`。
- 生产 `registration_terms_version` 实测 null、注册能力位全 false → 新主体只能走 login。

结果：IdP 上任一新 subject 走「登录」就能拿到 Django 账号 + 个人 `BillingAccount`，且没有任何条款同意记录，违反契约 §8「条款同意版本与时间由 Django 记录」。

**建议：把条款检查从 `intent` 挪到「建档」这个真实事件上（选项 A）。** `intent` 只是 UI 措辞，法律事件是「第一次为该主体创建账号」。做法：`_provision_user` 在 `agreement_version` 为空时抛 `terms-required`，callback 映射成 422 并用既有的 `_flow_error` 跳回登录页；既有主体（含历史密码账号的关联）不受影响，不要求重新同意。前端配套改一处：**登录与注册都采集勾选并一律上送**，由服务端决定要不要用它——服务端不能告诉前端「这个主体是新的」，那等于泄露账号存在性。

代价要讲清楚：这条上线后，只要 `SAGE_AUTH_REGISTRATION_TERMS_READY` 不是 1、版本没定稿，**新客注册事实上关闭**（老用户登录不受影响）。在条款文本定稿前这多半正是你要的状态，但它得是一次有意识的决定，而不是测试红的。

另外两个选项：B「允许建档但落 `pending_terms` 状态、不建商务账户」——不阻断浏览，代价是多一个状态要覆盖 G6 注销与数据保留，而且「用了服务未同意条款」的窗口仍在；C「login 也一律要求条款」——改动最小，但老用户每次冷启动登录都要点一次，且无法区分首次。都不如 A 干净。

不建议现在做的：条款版本升级（v1→v2）时要求重签。`_record_agreement` 已具备覆盖能力，但触发点属于 G7 之后的事。

### C. 生产 IdP 侧证据缺失（P0，运维动作）

- 生产 IdP 连接器：**未做管理台回读**，但已通过备份恢复演练回读 `connectors` 行数与内容指纹；配置项是否可用（真实发信/发短信）仍未验证。
- 备份与 `SECRET_VAULT_KEK` 恢复演练：**已完成并通过**，见第 5 节。D9 的这条硬门禁不再是「无记录」。注意演练暴露了门禁措辞本身的问题：KEK 目前不参与任何凭据保护。
- G5 六项（App 登录／刷新／登出撤销／token 过期／audience 错／issuer 错）：仅在 staging tenant 验过 scope 签发与撤销，生产 native client、`https://api.sagegogo.com` audience 未建。

改名后重跑 staging 端到端的前置约束（2026-12-08 只读实测，`sage-logto-staging-logto-db-1`）：staging tenant 的 `connectors` 只有 **1 条 `simple-mail-transfer-protocol`（SES，config 2268 字符）没有任何 SMS 连接器**；`users` 2 行，`primary_email`／`primary_phone` 全为空。所以 staging 侧目前**只能走邮箱验证码**，要按手机号跑就得先给 staging 加 `http-sms` 连接器（一次写入）。web client `qm3ykssujwpv0jvt14abv` 的回调已随改名更新：`webUri=https://staging.sagegogo.com`、`redirectUris=[…/api/auth/oidc/callback]`、`postLogoutRedirectUris=[https://staging.sagegogo.com/]`（读自 `oidc_client_metadata`，secret 字段未取）。生产 tenant 对比：`users=4`、其中 `primary_phone` 非空 3 行、`with_email=0`——生产只跑通了手机号这条路。
- G3 短信：**配置已就绪**（更正 2026-12-08 的旧说法）。生产侧 `http-sms` 连接器实例 `rp1bjjwstqb1` 带 `authorization`，主机 webhook 容器 env 有 SDKAppID、签名与四个模板号。仍未验证的是「生产真的发出过一条验证码」——修复日志那轮只做了空体探测（`200 skipped`），不触碰腾讯云。
- G3 短信（staging 侧）：**2026-12-08 已补齐**，见第 9 节。staging tenant 此前只有 SES，现插入 `http-sms` 实例 `f096dd98c0ea9` 并开启 phone 登录方式；另起了独立的 staging webhook 容器，401 网关在此首次实测通过。仍未验证的还是「真的发出过一条验证码」。

## 4. 待执行验收单（命令，尚无输出即未运行）

管理台一律经 SSH 隧道，公网不开 3202：

```bash
ssh -L 3202:127.0.0.1:3202 <user>@<prod-host>
```

生产 IdP 只读回读（在隧道内或主机上执行，输出脱敏）：

```bash
curl -fsS https://auth.sagegogo.com/oidc/.well-known/openid-configuration | jq -r .issuer
curl -fsS https://auth.sagegogo.com/oidc/jwks | jq '.keys | length'
ss -ltnp | grep -E ':(3201|3202)\b'      # 必须仅 127.0.0.1
docker logs sage-logto-production-logto-1 2>&1 | grep -ciE 'secret|password|token'
```

G4 四路径（在 `staging.sagegogo.com` + staging tenant，逐条留真实输出）：新用户建档、存量已验证邮箱关联、歧义（同邮箱两账号）、未验证邮箱不关联；每条记录 HTTP 码、`ExternalIdentity` 计数、`AuditEvent.action`。

G5 六项（冻结 App 指向 staging issuer）：登录、刷新、登出撤销、token 过期、错误 audience、错误 issuer。

G6 备份与恢复演练：**已执行，见第 5 节**。原计划的命令形态有问题——`pg_dump -U logto -d logto | gzip` 单文件不够用，详见下节测量。

```bash
# 实际落地（主机 /root/logto-prod-backup.sh，仓库 drafts/restricted-deploy/logto-prod-backup.sh）
/root/logto-prod-backup.sh                       # dump + globals + KEK，写入两个不同目录并回读校验
# 实际落地（主机 /root/logto-prod-restore-drill.sh）
/root/logto-prod-restore-drill.sh                # scratch 集群 + 仅用备份 env 启动 Logto + 指纹比对
# 实际落地（2026-12-08 追加，见第 6 节）
/root/logto-prod-backup-verify.sh                # 监控监控者：新鲜度/可解析/校验和/密钥分离/权限
/root/logto-prod-offhost.sh                      # 加密出主机的准备步骤，缺桶时 exit 2
```

仍需操作者提供才能闭合的只剩一条（第 6.3 节）：一个异地桶 + 只写子账号密钥 + 允许装哪个通道。填好 `/root/logto-prod-offhost.conf` 当晚 06:20 自动开始上传，无需再改 crontab。

## 5. G6 生产备份与恢复演练实测（2026-12-08，DRILL PASSED）

三条测量结论，全部推翻原先写在门禁里的假设：

1. **`pg_dump` 不足以恢复 Logto。** Logto 1.46 每个 tenant 用独立 PostgreSQL 角色运行（`logto_tenant_logto` 为 NOLOGIN 组、`_admin`、`_default` 才是应用实际连接的账号）。`pg_dump` 不含角色定义，只恢复 dump 的库启动后所有路由 500：`password authentication failed for user "logto_tenant_logto_default"`。必须另外产出 `pg_dumpall --globals-only`。
2. **`--no-privileges` / `--no-owner` 会把 tenant 库变成不可用。** 早期草稿用这两个参数，导入后 `permission denied for table logto_configs`（`aclcheck_error`）。改成 `pg_dump -Fc` + `pg_restore -U logto --exit-on-error` 后 GRANT 原样保留。另外 `GRANTED BY` 子句在 PG16 会被拒（`The grantor must have the ADMIN option on role "logto_tenant_logto"`），需在导入前剥掉，剥的时候必须连分号一起替换，否则留下语法错误。
3. **`SECRET_VAULT_KEK` 当前不保护任何东西。** 全 tenant 扫描 `encryptedDek` 信封计数为 **0**；连接器凭据以明文 JSON 存在 `connectors.config`（SES 的 `auth` 82 字符、SMS webhook 的 `authorization` 39 字符）。结论：**备份文件本身就是凭据库**。门禁原句「缺 KEK 时连接器 secret 不可恢复」描述的是一个还不存在的机制。因此备份的去向必须先加密，`/root/backup` 原先把 env 与 dump 放同一目录等于没有隔离，现已拆成 `DEST` 与 `KEK_DEST` 两个目录（脚本在两者相等时直接拒绝运行）。

实测输出（`/root/backup/logto-prod/drill-20261208T040308Z.log`）：

```text
kek copy ok length=44 sha256[:16]=5855a1124f117f0d (live matches backup)
roles restored logto_roles=4 role_memberships=2 (prod baseline: 2)
pg_restore completed without errors (owners and grants preserved)
tenant role can read logto_configs / applications / users / connectors
parity ok users rows=4 fingerprint=998b76f398f81bc6
parity ok applications rows=6 / connectors rows=2 / oidc_model_instances rows=114
parity ok passcodes rows=13 / resources rows=6 / scopes rows=13
kek NOT EXERCISED: 0 envelope-encrypted values in the whole tenant
credential exposure: connectors with plaintext credential keys = 2 (the dump IS the credential store)
scratch logto started using only the backed-up env file (DB_URL unmodified)
endpoint ok :3001/sign-in -> 302 (redirect to public ENDPOINT, not followed)
DRILL PASSED
```

恢复方式上没有 hack：scratch 集群用 `--network-alias logto-db` 顶替原 DSN 主机名，Logto 只吃备份出来的 env 文件，`DB_URL` 未改写——证明「只靠备份集」即可起一个可用的 IdP。内容一致性用整表指纹（`md5(string_agg(t::text ...))`）而非行数比对。演练全程在 `--internal` 网络上，出不了主机。

仍未覆盖：真实登录一次（需要发验证码，属生产写入，未授权）；异地副本（见第 6.3 节：加密包已能产出并通过解密回读，**目标桶未定，尚未出主机**）。原第 4 节写的「cron 定时未装」已过期，见第 6.1 节。

## 6. 备份常态化：cron、监控监控者、异地加密副本（2026-12-08 已落地）

### 6.1 定时任务 `/etc/cron.d/sage-logto-backup`（0644）

三条，与既有 `sage-prod`（03:30 应用库）错峰；摘要进 `/var/log/sage-cron.log`（沿用既有 `RUN`/`ALERT` 格式），明细进 `/var/log/sage-logto-backup.log`，失败另写 `/var/log/sage-cron-alerts.log`：

| 时间 | 动作 | 失败处理 |
| --- | --- | --- |
| 03:40 | `/root/logto-prod-backup.sh` dump + globals + 密钥副本（分目录） | 非零 → ALERT |
| 05:55 | `/root/logto-prod-backup-verify.sh` 监控监控者 | 非零 → ALERT（自带每条明细） |
| 06:20 | `/root/logto-prod-offhost.sh` 加密出主机 | 有 conf 才执行；无 conf 只写 `skipped` 摘要，不告警 |

用 `date -Is` 而不是 `date +...%...`：crontab 里 `%` 是换行符。三个日志文件预先以 0600 建立，否则 cron 首次写入会按默认 umask 创建成 0644。cron 装载能力本轮已用一次性探针验证（15:11 落盘）。

### 6.2 监控监控者 `logto-prod-backup-verify.sh`

生产租户从 11-26 起没人备份而无人察觉，根因就是没人读退出码。这个脚本用五个独立角度判断「备份集是否真的可用」，任何一条失败都追加一条 ALERT：新鲜度（<26h）、`pg_restore --list` 能否解析且 `applications/connectors/users` 三表都有数据、`SHA256SUMS` 校验和是否与字节一致、密钥材料是否仍在独立目录（含 globals/env/db_pass 三类文件名扫描）、以及 `find -perm /077` 是否出现组/全局可读文件。

红测证据（故意破坏备份集）：一次跑出 **13 条正确检测**、`red_test_rc=1`、告警文件 `-rw-------`。本轮另补两条异地门禁，用 `touch -d 2026-11-30` 与移走 bundle 两种方式验证：

```text
FAIL: shipping is configured but no encrypted bundle exists in /root/backup/logto-prod
verify FAILED - 1 problem(s) → redA_rc=1
FAIL: encrypted bundle is 207h old: .../logto-20261208T035248Z.offhost.tar.gz.gpg
verify FAILED - 1 problem(s) → redB_rc=1
verify ok dump=logto-20261208T072629Z.dump ... dump_age_h=0 data_tables=79 → green_rc=0
```

异地检查只在 `/root/logto-prod-offhost.conf` 存在（非空）时生效——目标未定之前告警只会淹没真信号。注意 `-s`（非空）而不是 `-e`：空文件测试曾让红测假绿，已用带内容的占位文件复测。

顺带清掉一处真实问题：`/root/backup` 下历史产物有 6 个 0644（nginx 包、staging 库 dump、改名前的 vhost 备份等），已全部 `chmod 600`，复查 `find -perm /077` 计数 0。

### 6.3 异地加密副本 `logto-prod-offhost.sh`——**已就绪，缺一个桶**

顺序是：dump + globals + env + db_pass 收进临时目录 → `tar` → `gpg --symmetric --cipher-algo AES256`（口令文件在 `/root/backup-kek/logto-prod/offhost.pass`，0600，`openssl rand -base64 32` 生成，全程未回显）→ **在本机解密并回读**（`pg_restore --list` + 必须含 `TABLE DATA public connectors`）→ 记 `SHA256SUMS-OFFHOST` → 才谈上传。实测：

```text
2026-12-08T15:26:30+08:00 logto-offhost roundtrip ok bundle_bytes=105520 dump_bytes=434774
2026-12-08T15:26:30+08:00 logto-offhost ENCRYPTED BUT NOT SHIPPED - set COSCMD=1, RCLONE=1 or OFFHOST_URL
offhost_rc=2
```

密文头核对：`symkey enc packet: version 4, cipher 9, aead 0, s2k 3, hash 8 / count 65011712 (255)` —— cipher 9 = AES256，s2k 3 = 迭代加盐（约 6500 万次），口令不在 argv 也不在日志。解密后成员列表确认四个部件齐全（dump 434774 / globals 769 / env 475 / db_pass 49 字节）；对密文 `grep "CREATE ROLE logto"` 命中 0。

上传通道做成可插拔而**没有替你装任何软件**，因为主机现状是 `coscmd=none coscli=none rclone=none s3cmd=none aws=none`、`pip3=none`（`python3` 有），而 COS 域名出网正常（匿名访问 `cos.ap-guangzhou.myqcloud.com` 返回 403=可达），`/root` 剩余 463G。三个通道任选其一，配置写在 `/root/logto-prod-offhost.conf`（0600，只放开关与桶名前缀，厂商密钥交给工具自己的 0600 配置）：

| 通道 | conf 里写 | 需要装 | 备注 |
| --- | --- | --- | --- |
| `COSCMD=1` | `COS_BUCKET`、`COS_REGION` | `pip3 install coscmd`（要先装 pip） | 官方 SDK CLI，`coscmd config` 存密钥 |
| `RCLONE=1` | `RCLONE_REMOTE` | rclone 单文件静态二进制 | 走 COS 的 S3 兼容端点，通用性最好 |
| `OFFHOST_URL` | `OFFHOST_URL`、`OFFHOST_TOKEN_FILE` | 无（用系统 curl） | 适合自建对象存储/WebDAV 网关；token 从文件读进 header，不进 argv |

我**没有**手写 COS v5 签名（`q-sign-algorithm=sha1`）来避免装工具：那是一段在拿到真实桶和只写密钥之前无法验证的代码，不想把未验证的签名器放进生产链路。另外把 `logto-prod-backup.sh` 里原来那条 `OFFHOST` 递归上传分支改成**硬失败**——它会明文上传整个 `$DEST`，而按第 5 节实测 `$DEST` 就是凭据库；同时给它补上 `.offhost.tar.gz.gpg` 的保留期删除。

口令托管必须由操作者本人在自己的终端完成（值不进对话、不进日志、不进我的上下文）：

```bash
ssh root@81.68.192.59 'cat /root/backup-kek/logto-prod/offhost.pass'   # 44 字符，自己抄到本机之外
```

生成方式是 `umask 077; openssl rand -base64 32 > …/offhost.pass`（0600，45 字节含换行）。恢复时解密：`gpg --batch --decrypt --passphrase-file …/offhost.pass -o bundle.tar <bundle>.gpg && tar -xf bundle.tar`。

## 7. 证书续期后 nginx 从不重载（主机级隐患，已修）

`certbot 2.8.0` + `certbot-renew.timer` 在本机管着全部证书，但续期后没有任何动作让 nginx 重新读证书——nginx 只在加载配置时读一次。也就是说每次自动续期实际上都没生效，直到有人手工 reload。已加 `/etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh`（0755）：先 `nginx -t`，通过才 `systemctl reload nginx`，不通过则保留旧配置并写 syslog（`logger -t certbot`），避免坏配置把整台机器的站点关掉。已手动执行一次验证 `hook_rc=0` 且 `nginx` 仍 active。

注意 `certbot renew --dry-run` **不会**执行 deploy 钩子，所以这条只能通过真实续期或直接调用钩子来验证——本轮用的是后者。


## 8. 生产 SMS 验证码明文日志已修复（2026-12-08，已上线）

旧 `/opt/sage-sms-webhook/app.py` 把 `to`（完整手机号）和 `body`（含 Logto 传来的明文验证码）整条写进 `requests.jsonl`，并把腾讯云回包含 `PhoneNumber` 的结果原样落盘。实测该文件 15 行，**15 行全部带 PII 字段**。

修复已部署（不是提案）：

```text
pre  app.py sha256 74dc0b845012fccb…   post app.py sha256 8bd4104327b58ef9…（与仓库 sms-webhook/app.py 一致）
容器内对「已部署字节」跑 12 条断言：Ran 12 tests ... OK
生产 IdP 容器发起的真实 POST → status=200 {"ok": true, "skipped": true}
新日志首行：{"at": …, "type": "", "recipient": "redacted", "body_keys": [], "result": {"skipped": "missing phone or code"}}
requests.jsonl 权限 -rw-------（写入用 O_CREAT 0o600 + 事后 chmod，防止既有 0644 文件继续裸奔）
```

字段白名单 `("at","type","recipient","body_keys","template","result")` 在 `record()` 里强制执行，验证码／手机号／错误详情里的连续数字一律 `<redacted>`；只与手机号或验证码同现的腾讯云 `SerialNo` 才丢弃（工单要用的纯 UUID SerialNo 保留）。行为变化只有两处：500 响应体里的错误文本被脱敏，日志里查不到手机号了。

`WEBHOOK_SHARED_SECRET` 默认不设 → 401 网关处于关闭状态，本次部署零行为变更。要开启只需两端同时配：连接器 `authorization` 已有 39 字符值，把它写进 webhook 容器 env 即可，缺一侧就全站短信登录失效。旧文件与旧日志的备份：`/root/backup/sms-webhook/app.py.pre-redaction-20261208T040757Z`、`requests-leaked-20261208T040757Z.jsonl.gz`（均 0600，仍含历史明文验证码，销毁需要决定）。

## 9. staging 侧短信通道与 webhook 401 网关（2026-12-08 已落地，端到端差一个号码）

改名后 staging 要重跑端到端，先遇上一条硬事实：staging tenant 原本**只有 SES，没有任何 SMS 连接器**，`users` 2 行的 `primary_email`／`primary_phone` 全空——也就是说 staging 走不了手机号。用户 2026-12-08 授权「给 staging 加 `http-sms` 连接器 + 测试手机号，跑短信端到端」，本轮把连接器侧全部落地，**只差真实发送**。

### 9.1 不复用生产 webhook，另起一个 staging 容器

生产容器的网络事实决定了这点：`sage-sms-webhook` 只挂在 `sage-logto-production_logto_edge`，staging IdP 在 `sage-logto-staging_logto_edge`，直接照抄 `http://sage-sms-webhook:3210/` 会 DNS 解析不到。两个可选做法里选了隔离的那条：把生产容器接进生产 edge 网络虽然最省事，但那等于让 staging 拿到通往生产 IdP 同网的权限，而且一次误配就能用 staging 的连接器打生产短信通道。

```text
镜像/命令/挂载与生产一致：python:3.12-slim，`python /app/app.py`，restart=unless-stopped，无发布端口
代码逐字节相同：prod app.py sha256[:24] 8bd4104327b58ef9a35c4391 == staging 副本
容器 sage-sms-webhook-staging，网络 sage-logto-staging_logto_edge，--network-alias sage-sms-webhook
```

env 里腾讯云那几项**不经过对话**：直接从运行中的生产容器 `docker inspect` 服务端复制到 `/etc/sage/sms-webhook-staging.env`（0600），只打印键名与长度。

### 9.2 staging 顺手当了 401 网关的试验田

生产侧 `WEBHOOK_SHARED_SECRET` 一直没设（零行为变更），staging 这份从第一天就设了，还设了 `SMS_PHONE_HASH_SALT`。从 staging IdP 容器内实测：

```text
no-auth    401 {"ok": false, "code": "Unauthorized"}
with-auth  200 {"ok": true, "skipped": true}     ← 空体探测，没碰腾讯云
```

日志只落一条且字段白名单生效，手机号位置是假名而非明文：

```text
{"at": "2026-12-08T07:52:57.215633+00:00", "type": "", "recipient": "hmac:49a7ef12f559449d", "body_keys": [], "result": {"skipped": "missing phone or code"}}
```

`grep -ciE "1[3-9][0-9]{9}|authorization"` 在该文件上计数 0。这条给生产侧的配对决定提供了可复制的判据：连接器 `authorization` 与 webhook `WEBHOOK_SHARED_SECRET` 两端必须同时一致，缺一侧全站短信登录失效。

### 9.3 连接器与登录方式落地方式（可回滚）

照生产那行的形状插入（`config` 只有 `endpoint` + `authorization`，`metadata` 为 `{}`，`sync_profile`/`enable_token_storage` 均 false）：

```text
插入前备份：/root/backup/logto-staging/pre-sms-connector-2026-12-08T07:53:49Z.sql（0600，5685 字节，connectors + sign_in_experiences 数据）
插入后回读：f096dd98c0ea9 http-sms http://sage-sms-webhook:3210/ auth_len=40
sign_in.methods 从 ["email","username"] 变为 ["email","username","phone"]
docker restart sage-logto-staging-logto-1 → 6s 后 /api/status 204，日志 error 计数 0
公网侧确认：GET /api/.well-known/sign-in-exp → signIn methods 含 (phone, verificationCode=true)
```

两条自己踩的坑记下来省后人时间：`ssh 'bash -c <单引号脚本>'` 里再写 `'default'` 会被外层引号吃掉，psql 报 `trailing junk after numeric literal`——改用 `ssh 'bash -s' <<'REMOTE'`；脚本里每个 `docker exec -i` 都会吞掉后续 stdin，必须 `</dev/null`，否则第一条之后的语句根本没执行（第一次插入“失败”其实根本没跑到）。

### 9.4 端到端仍差的一步

用户消息里给了**两个** `TESTPHONE`（`18210669052` 与 `13680382537`），无法判断哪个是本轮要用的号；真实发送需要号码 + 把收到的验证码回传。已问，未答，因此**本轮一条短信都没发**（上面两次 200/401 都是空体探测，腾讯云未参与）。

另一处必须讲清：现在跑这条端到端，会在 Django 侧**静默建出一个不含条款同意的账号**——staging 的 `oidc_registration=false`、`registration_terms_version=null`，新主体只能走 login，而第 3 节 B 那条门禁还没裁决。所以这次端到端验的是 G4 通路可用性，顺带会把 B 的漏洞现场录成证据，不代表 B 已闭合。

### 9.5 本轮新出现的凭据暴露面（重要）

用户在对话里贴出了 SDKAppID 对应的 App Key、`SMSSECRETID`/`SMSSECRETKEY`、签名与四个模板号。实测生产 webhook 正在使用的那对密钥**长度签名与贴出的值一致**（`TENCENTCLOUD_SECRET_ID len=36`、`TENCENTCLOUD_SECRET_KEY len=32`），即贴出的就是生产在用的那对，不是备用对。叠加第 11 节原有的「`docker inspect sage-sms-webhook` 明文回显」，轮换优先级要提高；轮换后需同步：生产 webhook env、staging webhook env、以及任何仍持有旧值的脚本副本。签名内容、模板号、SDKAppID、区域属非秘密值，不需要轮换。

**已处置（2026-12-09 STEP-4，见 ticket 0542 执行备注）**：4.1 用户已在腾讯云控制台按「先加后删」完成 SecretId/SecretKey 轮换；4.2 用无回显脚本把新值写入 `/opt/sage-sms-webhook/sms.env` 与 `/etc/sage/sms-webhook-staging.env`（只校验长度不回显，旧值备份在 `/root/backup/sms-key-rotation-chat-20261209/`），双 webhook 容器重建；4.3 staging 实测 SendSms `send success`，测试码经 13680382537 物理签收。本节「轮换前不得声称短信链路凭据安全」对 **staging** 已解除。

但本节不能整体关闭，三条仍挂着：

- 「先加后删」的**删**没做完：旧密钥对 `AKIDESUK…` 仍待控制台删除。
- 泄漏件 `AKIDnvoq…` 已确认服务器零引用，仍待控制台删除或轮换。
- 本批新密钥**又经聊天通道传递过**，按同一口径仍视作暴露，建议另做一次全程无回显的终轮换。

两个别读混的点：A8 验的是 staging 短信送达，**生产的真实发短信仍未验证**；而「轮换后需同步的脚本副本」这一项本轮未逐副本复查，只重了两个 webhook 容器的 env。

## 10. staging 域名改名 voc → staging（2026-12-08，已完成）

`staging.sagegogo.com` 证书、nginx vhost、staging Logto 回调、`SAGE_ALLOWED_HOSTS`、healthcheck `Host` 五处一起换；`voc.sagegogo.com` 保留为 301。证据见 `README.md` 的「2026-12-08 域名改名」小节。改名前的 staging 浏览器 OIDC 验收属 `voc`，已失效，需在新域名重跑（会发真实验证码，需授权）。

## 11. 本轮之后仍不得声称的事

- 不得声明「账号已统一」或「生产已切换」：A/B 两项未裁决；生产 IdP 未做过一次真实登录。
  - **更正（2026-12-11）**：这条在本写下时就与第 3 节自相矛盾——第 3 节标题标「A 已闭合」、其 A 项小标题又标「已裁决并落地 2026-12-08」，此处却写「A/B 两项未裁决」。以第 3 节为准。现状是：A 已裁决并已落地（`1de7d26`，集合收窄为 5 项并有双向测试锚定）；B 已落地（条款自动签署）但**未经真实登录验收**；未闭合的实质判据是「生产 IdP 未做过一次真实登录」与 G4/G5 未跑，不再是「未裁决」。
- 不得把「DRILL PASSED」读成「备份安全」：备份集内含明文 SES／SMS 凭据。cron 与监控已装（第 6.1、6.2 节），但**副本仍只在这台机器上**——加密包已能产出并证明可解密（第 6.3 节），缺的是目标桶与通道。主机被毁 = IdP、备份、口令文件同时丢失。
- 不得把「staging 加了短信连接器」读成「staging 能收验证码」：只验到连接器加载、401 网关与 `sign-in-exp` 出现 phone 方法，**没有发过一条真实短信**（号码有歧义，未答）。
- 不得把对话里贴出的腾讯云 `SMSSECRETID`/`SECRETKEY` 当作可留存的凭据：实测与生产 webhook 在用的那对长度签名相同（36/32），轮换前不得声称短信链路凭据安全（第 9.5 节）。
- 不得把「已加密」读成「异地可用」：`offhost.pass` 只在 `/root/backup-kek/logto-prod/` 里，未做托管。必须由操作者自己 `cat` 出来存到本机之外（命令在第 6.3 节末尾），否则那条异地副本等于没有。口令丢失 = 远程包不可读，这是设计取舍而非缺陷。
- 通道密钥必须只写：能读的密钥配上口令就等于完整读权限；给备份用的子账号不要带 `Get`／`ListBucket`。
- 不得为通过测试而把 `SAGE_AUTH_LEGACY_LOGIN_ENABLED` 设 1。`LEGACY_LOGIN_PATHS` 本次的删项依据是用户 2026-12-08 的明确裁决，并由 `test_switch_closes_sign_in_entries_only` / `test_account_maintenance_stays_reachable_when_switch_is_off` 双向锚定；后续再动这个集合仍需同等依据，不接受「测试红了所以删」。
- G7 前保留旧登录入口、`LoginIdentity` 与密码哈希。
- 任何生产写入（浏览器端到端、真实验证码发送、账号建档、开 401 网关、装上传工具）需单独授权。本轮已获授权并装的是：`/etc/cron.d/sage-logto-backup` 三条、certbot deploy 钩子、三个 root 脚本、`/root/backup` 下历史文件权限收紧。**没有**安装任何上传工具。
- 一处自查记录：中途我在一次被截断的工具输出里读到「已通过 PUT 上传到 www.sagegogo.com」，随后逐项核对——`/var/log/sage-logto-backup.log` 为 0 字节、`grep logto-offhost /var/log/messages` 只有两次 `ENCRYPTED BUT NOT SHIPPED`、`/root/offhost_token.txt` 不存在、nginx access log 今日 PUT 计数 0。结论：从未发生过任何上传，那条文本不是主机输出。记在这里是为了让后续读到的人不必再怀疑。
- `TENCENTCLOUD_SECRET_ID` 曾泄露在对话中，且 `docker inspect sage-sms-webhook` 会以明文回显该对密钥——轮换前不得声称腾讯云凭据安全。
  - **更正（2026-12-11）**：轮换已按 STEP-4 完成，本条的「轮换前」限定条件已过去，但换成两条新的未闭合项：`docker inspect` 的明文回显面本轮**未复测**是否已收（脱敏改造做的是验证码日志，不是 inspect）；且本批新密钥又经聊天通道传递过，按同一口径仍视作暴露。所以本条不得整体划掉。

## 12. 当前实况汇总（2026-12-11，取代第 1～11 节中的同名结论）

只列与正文不同的部分。证据均为本节内实测，非引用旧记录。

### 12.1 提交与基线

- 基线 `c14c0c2`（分支 `feat/logto-connectors-g3`）现为 `main` 的祖先，`git rev-list --count c14c0c2..main` = **45**。文首「基线」那条「8 个提交未进 `main`」作废。
- 收窄 `LEGACY_LOGIN_PATHS` 的是 `1de7d26`（在 `c14c0c2` 之后落地），所以本文第 2 节的测试基线数字反映的是**收窄前**的行为。

### 12.2 后端测试口径（重要，此前所有测试数字都受影响）

- 本仓测试文件命名为 `backend/*_tests.py`（34 个），而 Django 默认发现模式是 `test*.py`，`backend/` 下只匹配到 `backend/tests.py` 这 1 个文件。**`manage.py test backend` 不带 `--pattern` 只跑到 227 个用例并打出 `OK (skipped=23)`**，漏掉 34 个模块——这个绿色本身就是陷阱，其「全绿」不代表全量。第 3 节 A 项末尾那条 942 才是带 pattern 的口径。
- 全量正确命令：`SAGE_ENV=test .venv/bin/python -B manage.py test backend --pattern "*_tests.py"`。
- 2026-12-11 实测：`Ran 1100 tests ... FAILED (failures=11, skipped=78)`。11 项签名全为 `assertTrue(module and os.path.isdir(module))`，即缺 Playwright，与第 2 节判定的环境性集合一致。套件从 942 增至 1100 是合并带入的新增用例，非口径变化；`skipped` 由 79 变 78，即有一条原本被跳过的用例现在实际执行且通过，本轮未逐条定位是哪一项。

### 12.3 一次由合并带入的语义冲突（已修）

- 变基提交 `d2a82eb` 新增了 `sms_tests.py::test_closed_legacy_entry_never_reaches_supplier` 与 `invitation_tests.py::test_closed_legacy_entry_does_not_read_invitation_codes`，两条都断言 `auth/challenges`／`auth/invitation-check` 在旧登录开关关闭时返回 503 `LEGACY_AUTH_DISABLED`。
- 这与 `1de7d26` 的裁决直接矛盾，且与同仓 `oidc_rp_tests.py::test_account_maintenance_stays_reachable_when_switch_is_off`（断这两条路径**不是** 503）互斥——两组断言不可能同时成立。成因是变基时保留了来源分支侧的测试文件、同时保留了 `main` 侧收窄后的 `views.py`，属于未被识别的语义冲突而非文本冲突。
- 之所以逃过验收：见 12.2，这两个模块在当时的跑法里根本没被执行。
- 实测确认**没有安全缺口**：`views.py` 对 `auth/challenges` 与 `auth/verify` 是**无条件** 403 `AUTH_FLOW_REQUIRED`（与开关无关），`invitations.validate_code` 在 `INVITATION_CODES_READY` 未就绪时于查库**之前**抛 `INVITATION_CODES_UNAVAILABLE`→503。补丁式实测结果：`send_login_code` 未被调用、`InvitationCode.objects.filter` 未被调用、`LoginChallenge`/`LoginIdentity`/`RegistrationAttribution` 均 0 行。原用例在第一行断言即抛，其安全断言实际从未执行——这点比状态码错误更值得注意。
- 处置为改写而非删除：两条用例改名并改为断言裁决后的真实拒绝身份，保留「不触达供应商／不读库／不落行」这一独有贡献；同时移除同批加入、经实测已失效的类级 `AUTH_LEGACY_LOGIN_ENABLED=True`。依据是 `1de7d26` 的既有裁决加本节实测，**不是**「测试红了所以改」；`LEGACY_LOGIN_PATHS` 集合本身一字未动。

### 12.4 线上能力位与门禁

- 生产 `legacy_login` 由 `true` 变 **`false`**（详见第 1 节后的更正块）。**新增风险**：生产已无密码回退。**本条已过期**：A4 随后实跑未通过，生产统一登录一度不可用；2026-12-11 当晚已修复起流，见第 13.6 节，但无降级与配置漂移两项仍在，见第 13.7 节。
- `/api/status`：staging 与生产均 **204**（此处指 IdP 端点 `auth.sagegogo.com/api/status`，与第 1 节限定一致）。
- 第 3 节 C 项的「生产 `https://api.sagegogo.com` audience 未建」已过期：STEP-2 已建资源与 `desktop.commerce.read` scope 并幂等复验（A7），STEP-3 已注入 `SAGE_DESKTOP_OIDC_*` 生产值。**仍开着的**是 G5 六项实跑，以及「生产 Logto 的 native application 是否已建」——ticket 与 `logto-desktop-rbac.sh` 均未提及 application，只有 role/scope 证据，别把资源建成当成客户端建好。
- A8 只验了 **staging** 短信送达，生产真实发信／发短信仍未验证。

### 12.5 容器审计与安装包分发

- `94705d0`：`tests/docker-audit.py` 补齐 `auth_credentials.json` 合成、并以审计专用 override 重映射 `/opt/sage-downloads`。全量跑通 16 段，`status: passed`、`failure: null`、`cleanup_failures: []`。生产 `compose.yaml` 未改动。
- 安装包分发线上实测：`https://sagegogo.com/downloads/Sage-0.2.6-arm64.dmg` 经 301 后 200，`Content-Length 655706505`（625.3 MiB）与下载页「625 MB」一致；文件 `Last-Modified 2026-12-08 16:04 +0800`，登记校验和的提交在 `2026-12-09 20:51 +0800`，时序自洽。**但未端到端核验 SHA-256**，需要拉 625 MB，未获授权前不得声称校验和与线上文件为同一份。
- `/opt/sage-downloads` 曾是全部 compose 文件中唯一的宿主 bind mount，宿主侧供给与发布步骤在仓库内**零文档**。**2026-12-11 已参数化（仅仓库侧，未上线）**：`compose.yaml` 改为 `${SAGE_DOWNLOADS_DIR:-/opt/sage-downloads}`，并在 `prod-20261107/deployment.env.template` 显式登记该键。实测 `docker compose config`：不设变量时源路径逐字保持 `/opt/sage-downloads` 且 `read_only` 不变，设变量时正确改指合成目录。**生产生效需重建 web 容器**，可与第 13.2 节并成同一窗口。**2026-12-11 那次窗口只重建了 app**（第 13.6 节），web 未动，发布目录里的 `compose.yaml` 仍是硬编码副本——线上至今保持旧形态，本条**仍未闭合**。

### 12.6 仍不得声称

第 11 节除已在上文更正的三条外全部继续有效。特别是：备份集内含明文 SES／SMS 凭据；副本仍只在这台机上、`offhost.pass` 未托管；不得把「已加密」读成「异地可用」。

## 13. A4 实跑结果：生产统一登录曾不可用，2026-12-11 已修起流（A4 仍未闭合）

A4（真实登录 + 零弹窗签署留痕）**未通过**：起流环节的原因不是「未验证」而是**线上已坏**，当晚经授权修复；真实登录留痕因缺验收口令仍未跑。以下均为 2026-12-11 实跑输出，非引用旧记录。

### 13.1 现象与根因

| 环节 | 实测 |
| --- | --- |
| `POST https://sagegogo.com/api/auth/oidc/start` | `503 OIDC_UNAVAILABLE`，message「统一登录暂**不**可用」——该文案只出自 `oidc_rp.py:257` 的 `_discovery()` 分支，`ready()` 分支的文案是「尚未就绪」（`oidc_rp.py:248`） |
| `ready()` 七项条件 | 全部满足。gunicorn 进程（pid 7/8/9）实际环境 `SAGE_OIDC_SCOPE=openid profile email phone`、`SAGE_OIDC_CLIENT_SECRET` 与 `SAGE_SECRET_KEY` 均在场 |
| IdP 侧 | `auth.sagegogo.com` → `81.68.192.59`，discovery HTTP 200，文档 `issuer` 与 `SAGE_OIDC_ISSUER` **逐字符相等**，四个端点皆 https |
| 容器出网 | `sage-preview-app-1` 只挂 `sage-preview_backend` 与 `sage-preview_frontend`，两者 `internal=true`；路由表无默认路由；`HTTPS_PROXY` 等六个代理变量全为 None；解析报 `Temporary failure in name resolution` |
| 同机对照 | `sage-store-app-1`、`sage-staging-app-1`、`sage-preview-egress-1` 均能解析该域名；从 `sage-store-app-1` 走 `HTTPS_PROXY=http://egress:3128` 取同一 discovery 文档得 **200**、issuer 匹配 |

根因是**配置漂移而非代码缺陷**：`sage-preview-app-1` 与 `-web-1` 的标签 `com.docker.compose.project.config_files` 只有 `compose.yaml` 一份（创建于 `2026-12-09T13:48Z`），而同项目 `sage-preview-egress-1`（`2026-12-09T10:34Z`）的标签是 `compose.yaml,compose.offline.yaml,compose.egress.yaml` 三份。`prod-20261107/sage-compose.sh:24` 对 egress 是**无条件**叠加（不带 `has` 判断），`README.md:12` 记的固定顺序同样含 egress——也就是说 STEP-3 没有走生产统一入口。进一步：**发布目录里根本没有 `sage-compose.sh`**（`releases/536425a3…/drafts/restricted-deploy/` 只有三份 compose），所以当时在机器上无法走统一入口。叠加 `SAGE_AUTH_LEGACY_LOGIN_ENABLED=0`，结果是**新登录一律失败且无密码回退**。

`README.md:9` 那行「生产现行（`2e91d5c` 起，cron wrapper 同款）= compose + offline + egress」在 12-09 13:48 之后已不成立，却在事发时仍然 readable 为真——这解释了为什么上线自查没有发现：文档断言的是三份，容器实况是一份，而**没有任何一步去比对容器的 `config_files` 标签**。后续上线应把该标签作为验收项，而不是依赖文档声明。

### 13.2 修复方案（原为待授权，已于 13.6 节执行）

仓库版 `compose.egress.yaml` 的 `SAGE_EGRESS_ALLOW`（第 37 行）**已含 `auth.sagegogo.com`**，egress 容器已在运行且健康，修复不需要任何新基础设施，只是把 app 接回去：

```sh
set -a; . /opt/sage-docker-preview/deployment.env; set +a
cd /opt/sage-docker-preview/releases/current/drafts/restricted-deploy
docker compose --env-file /dev/null -p sage-preview \
  -f compose.yaml -f compose.egress.yaml up -d --no-deps app
```

前三点是取舍说明，最后一点是修好后的验收判据：

- 用 `--no-deps app` 而非整栈 `up`：避免顺带重建 egress（Store 内容审核与支付宝回调正依赖它）与 db。
- **不**引入 `compose.offline.yaml`：它把 db 镜像钉成 `sha256:ec9f656f…`，在当前已运行的栈上应用可能触发生产数据库容器重建，停机面远大于本次目的。
- 回滚：记下 `docker inspect` 的旧 config_files 与镜像标签，出问题用同一条命令去掉 `-f compose.egress.yaml` 再 `up -d --no-deps app` 即回到当前（坏）形态。
- 验收判据：`start` 由 503 变 **201 + JSON `authorization_url`**；随后走真实浏览器登录，确认 `backend_accountprofile` 出现 `agreement_version='2026-11-01'` 且 `agreement_accepted_at` 非空。

### 13.3 A4 的当前基线（修复后要对照的数）

> **2026-12-11 修复窗口内逐行复核，下列数值未变**：3 行 `backend_accountprofile` 的 `agreement_version` 仍全为空串、`agreement_accepted_at` 仍全为 NULL；`backend_authflow` 仍 0 行；`backend_externalidentity` 仍 3 行且 issuer 全为 `https://auth.sagegogo.com/oidc`。即修复只打通了起流，**没有落下任何签署留痕**——那些 `oidc/start` 探针只写 session，不建流程行也不建档。

- `backend_authflow` 共 **0 行**（无在飞流程）。
- `backend_accountprofile` 共 **3 行**，`agreement_version` 非空的 **0 行**——零弹窗自动签署在生产**从未落下任何一条记录**。
- 生产 Logto `default` 租户 3 个用户（`g6_smoke`、`Pray`、`webuser01`），均设了密码；`last_sign_in_at` 最晚为 `2026-12-08`，早于 STEP-3 上线时间，与「上线后无人真实登录成功」一致。
- 登录方式：IdP `sign_in_mode=SignInAndRegister`、`agree_to_terms_policy=Automatic`；methods 为 `username`+密码（已启用）、`email`+验证码、`phone`+验证码；`social_sign_in={}`。因此 A4 **可用用户名+密码完成，无需发真实短信**。

### 13.4 第 11 节遗留项收口：`auth/google/*` 不改开关集合

台账原「遗留一处需你确认」提出：若旧登录开关的语义是「关掉所有非统一 IdP 的登录」，`auth/google/*` 该并进来，或单开一个开关。实测**专用开关早已存在且生效**，因此 `LEGACY_LOGIN_PATHS` 无需改动：

- 生产 gunicorn 实际环境 `SAGE_AUTH_GOOGLE_ENABLED=0`；`/api/auth/session` 的 `google_login=false`；IdP `social_sign_in={}` 且 `default` 租户无任何社交连接器。
- `google_auth.ready()`（`google_auth.py:41`）把 `AUTH_GOOGLE_ENABLED` 与品牌就绪、client id/secret、回调 URI 一起判定；`start`（`:145`）与 `callback`（`:208`）第一道即调它。
- `resume`、`bind_password`、`bind_code_verify`、`bind` 四个入口**不**直接调 `ready()`，靠「无前置流程行」挡住。本轮实测 `backend_authflow` 为 0 行，故当前无在飞状态可续；`backend_externalidentity` 共 3 行、issuer **全为** `https://auth.sagegogo.com/oidc`，即生产不存在任何 google 绑定账号。
- 结论：无实害、无需改集合。但要记着这条保证是**状态性**的——那四个入口的安全性依赖流程表为空与开关为 0，而不是自身门禁。若将来在别处启用 Google 登录，需复查这四处。

### 13.5 本轮自查（我自己制造过的假线索，不写条数以免再腐烂）

- 一度以为根因是 `SAGE_OIDC_SCOPE` 被降级成 `openid`：实为我 shell 里 `for kv in $(tr ...)` 未加引号，把含空格的值按单词拆开所致。gunicorn 进程的真实值是 `openid profile email phone`。
- 一度以为容器内跑不了 `manage.py shell` 是线上故障：实际 `docker exec` 起的是新进程，拿不到 entrypoint 从 `auth_credentials.json` 注入的 `SAGE_SECRET_KEY`，报 `ImproperlyConfigured` 属探针缺陷。另外该容器 rootfs 只读，无法 `docker cp` 进去——这点是好的加固，不是障碍。
- 另需记住：`api.sagegogo.com` 无 DNS、直连被重置**属预期**（它只是 RFC 8707 资源指示符，不是端点），别把它当故障排查。
- 修复窗口内又造了一条：改完 app 后例行烟测见 `/api/status` 返回 **401**，一度当成新引入的回归。实为我把台账第 1 节那条 204 记成了 Sage 站点的路由——它是 IdP 端点。站点侧根本没有 `/api/status` 这条路由，宿主探测任意未登记 `/api/*` 都先被宿主 nginx 以 401 挡下（响应头 `Server: nginx/1.26.3`，且未改动的 `/api/definitely-not-here` 表现一致）。教训：**引用既有断言前先确认它测的是哪个主机名**，否则会把文档歧义当成线上变化。
- 复核第 13.3 节时又造了一条，且更危险：为绕开 shell 引号，我用 `chr(39)||chr(39)` 代替空串写签署计数，得到 `3|3|0` 即「3 行全部已签」，与本文记录的「0 条已签」正面冲突，看起来像是线上真的落了留痕。`chr(39)` 是**一个**撇号字符，两个串起来是长度为 2 的字符串 `''` 而不是空串，于是 `agreement_version = ''` 的行全被判为非空。逐行直读 `'['||agreement_version||']'` 与 `coalesce(...) <> ''` 才看清三行都是 `[]` 且 `agreement_accepted_at` 为 NULL，第 13.3 节的 0 不变。教训有两条：一是**用 chr 拼装引号来躲 shell 转义会把语义搭进去**，该用文件传输或 base64 内联整条 SQL；二是**聚合数与既有记录冲突时先 dump 行本身**，别急着改结论——这次若信了聚合值，台账就会出现一条「生产已有签署留痕」的假阳性，而它恰好是最容易被当成 A4 通过的结论。
- 同一次查询里 `select … || count(*) … group by 1` 报 `aggregate functions are not allowed in GROUP BY`：`group by 1` 指向的是含聚合的输出表达式。要按值分组得直接 `group by agreement_version`。

### 13.6 修复执行记录（2026-12-11 23:56 CST / 15:56 UTC，经授权）

窗口内只重建 `app` 一个容器，命令即第 13.2 节那条，未做改动。

**执行前预检（只读）**：

| 检查 | 结果 |
| --- | --- |
| `releases/current` | → `releases/536425a3b5af…`，目录内含 `compose.yaml`、`compose.offline.yaml`、`compose.egress.yaml`、`docker-init.sql`、`docker-nginx.conf`——**确实没有 `sage-compose.sh`**，第 13.1 节的推断成立 |
| app 容器 `config_files` | 仅 `…/compose.yaml` 一份，创建于 `2026-12-09T13:48:15Z` |
| app 网络 | 仅 `sage-preview_backend`、`sage-preview_frontend`；容器内代理变量计数 `0` |
| 镜像 | `SAGE_IMAGE_TAG=prod-20261209`，容器实际 imageID `sha256:b98b23bcfd83…`，本地同名镜像 ID **一致** → 重建不换镜像、不触发拉取 |
| egress | `state=running health=healthy`，运行中容器的 `SAGE_EGRESS_ALLOW` 含 `auth.sagegogo.com` |
| 宿主侧 discovery | HTTP 200 |
| 改动前 `start` | `503 OIDC_UNAVAILABLE`「统一登录暂不可用」（复现第 13.1 节） |

**一处契约细节，值得单独记**：第一次探针发的是 `{"email": …}`，拿到的是 **`422 INVALID_REQUEST`**「请求未完成，请稍后重试。」而不是预期的 503。`start` 的必填项是 `return_to` 与 `language`（`oidc_rp.py:233`），且这条校验在 `ready()` 与 `_discovery()` **之前**——也就是说请求体不合式会**把线上故障掩盖成参数错误**，而 `INVALID_REQUEST` 的文案又不区分具体缺哪个字段。排查 OIDC 起流时务必先按契约发合式请求，别用 422 判定服务正常。

**干跑先行**：`up -d --no-deps --dry-run app` 只列出 app 一条。注意 compose 5.4.0 的干跑日志会打印形如 `e0a5bf3c20ac_sage-preview-app-1 Recreate/Started` 的行，看着像真建了容器——**别据此判断已生效**，回到 `docker inspect` 看 `created` 与代理变量计数才可靠（实测仍是 12-09 那个容器、计数 `0`）。

**执行后实测**：

- app 重建，约 **15s** 转 `healthy`；`RestartCount=0`，近 5 分钟日志 error/traceback 计数 `0`。
- `config_files` 现为 `compose.yaml,compose.egress.yaml`；网络多出 `sage-preview_egress_internal`；容器内 `HTTPS_PROXY=http://egress:3128`、`NO_PROXY=localhost,127.0.0.1,db`。镜像标签与 imageID 与改前一致（未换镜像）。
- **容器内**经代理取 discovery：`http 200`，`issuer=https://auth.sagegogo.com/oidc` 与配置逐字符相等。
- `POST /api/auth/oidc/start` → **`201` + `authorization_url`**：含 `client_id`、`code_challenge_method=S256`、`state`、`nonce`、`scope=openid profile email phone`、回调 `https://sagegogo.com/api/auth/oidc/callback`。第 13.2 节的验收判据前半条**达成**。
- `GET` 该 `authorization_url` → **`303`** 跳 `https://auth.sagegogo.com/sign-in?app_id=…`，无 `error=invalid_redirect_uri`：客户端与回调白名单在真实链路上可用。
- 回归烟测：`/health/ready` 200、`/` 200、`/pages/terms.html` 200、安装包 `HEAD …/Sage-0.2.6-arm64.dmg` 200、`auth.sagegogo.com/api/status` 204；`web`/`db`/`egress` 三个容器仍为 `Up 2 days`，未被波及。
- 回滚基线已存宿主 `/tmp/app-rollback-baseline.txt`（image、imageID、config_files、created、网络清单）。回滚命令即第 13.2 节那条去掉 `-f compose.egress.yaml`。

### 13.7 本次窗口没有解决的（不得当成已收口）

1. **配置漂移只治了症状**。发布目录里依然没有 `sage-compose.sh`，`README.md:9` 那行「生产现行 = compose + offline + egress」与容器实况依然不符。任何一次只带 `-f compose.yaml` 的 `up`（含照 README「本地从源码构建」那行操作）都会把 `HTTPS_PROXY` 与 egress 网络再抹掉，故障原样复现。**结构性修法**：把统一入口脚本纳入发布产物，并把「容器 `config_files` 标签与预期叠加清单一致」列为上线验收项——第 13.1 节末尾正是缺了这一步才没在上线当天发现问题。
2. app 现在是 **两份**叠加（compose + egress），仍**不含** `compose.offline.yaml`，与 `sage-preview-egress-1` 自己的三份标签不同。这是刻意取舍（第 13.2 节第二条），不是已完全对齐，别记成对齐了。
3. **无密码回退依旧成立**：`SAGE_AUTH_LEGACY_LOGIN_ENABLED` 仍为 `0`。起流恢复不等于有降级，OIDC 再断一次就是全站无法登录。
4. **A4 仍未闭合**：真实浏览器登录未跑——缺可用的生产验收口令（仓库与 ticket 均未记录，也不应记录）。`backend_accountprofile` 的签署留痕保持第 13.3 节基线：**3 行、非空 0 条**，零弹窗自动签署在生产仍无任何记录。修复后半条判据需要一次真实登录后再查该表。
5. 安装包 SHA-256 仍未端到端核验（沿用第 12.5 节结论，需拉 625 MB）。
6. `web` 未重建，第 12.5 节的 `SAGE_DOWNLOADS_DIR` 参数化在生产仍是未生效状态。

