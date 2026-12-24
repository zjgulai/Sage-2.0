'use client';

import React, { useEffect, useState } from 'react';
import { BlueprintInspector } from '@internal/components/BlueprintInspector';
import {
  areAllFiveHardGatesPassed,
  evaluateSeparationOfDuties,
  validateFinalDecisionAction,
  type FinalVerdictChoice,
  type HardGateKey,
  type HardGateStatus,
  type OfficialReviewRecordDto,
} from '@internal/lib/review-sod';
import {
  applyGateDraftStatuses,
  buildVerifyGatesChecklist,
  describeInternalApiError,
  fetchInternalReviews,
  HARD_GATE_METADATA,
  submitInternalDecision,
  submitInternalVerify,
  type InternalStaffIdentity,
} from '@internal/lib/review-api-mapper';
import { Numeric } from '@/components/ui/Numeric';
import { HairlineCard, StatusBadge } from '@/components/ui/Primitives';

export function OfficialReviewDesk(): React.JSX.Element {
  const [records, setRecords] = useState<readonly OfficialReviewRecordDto[]>([]);
  const [selectedReviewNumber, setSelectedReviewNumber] = useState<string | null>(null);
  const [currentStaff, setCurrentStaff] = useState<InternalStaffIdentity | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [gateDrafts, setGateDrafts] = useState<
    Readonly<Record<string, Partial<Record<HardGateKey, HardGateStatus>>>>
  >({});
  const [pureSellerPreview, setPureSellerPreview] = useState(false);
  const [decisionChoice, setDecisionChoice] = useState<FinalVerdictChoice>('publish');
  const [decisionReasonInput, setDecisionReasonInput] = useState('');
  const [submittingVerify, setSubmittingVerify] = useState(false);
  const [submittingDecision, setSubmittingDecision] = useState(false);
  const [feedbackBanner, setFeedbackBanner] = useState<{
    readonly tone: 'success' | 'warning' | 'error';
    readonly text: string;
  } | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setLoadError(null);
    void fetchInternalReviews()
      .then((res) => {
        if (!active) {
          return;
        }
        setCurrentStaff(res.currentStaff);
        setRecords(res.items);
        setSelectedReviewNumber(res.items[0]?.reviewNumber ?? null);
        setGateDrafts({});
        setLoading(false);
      })
      .catch((error: unknown) => {
        if (!active) {
          return;
        }
        setCurrentStaff(null);
        setRecords([]);
        setSelectedReviewNumber(null);
        setGateDrafts({});
        setLoadError(describeInternalApiError(error, '无法加载内部评审列表'));
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const currentRecord =
    records.find((rec) => rec.reviewNumber === selectedReviewNumber) ??
    records[0] ??
    null;

  const sod = currentRecord
    ? evaluateSeparationOfDuties(currentStaff?.userId ?? null, currentRecord)
    : null;

  const draftStatusesForRecord = currentRecord
    ? (gateDrafts[currentRecord.reviewNumber] ?? {})
    : {};
  const effectiveGates = currentRecord
    ? applyGateDraftStatuses(currentRecord.gates, draftStatusesForRecord)
    : null;
  const allGatesPassed = effectiveGates
    ? areAllFiveHardGatesPassed(effectiveGates)
    : false;

  const updateGateStatus = (
    gateKey: HardGateKey,
    nextStatus: HardGateStatus,
  ): void => {
    if (!currentRecord || !sod?.canVerify || submittingVerify) {
      return;
    }
    const reviewNumber = currentRecord.reviewNumber;
    setGateDrafts((prev) => ({
      ...prev,
      [reviewNumber]: {
        ...(prev[reviewNumber] ?? {}),
        [gateKey]: nextStatus,
      },
    }));
    setFeedbackBanner(null);
  };

  const handleIndependentVerifySubmit = async (): Promise<void> => {
    if (!currentRecord) {
      return;
    }
    if (!currentStaff) {
      setFeedbackBanner({
        tone: 'error',
        text: '未检测到内部授权员工身份，无法提交独立验收签字。',
      });
      return;
    }
    if (!sod?.canVerify) {
      setFeedbackBanner({
        tone: 'error',
        text: sod?.verifyBlockedMessage ?? '三权分离互斥锁定：当前员工不可自验。',
      });
      return;
    }

    setSubmittingVerify(true);
    setFeedbackBanner(null);
    try {
      const gatesPayload = buildVerifyGatesChecklist(
        currentRecord.gates,
        draftStatusesForRecord,
      );
      const updatedReview = await submitInternalVerify(
        currentRecord.reviewNumber,
        gatesPayload,
      );
      setRecords((prev) =>
        prev.map((rec) =>
          rec.reviewNumber === currentRecord.reviewNumber
            ? updatedReview
            : rec,
        ),
      );
      setGateDrafts((prev) => {
        const next = { ...prev };
        delete next[currentRecord.reviewNumber];
        return next;
      });
      const verifierLabel =
        updatedReview.verifiedByName ?? currentStaff.displayName;
      setFeedbackBanner({
        tone: updatedReview.state === 'verified_ready' ? 'success' : 'warning',
        text:
          updatedReview.state === 'verified_ready'
            ? `独立验收签字已按服务端回执记录（验收人：${verifierLabel}），已解锁有权发布方终裁工位。`
            : '核验结果已按服务端回执保存，但仍有硬门未达通过，维持待复核状态。',
      });
    } catch (error) {
      setFeedbackBanner({
        tone: 'error',
        text: describeInternalApiError(
          error,
          '独立验收提交失败，本地状态未推进',
        ),
      });
    } finally {
      setSubmittingVerify(false);
    }
  };

  const handleFinalDecisionSubmit = async (): Promise<void> => {
    if (!currentRecord) {
      return;
    }
    if (!currentStaff) {
      setFeedbackBanner({
        tone: 'error',
        text: '未检测到内部授权员工身份，无法提交终裁。',
      });
      return;
    }
    const check = validateFinalDecisionAction(
      currentStaff.userId,
      currentRecord,
      decisionChoice,
      decisionReasonInput,
    );
    if (!check.allowed) {
      setFeedbackBanner({
        tone: 'error',
        text: check.errorMessage ?? '终裁校验未通过。',
      });
      return;
    }

    setSubmittingDecision(true);
    setFeedbackBanner(null);
    const trimmedReason = decisionReasonInput.trim();
    try {
      const updatedReview = await submitInternalDecision(
        currentRecord.reviewNumber,
        {
          verdict: decisionChoice,
          decision_reason:
            decisionChoice === 'publish' ? '' : trimmedReason,
          boundary_reason:
            decisionChoice === 'not_undertaken' ? trimmedReason : '',
        },
      );
      setRecords((prev) =>
        prev.map((rec) =>
          rec.reviewNumber === currentRecord.reviewNumber
            ? updatedReview
            : rec,
        ),
      );
      setGateDrafts((prev) => {
        const next = { ...prev };
        delete next[currentRecord.reviewNumber];
        return next;
      });
      setDecisionReasonInput('');

      const verdictLabel =
        updatedReview.state === 'publish'
          ? '已按服务端回执签发官方发布'
          : updatedReview.state === 'return_for_revision'
            ? '已按服务端回执退回补充剥离或补测'
            : updatedReview.state === 'not_undertaken'
              ? '已按服务端回执明确不承接归档拒因'
              : `已记录终裁状态：${updatedReview.state}`;

      setFeedbackBanner({
        tone: 'success',
        text: `${verdictLabel}（终裁人：${updatedReview.decidedByName ?? currentStaff.displayName}）。`,
      });
    } catch (error) {
      setFeedbackBanner({
        tone: 'error',
        text: describeInternalApiError(
          error,
          '终裁提交失败，本地状态未推进',
        ),
      });
    } finally {
      setSubmittingDecision(false);
    }
  };

  const staffDisplayText = loading
    ? '正在校验当前登录员工身份…'
    : currentStaff
      ? `${currentStaff.displayName} (${currentStaff.userId})`
      : '未检测到内部授权员工身份';

  return (
    <div className="flex min-h-dvh flex-col bg-surface text-on-surface">
      {/* 32px Collapsible Blueprint Inspector Bar */}
      <BlueprintInspector
        standardVersion={currentRecord?.capabilityStandardVersion ?? '—'}
        pureSellerPreview={pureSellerPreview}
        onTogglePureSellerPreview={() => setPureSellerPreview((p) => !p)}
      />

      {/* Dedicated Internal Header — Completely Decoupled from Public 5-Pillar Navigation */}
      <header className="liquid-glass-header sticky top-0 z-30">
        <div className="mx-auto flex min-h-[56px] max-w-[1360px] flex-wrap items-center justify-between gap-3 px-4 py-2.5 sm:px-10 lg:px-14">
          <div className="flex items-center gap-2.5">
            <span className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-hero-surface font-mono text-xs font-bold text-hero-text">
              IN
            </span>
            <span className="text-xs font-semibold tracking-tight text-on-surface sm:text-sm">
              Sage Store · 内部供给评审台（非公开路由 · 仅限制作/独验/发布角色访问）
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-on-surface-muted">当前登录员工身份:</span>
            <div className="flex min-h-[34px] items-center rounded-full border border-border bg-surface-soft px-3 text-xs font-medium text-on-surface">
              {staffDisplayText}
            </div>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[1360px] flex-1 space-y-6 px-4 py-6 sm:px-10 lg:px-14">
        {/* Candidate Selector Strip */}
        {records.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            {records.map((rec) => {
              const active = rec.reviewNumber === currentRecord?.reviewNumber;
              return (
                <button
                  key={rec.reviewNumber}
                  type="button"
                  onClick={() => {
                    setSelectedReviewNumber(rec.reviewNumber);
                    setDecisionReasonInput('');
                    setFeedbackBanner(null);
                  }}
                  className={`spring-transition inline-flex min-h-[38px] items-center gap-2 rounded-full border px-4 py-1.5 text-xs font-medium tabular-nums ${
                    active
                      ? 'border-primary bg-surface-tint text-primary-text'
                      : 'border-border bg-surface text-on-surface-muted hover:text-on-surface'
                  }`}
                >
                  <code className="font-mono">{rec.reviewNumber}</code>
                  <span>{rec.candidateName}</span>
                  <StatusBadge
                    tone={
                      rec.state === 'publish' || rec.state === 'verified_ready'
                        ? 'success'
                        : rec.state === 'not_undertaken'
                          ? 'error'
                          : 'warning'
                    }
                  >
                    {rec.state}
                  </StatusBadge>
                </button>
              );
            })}
          </div>
        )}

        {loading ? (
          <HairlineCard className="p-6 text-xs text-on-surface-muted" role="status">
            正在从内部评审接口加载评审单，请稍候…
          </HairlineCard>
        ) : loadError ? (
          <HairlineCard className="space-y-2 border-error/40 bg-error-soft p-6 text-xs text-error">
            <div role="alert" className="font-semibold">
              内部评审台加载失败
            </div>
            <p>{loadError}</p>
            <p className="text-on-surface-muted">
              已按 fail-closed 停止加载，不会回退任何本地演示或假员工数据。请确认已通过内部授权员工鉴权后重试。
            </p>
          </HairlineCard>
        ) : !currentRecord ? (
          <HairlineCard className="space-y-2 p-6 text-xs text-on-surface-muted" role="status">
            <div className="font-semibold text-on-surface">
              暂无内部官方供给评审单
            </div>
            <p>
              当前服务端返回的评审列表为空。请确认制作方已提报候选评审单，或当前员工账号具备内部评审权限。
            </p>
          </HairlineCard>
        ) : pureSellerPreview ? (
          /* Pure Seller Preview Mode Card */
          <HairlineCard elevated className="space-y-4 p-6">
            <div className="flex items-center justify-between gap-2">
              <StatusBadge tone="success">
                纯净卖家终态预览已开启（全部内部评审元数据与追溯列已隐藏）
              </StatusBadge>
              <code className="font-mono text-xs text-on-surface-muted tabular-nums">
                v<Numeric value={currentRecord.solutionReleaseVersion} mono />
              </code>
            </div>
            <h1 className="text-xl font-semibold text-on-surface">
              {currentRecord.candidateName}
            </h1>
            <p className="text-xs leading-relaxed text-on-surface-muted">
              卖家公开目录仅呈现可核验输入门槛、交付报告颗粒度、免扣边界与三阶零风险试跑路径，零内部角色与研发代号暴露。
            </p>
          </HairlineCard>
        ) : (
          <>
            {feedbackBanner && (
              <div
                role="alert"
                className={`rounded-md border px-4 py-3 text-xs font-medium ${
                  feedbackBanner.tone === 'success'
                    ? 'border-success/40 bg-success-soft text-success'
                    : feedbackBanner.tone === 'error'
                      ? 'border-error/40 bg-error-soft text-error'
                      : 'border-warning/40 bg-warning-soft text-warning'
                }`}
              >
                {feedbackBanner.text}
              </div>
            )}

            {!currentStaff && (
              <div
                role="alert"
                className="rounded-md border border-warning/40 bg-warning-soft px-4 py-3 text-xs font-medium text-warning"
              >
                服务端响应未提供当前登录员工身份（current_staff_user_id），验收与终裁操作已锁定。
              </div>
            )}

            {/* Separation of Duties (三权分离流水线) Pipeline Card */}
            <HairlineCard elevated className="space-y-4 p-5 sm:p-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h1 className="text-lg font-semibold text-on-surface sm:text-xl">
                    三权分离准入流水线 · {currentRecord.candidateName}
                  </h1>
                  <p className="mt-0.5 text-xs text-on-surface-muted">
                    同一候选版本的制作方、独立验收方、有权发布方 user_id 强制两两互斥；前端根据当前登录员工身份自动锁定自验与自发按钮。
                  </p>
                </div>
                <div className="font-mono text-xs text-on-surface-muted tabular-nums">
                  std <Numeric value={currentRecord.capabilityStandardVersion} mono /> · rel{' '}
                  <Numeric value={currentRecord.solutionReleaseVersion} mono /> ·{' '}
                  {currentRecord.engineInterfaceVersion}
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                {/* Station 1: Producer */}
                <div className="rounded-md border border-border bg-surface-soft p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-on-surface">
                      ① 制作方（提报工位）
                    </span>
                    <StatusBadge tone="primary">已提报</StatusBadge>
                  </div>
                  <div className="mt-2 font-mono text-on-surface">
                    {currentRecord.submittedByName}
                  </div>
                  <div className="mt-0.5 font-mono text-[11px] text-on-surface-muted">
                    user_id: {currentRecord.submittedById}
                  </div>
                </div>

                {/* Station 2: Independent Verifier */}
                <div className="rounded-md border border-border bg-surface-soft p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-on-surface">
                      ② 独立验收方（硬门复核）
                    </span>
                    <StatusBadge
                      tone={currentRecord.verifiedById ? 'success' : 'warning'}
                    >
                      {currentRecord.verifiedById ? '已独验签字' : '待独立验收'}
                    </StatusBadge>
                  </div>
                  <div className="mt-2 font-mono text-on-surface">
                    {currentRecord.verifiedByName ?? '尚未签字'}
                  </div>
                  <div className="mt-0.5 font-mono text-[11px] text-on-surface-muted">
                    user_id: {currentRecord.verifiedById ?? '—'}
                  </div>
                  {sod?.verifyBlockedCode === 'SOD_SELF_VERIFY_FORBIDDEN' && (
                    <div className="mt-2 rounded bg-error-soft px-2.5 py-1 text-[11px] font-medium text-error">
                      互斥锁定：制作方不可自验
                    </div>
                  )}
                </div>

                {/* Station 3: Authorized Publisher */}
                <div className="rounded-md border border-border bg-surface-soft p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-on-surface">
                      ③ 有权发布方（三向终裁）
                    </span>
                    <StatusBadge
                      tone={
                        currentRecord.decidedById
                          ? 'success'
                          : sod?.canDecide
                            ? 'primary'
                            : 'neutral'
                      }
                    >
                      {currentRecord.decidedById
                        ? `已终裁 (${currentRecord.state})`
                        : sod?.canDecide
                          ? '可签发终裁'
                          : '互斥/前置锁定'}
                    </StatusBadge>
                  </div>
                  <div className="mt-2 font-mono text-on-surface">
                    {currentRecord.decidedByName ?? '待签发'}
                  </div>
                  <div className="mt-0.5 font-mono text-[11px] text-on-surface-muted">
                    user_id: {currentRecord.decidedById ?? '—'}
                  </div>
                  {sod?.decideBlockedCode === 'SOD_SELF_PUBLISH_FORBIDDEN' && (
                    <div className="mt-2 rounded bg-error-soft px-2.5 py-1 text-[11px] font-medium text-error">
                      互斥锁定：制作/独验人不可自发
                    </div>
                  )}
                </div>
              </div>
            </HairlineCard>

            {/* Five Source & Asset Admission Hard Gates Checklist */}
            <HairlineCard className="space-y-4 p-5 sm:p-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-on-surface">
                    源码与资产准入五道硬门核验清单
                  </h2>
                  <p className="mt-0.5 text-xs text-on-surface-muted">
                    仅限与制作方 user_id 互斥的独立验收方编辑并提交签字；五道硬门全部 passed 且解除占位价后方可签发官方发布。
                  </p>
                </div>
                <StatusBadge tone={allGatesPassed ? 'success' : 'warning'}>
                  {allGatesPassed ? '5 / 5 硬门全通过' : '存在待过硬门'}
                </StatusBadge>
              </div>

              <div className="space-y-3">
                {HARD_GATE_METADATA.map((meta) => {
                  const gate = effectiveGates?.[meta.key] ?? {
                    key: meta.key,
                    title: meta.title,
                    description: meta.description,
                    status: 'pending' as const,
                    evidence: '',
                  };
                  const tone =
                    gate.status === 'passed'
                      ? 'success'
                      : gate.status === 'failed'
                        ? 'error'
                        : 'warning';
                  return (
                    <div
                      key={gate.key}
                      className="rounded-md border border-border bg-surface-soft p-4 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-on-surface">
                          {gate.title}
                        </span>
                        <div className="flex items-center gap-2">
                          <StatusBadge tone={tone}>{gate.status}</StatusBadge>
                          <select
                            aria-label={`${gate.title} 状态`}
                            disabled={!sod?.canVerify || submittingVerify}
                            value={gate.status}
                            onChange={(e) =>
                              updateGateStatus(
                                gate.key,
                                e.target.value as HardGateStatus,
                              )
                            }
                            className="min-h-[30px] rounded border border-border bg-surface px-2 text-xs text-on-surface disabled:opacity-45"
                          >
                            <option value="passed">passed（通过）</option>
                            <option value="pending">pending（待补证）</option>
                            <option value="failed">failed（不通过）</option>
                          </select>
                        </div>
                      </div>
                      <p className="mt-1.5 leading-relaxed text-on-surface-muted">
                        {gate.description}
                      </p>
                      <div className="mt-2 rounded border border-border bg-surface px-3 py-1.5 font-mono text-[11px] text-on-surface">
                        核验证据: {gate.evidence}
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4 text-xs">
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    disabled
                    checked={currentRecord.pricePlaceholderCleared}
                    readOnly
                    className="h-4 w-4 accent-primary"
                  />
                  <span className="font-medium text-on-surface">
                    {currentRecord.pricePlaceholderCleared
                      ? '后台正式结果单价已核定并解除占位价锁（只读：以服务端返回为准）'
                      : '后台仍处于占位价锁（price_placeholder_cleared=false），禁止签发发布（只读）'}
                  </span>
                </label>

                <button
                  type="button"
                  data-internal-verify-btn="true"
                  disabled={!sod?.canVerify || submittingVerify}
                  onClick={() => void handleIndependentVerifySubmit()}
                  className="inline-flex min-h-[40px] items-center rounded-full bg-primary px-5 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-45"
                >
                  {submittingVerify ? '正在提交独立验收…' : '独立验收方提交五道硬门签字'}
                </button>
              </div>
            </HairlineCard>

            {/* Three-Way Final Decision Panel */}
            <HairlineCard className="space-y-4 p-5 sm:p-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-on-surface">
                    有权发布方三向终裁台
                  </h2>
                  <p className="mt-0.5 text-xs text-on-surface-muted">
                    对接 POST /api/store/internal/official/reviews/&lt;review_number&gt;/decide；选择退回或明确不承接时强制要求填写具体归档原因。
                  </p>
                </div>
                {!sod?.canDecide && sod?.decideBlockedMessage && (
                  <StatusBadge tone="warning">
                    {sod.decideBlockedMessage}
                  </StatusBadge>
                )}
              </div>

              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                {(
                  [
                    {
                      choice: 'publish' as const,
                      title: '① 签发官方发布',
                      desc: '五道硬门全过且解除占位价后准入上架，写入不可变能力候选账本。',
                    },
                    {
                      choice: 'return_for_revision' as const,
                      title: '② 退回补充剥离或补测',
                      desc: '维持筹备态不上架，要求制作方补充敏感词剥离或补齐盲测样本。',
                    },
                    {
                      choice: 'not_undertaken' as const,
                      title: '③ 明确不承接（必填归档拒因）',
                      desc: '触碰只读安全上限或数据合规红线，永久归档拒因且禁止进入上架流。',
                    },
                  ] as const
                ).map((opt) => {
                  const selected = decisionChoice === opt.choice;
                  return (
                    <button
                      key={opt.choice}
                      type="button"
                      disabled={!sod?.canDecide || submittingDecision}
                      onClick={() => setDecisionChoice(opt.choice)}
                      className={`spring-transition flex flex-col items-start rounded-md border p-4 text-left text-xs disabled:opacity-50 ${
                        selected
                          ? 'border-primary bg-surface-tint'
                          : 'border-border bg-surface-soft hover:bg-surface'
                      }`}
                    >
                      <span className="font-semibold text-on-surface">
                        {opt.title}
                      </span>
                      <span className="mt-1 leading-relaxed text-on-surface-muted">
                        {opt.desc}
                      </span>
                    </button>
                  );
                })}
              </div>

              {decisionChoice !== 'publish' && (
                <label className="block space-y-1.5 text-xs">
                  <span className="font-semibold text-on-surface">
                    {decisionChoice === 'not_undertaken'
                      ? '必填归档边界拒因（不少于 10 个字符）：'
                      : '退回整改与补测要求（不少于 10 个字符）：'}
                  </span>
                  <textarea
                    rows={3}
                    disabled={!sod?.canDecide || submittingDecision}
                    value={decisionReasonInput}
                    onChange={(e) => setDecisionReasonInput(e.target.value)}
                    placeholder="请填写可审计的具体合规边界或补测要求…"
                    className="w-full rounded border border-border bg-surface p-3 text-xs text-on-surface disabled:opacity-50"
                  />
                </label>
              )}

              <div className="flex justify-end">
                <button
                  type="button"
                  data-internal-decide-btn="true"
                  disabled={!sod?.canDecide || submittingDecision}
                  onClick={() => void handleFinalDecisionSubmit()}
                  className="inline-flex min-h-[44px] items-center rounded-full bg-primary px-6 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-45 sm:text-sm"
                >
                  {submittingDecision
                    ? '正在提交终裁…'
                    : decisionChoice === 'publish'
                      ? '确认签发官方发布'
                      : decisionChoice === 'return_for_revision'
                        ? '确认退回补充剥离或补测'
                        : '确认按明确不承接归档'}
                </button>
              </div>
            </HairlineCard>
          </>
        )}
      </main>

      {/* Internal Compliance Footer (Noindex + Legal Entity + ICP) */}
      <footer className="mt-auto border-t border-border bg-surface-soft">
        <div className="mx-auto flex max-w-[1360px] flex-wrap items-center justify-between gap-3 px-4 py-5 text-xs text-on-surface-muted sm:px-10 lg:px-14">
          <span>内部隔离构建面 · basePath: /internal/store-official</span>
          <p className="sage-legal flex flex-wrap items-center gap-4">
            <span lang="zh-CN">© 2026 深圳市众妙之门科技有限公司</span>
            <a
              href="https://beian.miit.gov.cn/"
              target="_blank"
              rel="noopener noreferrer"
              lang="zh-CN"
              className="tabular-nums hover:text-on-surface"
            >
              粤ICP备2026173751号
            </a>
          </p>
        </div>
      </footer>
    </div>
  );
}
