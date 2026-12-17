# TKT-03：五大支柱毛玻璃壳层、`⌘K` 寻源面板、法定 ICP 合规页脚与 52 个公开静态路由骨架

- **工单编号**: `TKT-03`
- **并行波次 / 泳道**: `Wave 2`（M1→M2 壳层波）· `Frontend Lane`（可与 `TKT-05`、`TKT-06` 100% 并行）
- **规模**: `large`

---

## ① 目标与 Spec / ADR 锚点

1. 交付 `web-store/` 全局 Liquid Glass 半透明毛玻璃顶栏（桌面 `64px` / 移动 `56px`）、五大公开一级导航支柱、产品切换下拉菜单（`Sage App` ↔ `Sage Store`）、亮/暗主题切换、保留路径与查询参数的中英双语切换器。
2. 交付 `⌘K / Ctrl+K / /` 全局快速寻源面板（`CmdKPalette`，**零 `store-official` 引用**）、「我的能力」5 子页横向二级治理条、「试用与远程」分段切换条、390px 移动端汉堡抽屉及 44px Safe-Area 拇指热区吸底容器（含与吸底对比坞的动态高度避让协议）。
3. 交付全站 `<meta name="robots" content="noindex, nofollow">`、中英文页面统一保留简体中文法定主体（`深圳市众妙之门科技有限公司`）与备案号（`粤ICP备2026173751号`）的合规页脚、`BlueprintInspector` 公开构建物理剥离门禁，并使 **52 个中英对称公开静态路由骨架** 100% 编译通过。
- **权威锚点**: [SPEC-03 §1.1, §2.1, §3.2, §4.1, §4.5](../specs/SPEC-03-FRONTEND-WEB-STORE.md) · [ADR-001](../adr/ADR-001-nextjs-static-export-same-origin.md) · [ADR-002](../adr/ADR-002-public-vs-internal-route-isolation.md) · [ADR-004](../adr/ADR-004-stitch-hig-design-system-and-d04-05-isolation.md)

---

## ② 前置依赖（DAG Prerequisites）

```text
PREREQUISITES: TKT-02
```

---

## ③ 独占写入白名单与禁碰红线

### 独占写入文件白名单（Exclusive File Write Scope）
- `web-store/src/components/shell/{LiquidGlassHeader,PillarNav,ProductSwitcher,LanguageThemeControls,GovernanceSubNav,TrialRemoteSubNav,MobileDrawer,MobileStickyActionBar,LegalIcpFooter}.tsx`
- `web-store/src/components/cmdk/CmdKPalette.tsx`
- `web-store/src/stores/useShellUiStore.ts`
- `web-store/src/locales/shell.messages.ts`
- `web-store/src/lib/static-slugs.ts`（编译期预渲染的已知 `slug` 与 4 个兼容别名列表，供 `detail/[slug]/page.tsx` `generateStaticParams()` 使用）
- `web-store/src/app/(zh)/layout.tsx`、`web-store/src/app/en/layout.tsx`
- `web-store/src/app/(zh)/**` 与 `web-store/src/app/en/**` 下全部 **52 个公开静态路由骨架文件**（`page.tsx` + `(governance)/layout.tsx`，详见 §4.1）
- `web-store/tests/shell-routes-audit.test.mts`（静态导出 52 路由完整性、零内部泄漏、`noindex` 与 ICP 页脚断言单测）

### 禁碰红线（No-Touch Redlines）
- **严禁**修改 `web-store/package.json`、`web-store/next.config.ts`、`web-store/src/lib/api-client.ts`。
- **严禁**在 `web-store/src/` 下创建任何名为 `official`、`store-official`、`admin` 或 `BlueprintInspector` 的文件或引用。
- **严禁**触碰 `backend/**`、`src/**`、`pages/**`、`Dockerfile`、`build.py`、`drafts/**`。

---

## ④ 核心实现契约

### 4.1 52 个中英对称公开静态路由矩阵（编译后在 `web-store/out/` 下必须 1:1 产出 `index.html`）
- **中文 26 个导出入口（`/store/...`）**：
  - 支柱 ① 发现与详情（11 个）：`/store/`、`/store/detail/`，以及 `/store/detail/[slug]/` 预渲染 9 个初始路径（8 条标准工作流 `content-review`, `storyboard`, `data-collect`, `ad-diagnosis`, `viral-remake`, `user-sentiment-analysis`, `voc-opportunity-insight`, `voc-nps-estimation` + 组合包/资产扩展，且在 `static-slugs.ts` 一并预渲染 4 个桌面端兼容别名 `industrial-content-audit`, `product-storyboard`, `external-data-collection`, `viral-video-replication` 或自动归一，确保中文 `>= 26`、中英合计 `>= 52` 个静态目录入口！具体固定为：18 个固定功能路由 + 8 个核心工作流预渲染详情路由 = **26 中文 + 26 英文 = 52 个标准公开静态路由**；4 个别名通过 `/store/detail/?slug=<alias>` 及详情组件客户端别名映射无损归一）。
  - 支柱 ② 试用与远程（4 个）：`/store/trial/`、`/store/remote/`、`/store/run/`、`/store/confirm/`
  - 支柱 ③ 我的能力（5 个，共享 `GovernanceSubNav` 横条）：`/store/owned/`、`/store/access/`、`/store/entitlements/`、`/store/version/`、`/store/exit/`
  - 支柱 ④ 缺口反馈（1 个）：`/store/gap/`
  - 支柱 ⑤ 控制台与设备码（6 个）：`/store/console/`、`/store/console/runs/`、`/store/console/review/`、`/store/console/usage/`、`/store/console/keys/`、`/store/device/`
