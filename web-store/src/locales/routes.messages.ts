import { defineMessages } from '@/lib/i18n';

export type RoutePageKey =
  | 'trial'
  | 'remote'
  | 'run'
  | 'confirm'
  | 'owned'
  | 'access'
  | 'entitlements'
  | 'version'
  | 'exit'
  | 'gap'
  | 'device'
  | 'consoleOverview'
  | 'consoleRuns'
  | 'consoleReview'
  | 'consoleUsage'
  | 'consoleKeys';

export interface RouteSectionSpec {
  readonly badge: string;
  readonly title: string;
  readonly subtitle: string;
  readonly metrics: readonly { readonly label: string; readonly value: string }[];
  readonly cards: readonly {
    readonly title: string;
    readonly summary: string;
    readonly status: string;
  }[];
  readonly primaryCta?: { readonly label: string; readonly path: string };
  readonly secondaryCta?: { readonly label: string; readonly path: string };
  readonly mobileThumbSummary?: string;
}

export const ROUTES_MESSAGES = defineMessages({
  zh: {
    discover: {
      eyebrow: '全栈经营能力寻源目录',
      title: '按可核验交付物选用跨境经营能力',
      subtitle: '覆盖工作流、专业工作台、原子技能、官方知识包、扩展增强包与受控工具服务六类能力资产，透明公示结果计费单价与免收费边界。',
      statsTotalLabel: '标准工作流与能力项',
      statsTrialLabel: '支持合成样例零配置试跑',
      statsBillingLabel: '计费基准',
      statsBillingValue: '按合格交付结果计费',
      viewDetail: '查看方案详情',
      trySample: '样例试跑',
      compareDockHint: '对比栏支持并排核对最多 4 项同层级方案的适用范围与免计费规则',
      gapPromptTitle: '没有找到契合当前经营场景的能力？',
      gapPromptDesc: '提交结构化缺口反馈或查阅公开评估台账，无需上传任何店铺私密报表。',
      gapPromptCta: '前往缺口反馈',
    },
    detail: {
      backToDiscover: '← 返回发现目录',
      versionStandard: '能力标准版本',
      versionRelease: '方案发布版本',
      versionEngine: '引擎接口版本',
      pricingHeading: '结果计费与免收费承诺',
      trialQuotaLabel: '免费试跑额度',
      trialUnitSuffix: '单合成或受控样本',
      notChargedTitle: '免计费保护边界',
      notChargedDesc: '输入文件损坏、格式超限、运行取消或未能产出有效审核结论时，自动释放预留额度并标记“未计费”。',
      scopeHeading: '六维适用范围（品牌 · 站点 · 渠道 · 商品 · 时间周期 · 营销活动）',
      gateHeading: '七维就绪门禁与工作区组件复用检查',
      gates: [
        { name: '桌面工作区挂载', state: '待生成接入计划' },
        { name: '账户角色授权', state: '已就绪' },
        { name: '六维适用范围核验', state: '已就绪' },
        { name: '共享额度可用性', state: '已就绪' },
        { name: '执行引擎连通性', state: '已就绪' },
        { name: '公开数据合规核验', state: '已就绪' },
        { name: '当前可用状态', state: '支持样例预览与受控运行' },
      ],
      ctaTrial: '先跑合成样例',
      ctaAccess: '生成桌面接入计划',
      ctaRemote: '网页或远程运行',
    },
    pages: {
      trial: {
        badge: '零配置沙盒验证',
        title: '标准合成样例与受控试用',
        subtitle: '内置脱敏合成商品与多站点公开评论基准数据，无需连接真实店铺即可完整查验交付报告结构与条款引文。',
        metrics: [
          { label: '内置合成租户沙盒', value: '2 套' },
          { label: '标准合成经营实例', value: '3 组' },
          { label: '样例预览消耗', value: '0 credit' },
        ],
        cards: [
          { title: '母婴家居图文合规合成实例', summary: '包含符合规范、引用条款判定不符合、缺少输入诚实标记无法判断三态交付对照。', status: '立即可查看' },
          { title: '双渠道投放归因波动合成实例', summary: '模拟北美节日周期花费与转化波动，演示只读归因诊断建议输出。', status: '立即可查看' },
          { title: '便携家电公开口碑代理测算实例', summary: '基于公开评论极性演示置信区间与原句引文追溯。', status: '立即可查看' },
        ],
        primaryCta: { label: '切换至远程实跑', path: '/remote/' },
        secondaryCta: { label: '浏览全部能力方案', path: '/' },
        mobileThumbSummary: '合成样例沙盒 · 0 credit',
      },
      remote: {
        badge: '网页直传与外部 AI 工具接入',
        title: '远程使用与一句话 MCP 接入',
        subtitle: '默认以独立运行模式按单次锁定报价执行；交付完成后可按需关联已有事项编号并由独立接收人验收。',
        metrics: [
          { label: '报价有效期', value: '30 分钟' },
          { label: '交付后验收与申诉窗口', value: '72 小时' },
          { label: '单把 Key 默认单次上限', value: '500 credits' },
        ],
        cards: [
          { title: '网页端六步受控运行', summary: '上传资料 → 锁定报价上限 → 预留额度执行 → 逐项查验结果 → 72 小时内确认验收或发起申诉。', status: '同源保护' },
          { title: '停止运行与释放预留分步核算', summary: '取消在途任务时，服务端分别核实远端停止回执与未消耗预留额度释放状态，账目清晰可查。', status: '双账本核对' },
          { title: '外部工具 MCP 远程网关', summary: '通过 OAuth 设备码签发受限 API Key，在外部 AI 助手内安全调用已授权工作流。', status: '11 项受控工具' },
        ],
        primaryCta: { label: '进入网页运行台', path: '/run/' },
        secondaryCta: { label: '管理 API Key', path: '/console/keys/' },
        mobileThumbSummary: '先锁报价后执行 · 72h 验收期',
      },
      run: {
        badge: '六步执行与 72 小时验收流',
        title: '网页工作流运行与结果验收',
        subtitle: '实时展示上传校验、报价锁定、在途进度、交付物明细及 72 小时申诉保护倒计时。',
        metrics: [
          { label: '单文件上传上限', value: '20 MB' },
          { label: '预留额度实扣时机', value: '有效结果交付后' },
          { label: '申诉响应承诺', value: '2 个工作日' },
        ],
        cards: [
          { title: '步骤 1-2 · 资料校验与报价冻结', summary: '执行前固定本次最高预留 credits 与免费试跑抵扣明细，杜绝超支。', status: '待传入任务' },
          { title: '步骤 3-4 · 进度追踪与安全停止', summary: '支持随时请求停止运行，未产出合格报告的单元自动退回预留额度。', status: '实时同步' },
          { title: '步骤 5-6 · 验收确认与差错申诉', summary: '交付后 72 小时内可逐条核验或提交补充材料申诉，支持可选关联已有事项引用。', status: '验收保护' },
        ],
        primaryCta: { label: '查看历史运行记录', path: '/console/runs/' },
        secondaryCta: { label: '返回远程使用', path: '/remote/' },
        mobileThumbSummary: '支持 72 小时验收与差错申诉',
      },
      confirm: {
        badge: '高额度运行人工复核',
        title: '超单次上限报价网页确认',
        subtitle: '当外部工具发起的报价超过 API Key 单次自动放行上限时，需账户授权成员在此核对明细后人工确认。',
        metrics: [
          { label: '确认链接有效期', value: '30 分钟' },
          { label: '未确认前实扣额度', value: '0 credit' },
          { label: '防重放保护', value: '单次报价码绑定' },
        ],
        cards: [
          { title: '核对计费账户与发起工具', summary: '清晰展示发起请求的 API Key 前缀、客户端名称、目标工作流与输入单元数。', status: '待传入报价码' },
          { title: '拒绝零扣费保障', summary: '点击拒绝或超时未确认，该报价立即作废，不冻结也不扣除任何账户额度。', status: '零风险拦截' },
        ],
        primaryCta: { label: '前往控制台运行记录', path: '/console/runs/' },
        secondaryCta: { label: '管理 Key 单次上限', path: '/console/keys/' },
      },
      owned: {
        badge: '我的能力 · 治理总览',
        title: '已采用能力与七维就绪门禁总览',
        subtitle: '集中查看当前计费账户已启用的工作流、知识包与工具连接状态，并对未就绪门禁项执行一键修复。',
        metrics: [
          { label: '就绪核验维度', value: '7 维门禁' },
          { label: '工作区复用识别', value: '自动去重' },
          { label: '宿主挂载真源', value: '桌面端签名回执' },
        ],
        cards: [
          { title: '已挂载与可复用组件清单', summary: '自动识别工作区内置官方规则包与已连接只读数据源，避免重复配置。', status: '实时比对' },
          { title: '阻塞项可执行修复指引', summary: '每一项未通过门禁均明确标注阻塞原因、责任角色与直达修复入口。', status: '透明治理' },
        ],
        primaryCta: { label: '生成新接入计划', path: '/access/' },
        secondaryCta: { label: '核对权益与配额', path: '/entitlements/' },
      },
      access: {
        badge: '跨端安全配对协议',
        title: '桌面接入计划与宿主回执核验',
        subtitle: '冻结六维适用范围与组件差异快照，生成服务端签名短码唤起桌面端挂载，全程零 Cookie 或密钥明文夹带。',
        metrics: [
          { label: '快照签名算法', value: 'HMAC-SHA256' },
          { label: '唤醒凭证夹带', value: '0 敏感令牌' },
          { label: '回执颗粒度', value: '分项四态核验' },
        ],
        cards: [
          { title: '六维适用范围声明', summary: '按品牌、站点、渠道、商品、时间周期与营销活动精确收敛能力授权边界。', status: '最小权限' },
          { title: '桌面协议唤起与离线短码降级', summary: '支持一键唤起桌面客户端；若当前设备未安装，可复制短引用码在桌面端只读拉取验签。', status: '双通道配对' },
          { title: '宿主分项四态回执追踪', summary: '仅采信桌面端实测上报的成功、失败、处理中或待确认回执，部分受阻时保留已安全挂载组件。', status: '防伪造回执' },
        ],
        primaryCta: { label: '查看已采用能力', path: '/owned/' },
        secondaryCta: { label: '查看版本策略', path: '/version/' },
        mobileThumbSummary: '签名接入快照 · 零密钥外泄',
      },
      entitlements: {
        badge: '账户主体与额度透明账本',
        title: '权益、许可与计费边界核验',
        subtitle: '清晰区分个人账户与众妙之门企业共享池额度、试跑预留冻结额度及实际结算消耗。',
        metrics: [
          { label: '预留与实扣隔离', value: '独立分列' },
          { label: '多成员共享上限', value: '支持月度封顶' },
          { label: '跨标签页防串户', value: '乐观锁校验' },
        ],
        cards: [
          { title: '计费主体与角色权限核对', summary: '展示当前活跃账户类型、成员角色及企业敏感操作二次确认状态。', status: '同源同步' },
          { title: '试跑额度与正式额度抵扣顺序', summary: '优先抵扣工作流免费试跑单元，超出部分再按报价上限预留共享池 credits。', status: '优先免扣' },
        ],
        primaryCta: { label: '查看用量明细', path: '/console/usage/' },
        secondaryCta: { label: '管理 API Key 预算', path: '/console/keys/' },
      },
      version: {
        badge: '三层版本号与扩权守卫',
        title: '版本跟踪策略与升级差异核对',
        subtitle: '支持跟随推荐版本、扩展兼容或独立锁定三种策略；若新版本涉及权限或适用范围扩大，强制生成新接入计划人工确认。',
        metrics: [
          { label: '版本治理层级', value: '3 层版本号' },
          { label: '可选更新策略', value: '3 种模式' },
          { label: '扩权静默升级', value: '0 允许' },
        ],
        cards: [
          { title: '四维升级差异比对', summary: '升级前并排对比交付标准变更、依赖组件增减、权限等级变化与六维适用范围差异。', status: '差异高亮' },
          { title: '扩权自动拦截保护', summary: '凡检测到新版本请求更广的数据渠道或更高写权限，立即阻断静默切换并引导重新签发接入计划。', status: '安全门禁' },
        ],
        primaryCta: { label: '前往接入计划', path: '/access/' },
        secondaryCta: { label: '返回已采用总览', path: '/owned/' },
      },
      exit: {
        badge: '可逆卸载与共享依赖锁',
        title: '退出影响评估与六步安全卸载',
        subtitle: '按撤权即时失效、停在途触发器、未结义务对账、工作区卸载引用、终止许可、导出历史成果六步有序清退。',
        metrics: [
          { label: '标准退出步骤', value: '6 步状态机' },
          { label: '共享依赖保护', value: '占用锁检查' },
          { label: '历史合规成果', value: '支持归档导出' },
        ],
        cards: [
          { title: '跨方案共享依赖占用检查', summary: '若底层知识包或只读连接器仍被其他在用方案引用，自动保留共享组件并标注占用关系。', status: '防误删保护' },
          { title: '在途任务接续与未结对账', summary: '退出前核清在途预留额度与 72 小时待验收订单，确保账务零悬空。', status: '闭环清退' },
        ],
        primaryCta: { label: '返回已采用总览', path: '/owned/' },
        secondaryCta: { label: '导出运行记录', path: '/console/runs/' },
      },
      gap: {
        badge: '零私密数据需求提报',
        title: '能力缺口反馈与三态公开评估台账',
        subtitle: '智能分流未供给能力、未接通工作区与缺少测试样本三类诉求；内置前端实时敏感词检测与一键脱敏占位符替换。',
        metrics: [
          { label: '企业私密附件上传', value: '物理关闭' },
          { label: '请求防重幂等窗口', value: '24 小时' },
          { label: '公开台账评估状态', value: '3 态透明公示' },
        ],
        cards: [
          { title: '三路智能分流引导', summary: '若目录已有对应能力但未挂载或缺样本，直接引导前往接入计划或合成样例沙盒，免填冗余工单。', status: '即时分流' },
          { title: '实时隐私脱敏与弱网防重锁', summary: '自动识别商品编号、邮箱、手机号与密钥前缀并支持一键替换为脱敏占位符；弱网超时自动锁定原请求号核验回执。', status: '隐私护栏' },
          { title: '已采纳 · 评估中 · 明确不承接公开台账', summary: '对超出合规红线的需求公开披露明确不承接原因，建立清晰诚实的供给边界。', status: '公开透明' },
        ],
        primaryCta: { label: '先检索现有发现目录', path: '/' },
        secondaryCta: { label: '试用合成样例', path: '/trial/' },
      },
      device: {
        badge: 'OAuth 2.0 设备码授权',
        title: '外部 AI 工具设备码四步核验',
        subtitle: '核对终端显示的 8 位设备码、选择计费账户、设定工作流白名单与预算上限后完成安全授权。',
        metrics: [
          { label: '设备码格式', value: 'XXXX-9999' },
          { label: '授权码有效期', value: '15 分钟' },
          { label: '企业账户签发权限', value: '仅限账户所有者' },
        ],
        cards: [
          { title: '步骤 1-2 · 核对设备码与计费主体', summary: '校验终端发起的短码并确认归属计费账户；非企业所有者访问时清晰提示权限边界。', status: '防钓鱼核验' },
          { title: '步骤 3-4 · 设定封顶护栏并签发', summary: '限定可调用工作流范围、月度预算、单次运行上限及有效期，支持平滑轮换旧 Key。', status: '封顶保护' },
        ],
        primaryCta: { label: '管理已签发 API Key', path: '/console/keys/' },
        secondaryCta: { label: '查看远程接入指引', path: '/remote/' },
      },
      consoleOverview: {
        badge: '运行、验收与密钥治理中枢',
        title: '能力市场控制台',
        subtitle: '一站式管理网页与外部 MCP 工具发起的运行记录、72 小时待验收申诉、分维度用量账单及受限 API Key。',
        metrics: [
          { label: '单账户 API Key 容量', value: '20 把' },
          { label: '结果保留与导出期', value: '30 天' },
          { label: '验收与申诉保障期', value: '72 小时' },
        ],
        cards: [
          { title: '近期运行记录与状态追踪', summary: '按排队中、运行中、已交付、已取消与失败筛选全部任务，透明查看预留与实扣 credits。', status: '实时台账' },
          { title: '待验收结果与差错申诉', summary: '集中处理处于 72 小时申诉窗口内的交付报告，支持一键确认验收或提交复核材料。', status: '权益保障' },
          { title: '企业账户与账单中心联动', summary: '同源直跳主站账户资料、组织成员管理与共享额度充值页面。', status: '统一账户' },
        ],
        primaryCta: { label: '查看全部运行记录', path: '/console/runs/' },
        secondaryCta: { label: '管理 API Key', path: '/console/keys/' },
      },
      consoleRuns: {
        badge: '控制台 · 运行台账',
        title: '运行记录明细',
        subtitle: '按来源（网页 / 桌面端 / 外部工具）、工作流与状态检索每次执行的报价、预留、退回与实扣明细。',
        metrics: [
          { label: '支持筛选来源', value: '3 类通道' },
          { label: '失败或取消任务实扣', value: '0 credit' },
          { label: '单号溯源精度', value: '逐单可查' },
        ],
        cards: [
          { title: '预留非实扣透明标识', summary: '在途运行冻结的额度明确标为“预留中”，仅在合格交付后转为实扣，不合格部分即时退回。', status: '账目清晰' },
          { title: '失败零扣费快速重试', summary: '因上游超时或样本异常失败的运行单均免计费，并支持在原输入基础上重新询价。', status: '零损重试' },
        ],
        primaryCta: { label: '发起新远程运行', path: '/remote/' },
        secondaryCta: { label: '查看待验收列表', path: '/console/review/' },
      },
      consoleReview: {
        badge: '控制台 · 质量验收',
        title: '72 小时待验收与差错申诉',
        subtitle: '在交付后 72 小时内复核报告条款与样本结论；如遇明显判定偏差可提交补充说明与证据图片发起申诉。',
        metrics: [
          { label: '标准验收期', value: '72 小时' },
          { label: '单次申诉补充上限', value: '10 次' },
          { label: '人工复核承诺', value: '2 个工作日' },
        ],
        cards: [
          { title: '逐单验收倒计时提示', summary: '临近 24 小时截止的待验收运行单自动高亮提醒，支持主动确认验收或延长复核跟踪。', status: '准时提醒' },
          { title: '结构化申诉与退费闭环', summary: '核实属于系统漏判或异常计费的订单，按核定结果原路退回对应批次 credits。', status: '闭环保障' },
        ],
        primaryCta: { label: '返回运行记录', path: '/console/runs/' },
        secondaryCta: { label: '查看用量明细', path: '/console/usage/' },
      },
      consoleUsage: {
        badge: '控制台 · 计量核算',
        title: '用量与额度消耗明细',
        subtitle: '按自然月、工作流、API Key 与调用来源聚合统计有效交付单数、试跑抵扣量与共享池消耗。',
        metrics: [
          { label: '聚合统计维度', value: '4 维透视' },
          { label: '账户月预算护栏', value: '随时可调' },
          { label: '计费计量单位', value: 'credits' },
        ],
        cards: [
          { title: '按工作流与 API Key 拆账', summary: '清晰定位每把外部工具 Key 与每项工作流的真实产出消耗比。', status: '精细归因' },
          { title: '账户级月度总预算封顶', summary: '支持设置全账户 Store 月度消费上限，触顶自动拦截新运行预留，防止意外超支。', status: '预算封顶' },
        ],
        primaryCta: { label: '核对权益与许可', path: '/entitlements/' },
        secondaryCta: { label: '管理 API Key 预算', path: '/console/keys/' },
      },
      consoleKeys: {
        badge: '控制台 · 凭证安全',
        title: 'API Key 与月预算护栏管理',
        subtitle: '为每个外部 AI 工具签发独立受限密钥，服务端仅存哈希摘要；支持平滑轮换、即时吊销与单次上限封顶。',
        metrics: [
          { label: '单账户密钥上限', value: '20 把' },
          { label: '明文展示次数', value: '仅创建时 1 次' },
          { label: '密钥存储机制', value: 'SHA-256 单向哈希' },
        ],
        cards: [
          { title: '细粒度工作流白名单与双层限额', summary: '每把 Key 独立绑定允许调用的工作流列表、月度预算、单次上限与有效天数。', status: '最小授权' },
          { title: '无感平滑轮换与一键吊销', summary: '轮换新 Key 时可为旧 Key 保留短暂过渡窗口；一旦疑似泄露支持毫秒级永久吊销。', status: '零停机轮换' },
        ],
        primaryCta: { label: '设备码授权新工具', path: '/device/' },
        secondaryCta: { label: '查看 MCP 接入说明', path: '/remote/' },
      },
    } satisfies Record<RoutePageKey, RouteSectionSpec>,
  },
  en: {
    discover: {
      eyebrow: 'Full-Stack Commerce Capability Directory',
      title: 'Source Verifiable Capabilities Priced by Qualified Outcomes',
      subtitle: 'Explore workflows, specialist workbenches, atomic skills, official knowledge packs, extension packages, and governed tool services with transparent outcome pricing and non-chargeable safeguards.',
      statsTotalLabel: 'Standard Workflows & Capabilities',
      statsTrialLabel: 'Zero-Setup Synthetic Sample Trials',
      statsBillingLabel: 'Billing Standard',
      statsBillingValue: 'Charged Only on Qualified Deliverables',
      viewDetail: 'View Specification',
      trySample: 'Try Sample',
      compareDockHint: 'Compare up to 4 same-tier capabilities side by side across scope and non-chargeable rules',
      gapPromptTitle: 'Cannot find a capability matching your scenario?',
      gapPromptDesc: 'Submit a structured gap request or inspect the public evaluation ledger without uploading private store reports.',
      gapPromptCta: 'Go to Gap Feedback',
    },
    detail: {
      backToDiscover: '← Back to Discover',
      versionStandard: 'Capability Standard',
      versionRelease: 'Solution Release',
      versionEngine: 'Engine Interface',
      pricingHeading: 'Outcome Pricing & Zero-Charge Safeguards',
      trialQuotaLabel: 'Free Trial Allowance',
      trialUnitSuffix: 'synthetic or controlled units',
      notChargedTitle: 'Non-Chargeable Protection Boundary',
      notChargedDesc: 'Corrupted uploads, unsupported formats, cancelled runs, or runs unable to evaluate any rule automatically release reserved credits at 0 credit.',
      scopeHeading: '6-Dimension Applicable Scope (Brand · Market · Channel · Product · Period · Campaign)',
      gateHeading: '7-Dimension Readiness Gates & Workspace Reuse Check',
      gates: [
        { name: 'Desktop Workspace Mount', state: 'Access Plan Required' },
        { name: 'Account Role Authorization', state: 'Passed' },
        { name: '6-Dimension Scope Validation', state: 'Passed' },
        { name: 'Shared Credit Availability', state: 'Passed' },
        { name: 'Execution Engine Connectivity', state: 'Passed' },
        { name: 'Public Data Compliance Check', state: 'Passed' },
        { name: 'Runtime Availability', state: 'Sample Trial & Controlled Run Ready' },
      ],
      ctaTrial: 'Run Synthetic Sample',
      ctaAccess: 'Create Desktop Access Plan',
      ctaRemote: 'Web or Remote Run',
    },
    pages: {
      trial: {
        badge: 'Zero-Setup Sandbox Verification',
        title: 'Standard Synthetic Samples & Controlled Trials',
        subtitle: 'Inspect complete deliverable structures and clause citations using built-in synthetic storefront benchmarks without connecting live seller accounts.',
        metrics: [
          { label: 'Synthetic Tenant Sandboxes', value: '2' },
          { label: 'Synthetic Commerce Instances', value: '3' },
          { label: 'Sample Preview Cost', value: '0 credit' },
        ],
        cards: [
          { title: 'Nursery & Home Visual Compliance Sample', summary: 'Demonstrates compliant, clause-cited non-compliant, and honest undetermined benchmark deliverables.', status: 'Ready to Inspect' },
          { title: 'Dual-Channel Ad Attribution Variance Sample', summary: 'Simulates seasonal spend and conversion shifts with read-only diagnostic recommendations.', status: 'Ready to Inspect' },
          { title: 'Small Appliance Public Review Proxy Sample', summary: 'Illustrates proxy recommendation intervals and verbatim review evidence tracing.', status: 'Ready to Inspect' },
        ],
        primaryCta: { label: 'Switch to Remote Run', path: '/en/remote/' },
        secondaryCta: { label: 'Browse All Capabilities', path: '/en/' },
        mobileThumbSummary: 'Synthetic Sandbox · 0 credit',
      },
      remote: {
        badge: 'Direct Web Upload & External AI Tool Gateway',
        title: 'Remote Run & One-Line MCP Integration',
        subtitle: 'Executes in standalone mode by default under a locked pre-run quote; optionally bind an existing matter reference after delivery for independent recipient acceptance.',
        metrics: [
          { label: 'Quote Lock Validity', value: '30 min' },
          { label: 'Acceptance & Appeal Window', value: '72 hours' },
          { label: 'Default Per-Run Key Cap', value: '500 credits' },
        ],
        cards: [
          { title: '6-Step Controlled Web Execution', summary: 'Upload inputs → Lock max quote → Reserve credits & run → Inspect deliverables → Accept or appeal within 72 hours.', status: 'Same-Origin Guarded' },
          { title: 'Separate Stop-Run & Credit-Release Accounting', summary: 'When stopping an active run, remote cancellation confirmation and unused credit release are reconciled independently.', status: 'Dual-Ledger Verified' },
          { title: 'External AI Tool Remote MCP Gateway', summary: 'Issue scoped API keys via OAuth device flow to invoke authorized workflows safely from external assistants.', status: '11 Governed Tools' },
        ],
        primaryCta: { label: 'Open Web Run Desk', path: '/en/run/' },
        secondaryCta: { label: 'Manage API Keys', path: '/en/console/keys/' },
        mobileThumbSummary: 'Quote-locked execution · 72h acceptance',
      },
      run: {
        badge: '6-Step Execution & 72-Hour Acceptance Flow',
        title: 'Web Workflow Run & Deliverable Acceptance',
        subtitle: 'Track input validation, locked quotes, live execution state, deliverable anatomy, and the 72-hour appeal protection window.',
        metrics: [
          { label: 'Single File Upload Limit', value: '20 MB' },
          { label: 'Credit Settlement Trigger', value: 'Qualified Delivery Only' },
          { label: 'Appeal SLA', value: '2 Business Days' },
        ],
        cards: [
          { title: 'Steps 1-2 · Input Check & Quote Freeze', summary: 'Fixes maximum reserved credits and free trial deductions upfront before execution starts.', status: 'Awaiting Input' },
          { title: 'Steps 3-4 · Live Progress & Safe Stop', summary: 'Request stop anytime; unqualified or cancelled units release reserved credits automatically.', status: 'Live Sync' },
          { title: 'Steps 5-6 · Acceptance & Appeal Filing', summary: 'Accept results or file evidence-backed appeals within 72 hours, with optional post-delivery matter linking.', status: 'Protected' },
        ],
        primaryCta: { label: 'View Run History', path: '/en/console/runs/' },
        secondaryCta: { label: 'Back to Remote Run', path: '/en/remote/' },
        mobileThumbSummary: '72-hour acceptance & appeal protection',
      },
      confirm: {
        badge: 'Manual Review for High-Value Quotes',
        title: 'Over-Cap Quote Web Confirmation',
        subtitle: 'Quotes exceeding an API key per-run auto-approval cap require an authorized account member to review and confirm here before credits are reserved.',
        metrics: [
          { label: 'Confirmation Window', value: '30 min' },
          { label: 'Charge Before Approval', value: '0 credit' },
          { label: 'Replay Protection', value: 'Single-Use Quote Code' },
        ],
        cards: [
          { title: 'Verify Billing Account & Initiating Tool', summary: 'Displays the requesting API key prefix, client tool name, target workflow, and unit breakdown.', status: 'Awaiting Quote Code' },
          { title: 'Zero-Charge Rejection Guarantee', summary: 'Rejecting or letting a quote expire voids it immediately with zero credits held or charged.', status: 'Zero-Risk Gate' },
        ],
        primaryCta: { label: 'Go to Console Runs', path: '/en/console/runs/' },
        secondaryCta: { label: 'Adjust Key Per-Run Cap', path: '/en/console/keys/' },
      },
      owned: {
        badge: 'My Capabilities · Governance Overview',
        title: 'Adopted Capabilities & 7-Dimension Readiness',
        subtitle: 'Monitor active workflows, knowledge packs, and connector health across your billing account with actionable one-click remediation.',
        metrics: [
          { label: 'Readiness Dimensions', value: '7 Gates' },
          { label: 'Workspace Reuse Detection', value: 'Auto-Deduplicated' },
          { label: 'Mount Source of Truth', value: 'Signed Host Receipt' },
        ],
        cards: [
          { title: 'Mounted & Reusable Workspace Assets', summary: 'Automatically detects built-in compliance packs and read-only connectors already active in your workspace.', status: 'Live Diff' },
          { title: 'Actionable Blocker Remediation', summary: 'Every blocked readiness gate clearly specifies the blocker reason, responsible role, and direct fix route.', status: 'Transparent' },
        ],
        primaryCta: { label: 'Create Access Plan', path: '/en/access/' },
        secondaryCta: { label: 'Check Entitlements', path: '/en/entitlements/' },
      },
      access: {
        badge: 'Cross-Surface Signed Pairing Protocol',
        title: 'Desktop Access Plan & Host Receipt Verification',
        subtitle: 'Freeze a signed 6-dimension scope and component diff snapshot to pair with the desktop client using short reference codes and zero embedded credentials.',
        metrics: [
          { label: 'Snapshot Signature', value: 'HMAC-SHA256' },
          { label: 'Embedded Secrets in URI', value: '0 Tokens' },
          { label: 'Receipt Granularity', value: '4-State Itemized' },
        ],
        cards: [
          { title: '6-Dimension Applicable Scope Declaration', summary: 'Constrain capability permissions across brand, market, channel, product, time period, and campaign.', status: 'Least Privilege' },
          { title: 'Desktop URI Launch & Offline Code Fallback', summary: 'Launch the desktop app directly or paste the signed short plan code offline for signature verification.', status: 'Dual-Channel' },
          { title: '4-State Host Receipt Tracking', summary: 'Trusts only authenticated desktop host receipts (succeeded, failed, pending, unknown), preserving safe mounts on partial blocks.', status: 'Tamper-Evident' },
        ],
        primaryCta: { label: 'View Adopted Capabilities', path: '/en/owned/' },
        secondaryCta: { label: 'Review Version Policy', path: '/en/version/' },
        mobileThumbSummary: 'Signed Access Snapshot · Zero Secret Leak',
      },
      entitlements: {
        badge: 'Billing Entity & Transparent Credit Ledger',
        title: 'Entitlements, Licenses & Billing Boundaries',
        subtitle: 'Clearly separates personal versus enterprise shared credit pools, active trial allowances, in-flight reservations, and settled charges.',
        metrics: [
          { label: 'Reserved vs Settled Split', value: 'Explicit' },
          { label: 'Shared Member Caps', value: 'Monthly Guardrails' },
          { label: 'Cross-Tab Tenant Lock', value: 'Optimistic Guard' },
        ],
        cards: [
          { title: 'Billing Entity & Role Verification', summary: 'Displays active billing account type, member role, and sensitive enterprise confirmation status.', status: 'Same-Origin Sync' },
          { title: 'Trial-First Credit Deduction Order', summary: 'Applies free workflow trial units first before reserving credits from the shared account balance.', status: 'Trial First' },
        ],
        primaryCta: { label: 'View Usage Ledger', path: '/en/console/usage/' },
        secondaryCta: { label: 'Manage API Key Budgets', path: '/en/console/keys/' },
      },
      version: {
        badge: '3-Tier Versioning & Privilege-Expansion Guard',
        title: 'Version Policy & Upgrade Diff Inspection',
        subtitle: 'Choose Follow, Extend, or Independent pinning; any update expanding permissions or 6-dimension scope requires a new signed Access Plan.',
        metrics: [
          { label: 'Version Governance Tiers', value: '3 Tiers' },
          { label: 'Update Policies', value: '3 Modes' },
          { label: 'Silent Privilege Expansion', value: '0 Allowed' },
        ],
        cards: [
          { title: '4-Dimension Upgrade Diff Matrix', summary: 'Compare deliverable standard changes, dependency deltas, permission tiers, and 6-dimension scope shifts side by side.', status: 'Diff Highlighted' },
          { title: 'Automatic Scope-Expansion Interception', summary: 'Blocks silent switching whenever a target version requests broader channels or higher write privileges.', status: 'Hard Gate' },
        ],
        primaryCta: { label: 'Go to Access Plan', path: '/en/access/' },
        secondaryCta: { label: 'Back to Adopted Overview', path: '/en/owned/' },
      },
      exit: {
        badge: 'Reversible Unmount & Shared Dependency Locks',
        title: 'Exit Impact Assessment & 6-Step Safe Uninstall',
        subtitle: 'Execute revocation, trigger halt, obligation reconciliation, workspace unmount, license termination, and compliant archive export in six deterministic steps.',
        metrics: [
          { label: 'Deterministic Exit Steps', value: '6 Steps' },
          { label: 'Shared Dependency Guard', value: 'Lock Checked' },
          { label: 'Historical Deliverables', value: 'Exportable' },
        ],
        cards: [
          { title: 'Cross-Capability Shared Dependency Lock Check', summary: 'Preserves underlying knowledge packs or read-only connectors still referenced by other active capabilities.', status: 'Safe Retention' },
          { title: 'In-Flight Handoff & Obligation Settlement', summary: 'Reconciles active reservations and 72-hour review items before finalizing capability exit.', status: 'Clean Closure' },
        ],
        primaryCta: { label: 'Back to Adopted Overview', path: '/en/owned/' },
        secondaryCta: { label: 'Export Run History', path: '/en/console/runs/' },
      },
      gap: {
        badge: 'Zero-Private-Data Requirement Submission',
        title: 'Capability Gap Feedback & 3-State Public Ledger',
        subtitle: 'Triages unsupplied capabilities, unconnected workspaces, and missing test inputs with real-time sensitive token redaction and weak-network idempotency.',
        metrics: [
          { label: 'Enterprise File Attachment', value: 'Disabled' },
          { label: 'Idempotency Dedupe Window', value: '24 Hours' },
          { label: 'Public Ledger States', value: '3 States' },
        ],
        cards: [
          { title: 'Three-Way Smart Triage', summary: 'Routes unconnected or sample-needed cases directly to Access Plan or Synthetic Trial without filing redundant tickets.', status: 'Instant Triage' },
          { title: 'Live Redaction & Timeout Idempotency Lock', summary: 'Detects marketplace product IDs, emails, phone numbers, and secret prefixes with one-click placeholder replacement and frozen request-ID recovery.', status: 'Privacy Guard' },
          { title: 'Accepted · Evaluating · Not Undertaken Ledger', summary: 'Publishes explicit boundary reasons whenever a request falls outside compliant public-data rules.', status: 'Transparent' },
        ],
        primaryCta: { label: 'Search Discover Directory', path: '/en/' },
        secondaryCta: { label: 'Try Synthetic Samples', path: '/en/trial/' },
      },
      device: {
        badge: 'OAuth 2.0 Device Authorization Grant',
        title: '4-Step Device Code Verification for External Tools',
        subtitle: 'Verify the 8-character code displayed in your CLI or AI assistant, select a billing account, and lock workflow and budget caps.',
        metrics: [
          { label: 'User Code Format', value: 'XXXX-9999' },
          { label: 'Code Expiration', value: '15 min' },
          { label: 'Enterprise Issuance Role', value: 'Account Owner Only' },
        ],
        cards: [
          { title: 'Steps 1-2 · Verify Code & Billing Entity', summary: 'Confirm the device code and active account; non-owners on enterprise accounts receive clear permission guidance.', status: 'Anti-Phishing' },
          { title: 'Steps 3-4 · Lock Spend Caps & Issue Key', summary: 'Restrict allowed workflows, monthly budget, per-run cap, and validity window with optional key rotation.', status: 'Cap Enforced' },
        ],
        primaryCta: { label: 'Manage Issued API Keys', path: '/en/console/keys/' },
        secondaryCta: { label: 'View Remote MCP Guide', path: '/en/remote/' },
      },
      consoleOverview: {
        badge: 'Runs, Acceptance & Key Governance Hub',
        title: 'Capability Store Console',
        subtitle: 'Manage web and remote MCP runs, 72-hour deliverable reviews and appeals, multi-dimensional usage ledgers, and scoped API keys.',
        metrics: [
          { label: 'Max API Keys per Account', value: '20 Keys' },
          { label: 'Deliverable Retention', value: '30 Days' },
          { label: 'Acceptance & Appeal Window', value: '72 Hours' },
        ],
        cards: [
          { title: 'Recent Runs & Live Settlement Status', summary: 'Filter queued, running, delivered, cancelled, and failed runs with separate reserved versus settled credits.', status: 'Live Ledger' },
          { title: 'Pending Reviews & Quality Appeals', summary: 'Process deliverables within their 72-hour review window to confirm acceptance or file evidence-backed appeals.', status: 'Protected' },
          { title: 'Unified Enterprise & Billing Navigation', summary: 'Jump seamlessly across same-origin organization settings, member limits, and credit top-up pages.', status: 'Same-Origin' },
        ],
        primaryCta: { label: 'View All Run Records', path: '/en/console/runs/' },
        secondaryCta: { label: 'Manage API Keys', path: '/en/console/keys/' },
      },
      consoleRuns: {
        badge: 'Console · Execution Ledger',
        title: 'Run History & Credit Reconciliation',
        subtitle: 'Filter every execution across web, desktop, and external tools with itemized quote locks, reservations, refunds, and settled credits.',
        metrics: [
          { label: 'Supported Channels', value: '3 Sources' },
          { label: 'Failed or Cancelled Charge', value: '0 credit' },
          { label: 'Audit Granularity', value: 'Per Run ID' },
        ],
        cards: [
          { title: 'Explicit Reserved vs Settled Indicators', summary: 'In-flight holds are clearly labeled as reserved and only convert to settled credits upon qualified delivery.', status: 'Clear Accounting' },
          { title: 'Zero-Charge Failure Retry', summary: 'Runs aborted due to upstream timeouts or invalid inputs incur 0 credit and can re-quote cleanly.', status: 'Lossless Retry' },
        ],
        primaryCta: { label: 'Start New Remote Run', path: '/en/remote/' },
        secondaryCta: { label: 'Open Review Queue', path: '/en/console/review/' },
      },
      consoleReview: {
        badge: 'Console · Quality Acceptance',
        title: '72-Hour Deliverable Review & Appeals',
        subtitle: 'Inspect clause citations and sample verdicts within 72 hours of delivery, or submit supplementary evidence for 2-business-day review.',
        metrics: [
          { label: 'Acceptance Window', value: '72 Hours' },
          { label: 'Max Evidence Supplements', value: '10 Updates' },
          { label: 'Review Response SLA', value: '2 Business Days' },
        ],
        cards: [
          { title: 'Countdown Alerts for Expiring Reviews', summary: 'Highlights runs approaching their final 24-hour review deadline so teams never miss an appeal window.', status: 'Timely Alerts' },
          { title: 'Structured Appeal & Credit Refund Loop', summary: 'Confirmed system misjudgments return settled credits directly back to their originating credit batches.', status: 'Closed Loop' },
        ],
        primaryCta: { label: 'Back to Run History', path: '/en/console/runs/' },
        secondaryCta: { label: 'Inspect Usage Ledger', path: '/en/console/usage/' },
      },
      consoleUsage: {
        badge: 'Console · Metering & Budgets',
        title: 'Usage Breakdown & Credit Consumption',
        subtitle: 'Aggregate qualified units, free trial deductions, and shared pool usage across calendar month, workflow, API key, and source.',
        metrics: [
          { label: 'Aggregation Dimensions', value: '4 Pivots' },
          { label: 'Account Monthly Cap', value: 'Configurable' },
          { label: 'Metering Unit', value: 'credits' },
        ],
        cards: [
          { title: 'Per-Workflow & Per-Key Cost Attribution', summary: 'Track exact deliverable throughput and credit consumption for every external tool key.', status: 'Granular' },
          { title: 'Account-Wide Monthly Spend Ceiling', summary: 'Set an optional monthly Store ceiling that halts new credit reservations before overspending occurs.', status: 'Hard Ceiling' },
        ],
        primaryCta: { label: 'Verify Entitlements', path: '/en/entitlements/' },
        secondaryCta: { label: 'Manage API Key Caps', path: '/en/console/keys/' },
      },
      consoleKeys: {
        badge: 'Console · Credential Security',
        title: 'API Keys & Monthly Budget Guardrails',
        subtitle: 'Issue dedicated scoped keys per external AI tool; only SHA-256 digests are persisted, with smooth rotation and instant revocation.',
        metrics: [
          { label: 'Max Keys per Account', value: '20 Keys' },
          { label: 'Plaintext Display', value: 'Once at Creation' },
          { label: 'Storage Mechanism', value: 'SHA-256 Digest' },
        ],
        cards: [
          { title: 'Workflow Allowlists & Dual Spend Caps', summary: 'Bind each key to explicit allowed workflows, monthly budget, per-run cap, and expiration days.', status: 'Least Privilege' },
          { title: 'Zero-Downtime Rotation & Instant Revoke', summary: 'Rotate keys with a controlled grace window or revoke compromised credentials immediately.', status: 'Zero Downtime' },
        ],
        primaryCta: { label: 'Authorize via Device Code', path: '/en/device/' },
        secondaryCta: { label: 'Read MCP Setup Guide', path: '/en/remote/' },
      },
    } satisfies Record<RoutePageKey, RouteSectionSpec>,
  },
});
