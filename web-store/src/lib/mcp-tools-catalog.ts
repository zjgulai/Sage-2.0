/**
 * Single-source MCP tool catalog aligned with backend/store_mcp.py:TOOLS.
 *
 * Every tool name, order, read-only tier and Chinese description mirrors the
 * backend tuple verbatim so the public developer docs never drift from what
 * /mcp/v1 actually exposes. `sage_provide_input` is currently a backend stub:
 * it stays in MCP_TOOLS_CATALOG (11 tools, single-source parity) but is marked
 * hidden/stub and excluded from PUBLIC_MCP_TOOLS_CATALOG until Slice B wires it.
 */

export interface McpToolCatalogItem {
  readonly toolName: string;
  readonly actionTier: 'L0' | 'L1';
  readonly billingRuleZh: string;
  readonly billingRuleEn: string;
  readonly summaryZh: string;
  readonly summaryEn: string;
  /** True when the backend exposes the tool but it is a stub not yet sold publicly. */
  readonly stub: boolean;
  /** False for hidden stubs; the public docs panel filters these out. */
  readonly publicVisible: boolean;
  readonly hiddenNoteZh?: string;
  readonly hiddenNoteEn?: string;
}

/** Backward-compatible alias for existing runtime-console-data consumers. */
export type McpToolRowDto = McpToolCatalogItem;

export const MCP_TOOLS_CATALOG: readonly McpToolCatalogItem[] = [
  {
    toolName: 'sage_search',
    actionTier: 'L0',
    billingRuleZh: '0 credit · 只读检索',
    billingRuleEn: '0 credit · Read-only search',
    summaryZh:
      '找当前 Key 可用的工作流；include_market 为 true 时列出全市场工作流。返回编号、名称、结果单位、单价、状态和是否可用。',
    summaryEn:
      'Find workflows available to this key (or the whole market with include_market=true), returning slug, name, unit, price, status and availability.',
    stub: false,
    publicVisible: true,
  },
  {
    toolName: 'sage_describe',
    actionTier: 'L0',
    billingRuleZh: '0 credit · 只读规格',
    billingRuleEn: '0 credit · Read-only spec',
    summaryZh:
      '读一个工作流的输入要求、交付物、结果单位、不收费情形和申诉规则。',
    summaryEn:
      'Read a workflow\u2019s input requirements, deliverables, result unit, not-charged rules and appeal policy.',
    stub: false,
    publicVisible: true,
  },
  {
    toolName: 'sage_upload',
    actionTier: 'L1',
    billingRuleZh: '0 credit · 上传输入或申诉附件',
    billingRuleEn: '0 credit · Upload input or appeal file',
    summaryZh:
      '上传一张图片（png、jpg、webp；输入图单张小于 20 MB，申诉附图单张不超过 5 MB），返回文件编号。',
    summaryEn:
      'Upload one image (png, jpg, webp; input under 20 MB, appeal attachments up to 5 MB) and return a file ID.',
    stub: false,
    publicVisible: true,
  },
  {
    toolName: 'sage_quote',
    actionTier: 'L1',
    billingRuleZh: '0 credit · 运行前固定报价',
    billingRuleEn: '0 credit · Fixed pre-run quote',
    summaryZh:
      '运行前报价：返回报价编号、预计消耗、上限和有效期；超出单次上限时返回网页确认链接。必须把费用告诉用户并得到同意。',
    summaryEn:
      'Quote before running: returns quote ID, estimated and maximum credits, and expiry; over-cap quotes return a web confirmation link. Always get user consent first.',
    stub: false,
    publicVisible: true,
  },
  {
    toolName: 'sage_run',
    actionTier: 'L1',
    billingRuleZh: '冻结预留 credits · 按交付结果结算',
    billingRuleEn: 'Reserves credits · Settled per delivered outcome',
    summaryZh: '按报价发起运行。同一幂等键 24 小时内重复调用返回同一运行。',
    summaryEn:
      'Start a run from a quote. Repeating the same idempotency key within 24 hours returns the same run.',
    stub: false,
    publicVisible: true,
  },
  {
    toolName: 'sage_provide_input',
    actionTier: 'L1',
    billingRuleZh: '0 credit · 空桩（暂未对外开放）',
    billingRuleEn: '0 credit · Stub (not publicly enabled yet)',
    summaryZh: '运行需要补充输入时（NEED_INPUT），提交用户的回答后继续运行。',
    summaryEn:
      'Submit user answers when a run returns NEED_INPUT and continue the run.',
    stub: true,
    publicVisible: false,
    hiddenNoteZh: '空桩工具：后端已声明但暂未对外开放，公开文档列表隐藏。',
    hiddenNoteEn:
      'Stub tool: declared by the backend but not publicly enabled; hidden from the public docs list.',
  },
  {
    toolName: 'sage_get_run',
    actionTier: 'L0',
    billingRuleZh: '0 credit · 状态与交付物查询',
    billingRuleEn: '0 credit · Status and deliverables',
    summaryZh: '查运行状态，取交付物、实际扣的 credits 和申诉截止时间。',
    summaryEn:
      'Check run status and fetch deliverables, actual credits charged and appeal deadline.',
    stub: false,
    publicVisible: true,
  },
  {
    toolName: 'sage_accept',
    actionTier: 'L1',
    billingRuleZh: '0 credit · 验收确认',
    billingRuleEn: '0 credit · Acceptance confirmation',
    summaryZh: '用户确认验收，提前结束申诉期。',
    summaryEn:
      'Confirm acceptance on behalf of the user and end the appeal window early.',
    stub: false,
    publicVisible: true,
  },
  {
    toolName: 'sage_appeal',
    actionTier: 'L1',
    billingRuleZh: '0 credit · 申诉成立退回额度',
    billingRuleEn: '0 credit · Refund when appeal is upheld',
    summaryZh: '对交付结果提交申诉。',
    summaryEn: 'File an appeal against a delivered outcome.',
    stub: false,
    publicVisible: true,
  },
  {
    toolName: 'sage_balance',
    actionTier: 'L0',
    billingRuleZh: '0 credit · 额度查询',
    billingRuleEn: '0 credit · Balance lookup',
    summaryZh: '查账户可用 credits、账户本月总预算、这把 Key 的本月预算和单次上限。',
    summaryEn:
      'Check available credits, the account monthly cap, and this key\u2019s monthly budget and per-run cap.',
    stub: false,
    publicVisible: true,
  },
  {
    toolName: 'sage_ad_diagnosis',
    actionTier: 'L1',
    billingRuleZh: '按报价结算 · 只读调整建议',
    billingRuleEn: 'Quoted billing · Read-only recommendations',
    summaryZh:
      '广告诊断工作流：支持报价并通过 sage_run 运行，产出问题清单与只读调整建议（不直接改出价或预算）。',
    summaryEn:
      'Ad diagnosis workflow: quote and run through sage_run to produce issue lists and read-only optimization advice (never edits bids or budgets).',
    stub: false,
    publicVisible: true,
  },
] as const;

/** Public developer docs show only non-stub tools (currently 10 of 11). */
export const PUBLIC_MCP_TOOLS_CATALOG: readonly McpToolCatalogItem[] =
  MCP_TOOLS_CATALOG.filter((tool) => tool.publicVisible && !tool.stub);