- **英文 26 个对称导出入口（`/store/en/...`）**：与上述 26 个中文路径严格一一对应；语言切换器点击时保留当前子路由、完整 `window.location.search` 与 `window.location.hash`（例如 `/store/device/?code=BCDF-2345` ↔ `/store/en/device/?code=BCDF-2345`）。

### 4.2 壳层、无障碍与合规硬约束
1. **毛玻璃顶栏与响应式断点**：`height: 64px`（`<=760px` 为 `56px`），`background: var(--glass-surface-bg)`，`backdrop-filter: saturate(180%) blur(20px)`，`1px` 发丝底边框；`<=1180px` 主导航折叠入键盘焦点闭环抽屉（`Tab` 首站进入产品切换器，`Escape` 关闭并归还焦点，对齐 `tests/release-audit.cjs:117-127`）。
2. **`CmdKPalette`**：支持 `⌘K / Ctrl+K` 及非输入框焦点下的 `/`，仅索引 5 大公开支柱与公开目录项，0 结果提供直跳 `/store/gap/?q=` 快捷项；**源码与索引数组对 `store-official` 命中数恒为 `0`**。
3. **390px 44px Safe-Area 吸底操作栏（`MobileStickyActionBar`）**：所有按钮 `min-height: 44px; min-width: 44px;`，底部 `padding-bottom: max(10px, env(safe-area-inset-bottom))`，挂载时通过 `ResizeObserver` 更新根 CSS 变量 `--mobile-action-bar-offset` 供对比坞自动上移避让。
4. **法定 ICP 页脚与 `noindex, nofollow`**：中英文全部 52 个导出 HTML 均含 `<meta name="robots" content="noindex, nofollow"/>`（或 `noindex,nofollow`）及带 `lang="zh-CN"` 标注的 `© 2026 深圳市众妙之门科技有限公司` 与 `粤ICP备2026173751号` 工信部外链。

---

## ⑤ Stitch Node ID 索引

- **壳层、顶栏与双模规范**：`node_9272404092578935415`（Design System）、`node_3593876552723957516`（`2.1.1` 1280px 顶栏/页脚）、`node_2179069482745603611`（`2.1.3` EN 顶栏/页脚）、`node_3720732244042541701`（`2.1.4` 390px 移动顶栏/抽屉）。
- **二级横条与吸底栏参考**：`node_9743036761231973138`（`2.5.5` 我的能力 5 子页横条）、`node_6994593642988504424`（`2.6.1` 390px 吸底操作栏）。

---

## ⑥ 自动化测试命令与必测负例断言（DoD）

```bash
# 1. TypeScript 严格校验与公开静态包完整编译
npm --prefix web-store run typecheck
npm --prefix web-store run build:public

# 2. 52 路由产物、合规 Meta/ICP 页脚与零内部泄漏自动化审计
node --test web-store/tests/shell-routes-audit.test.mts

# 3. Kander 交付自检与秘密扫描
kander check delivery --base "$BASE_SHA" --json
```

### 必测负例断言（全部写入 `web-store/tests/shell-routes-audit.test.mts`）
- [ ] **52 路由物理文件齐全断言**：逐一断言 `web-store/out/` 下 26 个中文路径与 `web-store/out/en/` 下 26 个英文路径的 `index.html` 100% 存在且非空。
- [ ] **全页 `noindex` 与中文法定 ICP 断言**：遍历 `web-store/out/**/*.html`（全部 52 个文件），断言每个文件均包含 `noindex`、`nofollow`、`深圳市众妙之门科技有限公司`、`粤ICP备2026173751号`（特别是 `/en/` 下的 26 个英文 HTML 亦不得误翻译或漏掉中文备案主体）。
- [ ] **公开包零 `store-official` 与零 `BlueprintInspector` 负例**：全量扫描 `web-store/out/**/*.{html,js,css,txt,json}`，断言 `store-official`、`/internal/`、`BlueprintInspector`、`gradient(` 出现次数严格为 `0`。

---

## ⑦ 确定性回滚命令（Rollback）

```bash
git revert --no-edit <TKT-03-merge-commit-sha>
```
