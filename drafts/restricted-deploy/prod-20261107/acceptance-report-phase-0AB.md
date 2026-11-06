# Sage 官网上线验收报告 — 阶段 0/A/B（2026-11-07）

## 版本锚点
- 构建锚点：`website-launch-20261106` = `2e91d5c980b75a64eb80c1e662f5eb276b644b41`（git tag，含部署架构修订）
- 镜像：`sage-app:2e91d5c…`（871MB）、`sage-web:2e91d5c…`（112MB），linux/amd64，经 digest 固定基础镜像构建
- 部署包：`sage-docker-2e91d5c…-deployment.tar.gz`（外层 SHA256 `d78748a3…`），服务器端内外层 sha256 校验全部 OK
- 首页 SHA256：`f86e056108b703fd1a265ba5289b2ce230bcc2c50517243f1e852d4be4a0a59c`
  （本地构建 = docker-audit = 服务器镜像内容 = 宿主边缘链路，四点一致）

## 本地审计证据（执行单阶段 A 前置）
- `tests/docker-audit.py`：**16/16 阶段通过**，open_findings=[]，cleanup_failures=[]
  （compose-config / linux-amd64-build / nginx 日志脱敏矩阵 19 项 / 迁移+健康 / 隔离与真实功能关闭 /
  缺输入 fail-closed / 运行时角色权限 / 静态资源缓存策略 / TLS-Basic-SNI-私有路径 / 会话-CSRF /
  代理拓扑 / flock 并发 / 头像故障矩阵 / 持久化+DB 故障恢复 / 独立卷恢复+反例控制 / OAuth 日志安全）
- `tests/gateway-redirect-audit.py`：**7/7 通过**（8444 发布口）
- 审计环境修复记录（均为机械性、已入 git）：
  1. Docker Desktop 4.74 在 macOS 26.6 崩溃循环（SIGBUS）→ 升级 4.98 解决
  2. Docker Hub 鉴权接口不可达 → daemon.json registry-mirrors（digest 校验保证内容一致）
  3. 镜像懒加载缺层 → 显式 `--platform linux/amd64` 重拉补齐
  4. OpenSSL 3.6 严格校验要求 AKI → 审计合成证书补 SKI/AKI 扩展（LibreSSL 与 OpenSSL 4.1 双环境验证）
- 部署架构修订（两次用户批准的变更）：
  - 公网入口 = 宿主 nginx 反代 `127.0.0.1:9444` → 容器 8443（compose.public.yaml 直绑与宿主 nginx 冲突，未采用）
  - 真实客户端 IP = 宿主覆写 `X-Sage-Client-IP` + 容器 realip 仅信任固定 edge 网关 172.20.0.1
    （TencentOS nginx http 模块不支持向上游发送 PROXY protocol，故改用头方案；两者安全等价：
    公网不可伪造，仅本机回环口 9443/9444 为本机信任域）
  - edge 网络 ipam 子网固定（SAGE_EDGE_SUBNET=172.20.0.0/16），与 set_real_ip_from 构成不变量对

## 阶段 A 服务器更新（2026-11-07 00:35–00:55）
- 前置：在线 pg_dump 备份（230KB，SHA256 `d9f892e7…`）→ 独立卷 `sage-preview-restore-verify-20261106`
  恢复核验：迁移数 50=50、表数 55=55、关键表校验和一致（GRANT 报错 81 项为验证容器无角色所致，预期无害）
- 迁移计划审阅：18 项（backend 0012-0015、commerce 0022-0035），**全部纯 DDL，无 RunPython/RunSQL**
- 维护窗口：stop app web → migrate（68 项落库）→ up app web；db 数据卷未触碰
- 回环验收：首页 200 + 哈希一致、health 200、/sales/ 401、www→主域 301、未知 SNI 拒绝、
  端口发布面 = 127.0.0.1:9443→8444 + 127.0.0.1:9444→8443
- 旧应用保护：shopifymas（up 6 days）、kb-local-preview(8090)、shopify.aibobod.com(443) 全部 200 无影响
- 收尾：日志轮转 max-size=10m max-file=36（≥180 天）、`systemctl enable docker docker.socket containerd`、
  cron 安装（每日备份+30 天保留 / purge_consultations / cleanup_account_deletions / cleanup_avatars /
  cleanup_auth_flows / process_notifications@10min / check_operations / 月度日志归档），
  备份脚本实测 BACKUP OK（325KB）；cron 经 `docker-entrypoint.py` 包装（exec 不执行 ENTRYPOINT 的 README 陷阱）

## 阶段 B 公网开放（2026-11-07 01:00–01:20，用户开放安全组 80/443）
| 验收项 | 结果 |
|---|---|
| 证书链外部严格校验（无 -k） | ✅ 200 / verify=0 |
| 首页内容外部哈希 | ✅ f86e0561… 四点一致 |
| http→https 301（路径+查询串保留） | ✅ |
| www→主域 301（HTTP 与 HTTPS） | ✅ |
| TLS1.2 / TLS1.3 协商 | ✅ |
| TLS1.0 / TLS1.1 拒绝 | ✅ |
| HSTS/nosniff/X-Frame-DENY/Referrer-Policy | ✅ |
| 备案号页脚展示 | ✅ 粤ICP备2026173751号 |
| 5432/8443/9443/9444/8099/8090 外部不可达 | ✅ ConnectionRefused |
| 22（SSH）可达 | ✅ 预期开放 |
| 真实 IP 传递（生产同款 conf 容器级证明） | ✅ 伪造无效 / 真实值传播 / 回退正确 |
| CSRF 拒绝手造请求 | ✅（CSRF_FAILED，防护生效） |

### 待用户确认项（非阻塞）
- 安全组疑似遗留 TCP 8000 允许规则（外部 SYN-ACK 但无应用响应；服务器无监听无 NAT）→
  建议入站仅保留 22/80/443，删除其余规则
- IPv6 未监听（vhost 无 [::]），执行单要求保持关闭 ✅

## 已知边界与建议
- 证书 2027-01-10 到期（TrustAsia DV），需在到期前 30 天内在腾讯云控制台重新申请并替换
  `/etc/sage/tls/` 与容器 secrets（运维手册待补）
- 建议配置腾讯云拨测告警（首页 + /health/ready）
- 阶段 C（出口代理）/ D（香港中转）/ E（凭据）/ F（登录开关）按执行单另行批准执行
