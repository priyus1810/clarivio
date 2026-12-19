import { Fragment, useState } from 'react'
import { DualProgressBar } from '../components/common/DualProgressBar'
import { SectionRefreshControl } from '../components/common/SectionRefreshControl'
import { DocumentCheckIcon, NavIcon } from '../components/icons/Icons'
import { WorkflowFooter } from '../components/layout/WorkflowFooter'

const CLARITY_TABS = [
  { id: 'evidence', label: 'Evidence Tracking' },
  { id: 'vague', label: 'Vague Word Usage' },
  { id: 'clarity', label: 'Project Clarity' },
]

function escapeRegExp(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

function HighlightedRequest({ text, vagueWords }) {
  const terms = Array.from(
    new Set(
      (vagueWords || [])
        .map((v) => (typeof v === 'string' ? v : v?.term))
        .map((t) => (typeof t === 'string' ? t.trim() : ''))
        .filter(Boolean)
    )
  ).sort((a, b) => b.length - a.length)

  if (terms.length === 0) {
    return <span>{text}</span>
  }

  const pattern = new RegExp(`(${terms.map(escapeRegExp).join('|')})`, 'gi')
  const parts = text.split(pattern)

  return (
    <>
      {parts.map((part, index) => {
        const isVague = terms.some(
          (term) => term.toLowerCase() === part.toLowerCase()
        )
        if (!isVague) {
          return <Fragment key={index}>{part}</Fragment>
        }
        return (
          <mark
            key={index}
            className="rounded bg-burgundy-soft px-1.5 py-0.5 font-medium text-burgundy underline decoration-burgundy/40 underline-offset-2"
          >
            {part}
          </mark>
        )
      })}
    </>
  )
}

export function ClarityHubPage({
  project,
  jobProgress = null,
  isReanalyzingProject = false,
  refreshingSections = {},
  sectionErrors = {},
  onRefreshSection,
  onPrevious,
  onNext,
  onGoToDashboard,
}) {
  const [activeTab, setActiveTab] = useState('evidence')

  if (!project) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center py-12">
        <div className="w-full max-w-xl rounded-2xl border border-line-strong/80 bg-offwhite p-8 text-center">
          <h1 className="font-display text-3xl font-semibold text-ink">
            Clarity Hub
          </h1>
          <p className="mt-3 text-sm text-ink-muted">
            No active project available. Submit a client request from the
            Dashboard first.
          </p>
          <button
            type="button"
            onClick={onGoToDashboard}
            className="mt-6 rounded-full bg-burgundy px-6 py-2.5 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover"
          >
            Go to Dashboard
          </button>
        </div>
      </div>
    )
  }

  const clarityHub = project.clarityHub || {}
  const evidenceTracking = clarityHub.evidenceTracking || []
  const vagueWordDetection = clarityHub.vagueWordDetection || []
  const contradictions = clarityHub.contradictions || []
  const projectClarity = clarityHub.projectClarity

  const isClarityPending =
    jobProgress?.pendingPages?.includes('clarity_hub') &&
    (jobProgress.status === 'queued' || jobProgress.status === 'running')

  return (
    <div className="flex flex-1 flex-col justify-center">
      <section className="rounded-[28px] border border-line-strong/80 bg-champagne/80 p-6 shadow-[0_14px_38px_rgba(26,22,21,0.06)] sm:p-8">
        <h1 className="font-display text-3xl font-semibold tracking-[-0.02em] text-ink sm:text-[34px]">
          Clarity Hub
        </h1>

        {isClarityPending && (
          <p
            role="status"
            className="mt-3 rounded-xl border border-line bg-offwhite px-4 py-2.5 text-xs text-ink-muted"
          >
            Auditing vague wording and contradictions in background — tabs will update automatically.
          </p>
        )}

        <div
          role="tablist"
          aria-label="Clarity Hub sections"
          className="mt-5 flex flex-wrap gap-2.5"
        >
          {CLARITY_TABS.map((tab) => {
            const isActive = tab.id === activeTab
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={isActive}
                onClick={() => setActiveTab(tab.id)}
                className={`rounded-full px-5 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy ${
                  isActive
                    ? 'bg-burgundy text-burgundy-contrast shadow-[var(--accent-shadow)]'
                    : 'border border-line bg-offwhite text-ink hover:border-burgundy-border hover:bg-cream-elevated'
                }`}
              >
                {tab.label}
              </button>
            )
          })}
        </div>

        <div
          role="tabpanel"
          className="mt-5 rounded-2xl border border-line bg-offwhite p-5 sm:p-6"
        >
          {activeTab === 'evidence' && (
            <div className="space-y-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
                <p className="text-xs font-medium text-ink-muted">
                  Requirement statements directly supported by client messages.
                </p>
                <SectionRefreshControl
                  compact
                  section="evidence"
                  label="Evidence Tracking"
                  lastUpdated={
                    project.sectionTimestamps?.evidence || project.updatedAt
                  }
                  isRefreshing={Boolean(refreshingSections.evidence)}
                  disabled={isReanalyzingProject}
                  error={sectionErrors.evidence || ''}
                  onRefresh={onRefreshSection}
                />
              </div>
              {evidenceTracking.length > 0 ? (
                evidenceTracking.map((item, idx) => {
                  const classification = item.classification || 'confirmed'
                  const badgeStyle =
                    classification === 'confirmed'
                      ? 'bg-burgundy text-burgundy-contrast'
                      : classification === 'unclear'
                        ? 'border border-burgundy-border bg-burgundy-soft text-burgundy'
                        : 'border border-line-strong bg-champagne text-ink-muted'
                  const classificationLabel =
                    item.classificationLabel ||
                    (classification === 'confirmed'
                      ? 'Confirmed'
                      : classification === 'unclear'
                        ? 'Unclear'
                        : 'Missing')

                  return (
                    <div
                      key={item.id || idx}
                      className="flex items-start gap-3.5 rounded-xl border border-line/80 bg-cream-elevated px-4 py-3.5"
                    >
                      <span
                        className={`mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border ${
                          classification === 'missing'
                            ? 'border-line-strong bg-offwhite text-ink-muted'
                            : 'border-burgundy-border bg-burgundy-soft text-burgundy'
                        }`}
                        title={item.evidenceStatus || classificationLabel}
                      >
                        {classification === 'confirmed' ? (
                          <DocumentCheckIcon className="h-5 w-5" />
                        ) : classification === 'unclear' ? (
                          <span className="text-sm font-bold">?</span>
                        ) : (
                          <span className="text-sm font-bold">!</span>
                        )}
                      </span>
                      <div className="min-w-0 flex-1 space-y-1.5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-sm font-semibold text-ink">
                              {item.requirementTitle || item.source || 'Requirement'}
                            </span>
                            {item.category && (
                              <span className="rounded-full border border-line bg-offwhite px-2 py-0.5 text-[11px] font-medium text-ink-muted">
                                {item.category}
                              </span>
                            )}
                          </div>
                          <div className="flex flex-wrap items-center gap-2">
                            {item.messageId && (
                              <span className="text-[11px] font-medium text-ink-subtle">
                                Ref: {item.messageId}
                              </span>
                            )}
                            <span
                              className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${badgeStyle}`}
                            >
                              {classificationLabel}
                            </span>
                          </div>
                        </div>

                        {item.excerpt ? (
                          <p className="rounded-lg border border-line/70 bg-offwhite px-3 py-2 text-xs leading-relaxed text-ink italic sm:text-sm">
                            {item.excerpt}
                          </p>
                        ) : (
                          <p className="text-xs leading-relaxed text-ink-muted">
                            {item.noEvidenceReason ||
                              'No supporting statement found in the client message.'}
                          </p>
                        )}
                      </div>
                    </div>
                  )
                })
              ) : (
                <div className="rounded-xl border border-dashed border-line-strong bg-cream-elevated/70 px-4 py-8 text-center text-sm text-ink-muted">
                  No evidence tracking results available yet.
                </div>
              )}
            </div>
          )}

          {activeTab === 'vague' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
                <p className="text-xs font-medium text-ink-muted">
                  Subjective or unmeasurable phrasing detected in the client message.
                </p>
                <SectionRefreshControl
                  compact
                  section="vague_terms"
                  label="Vague Terms"
                  lastUpdated={
                    project.sectionTimestamps?.vague_terms || project.updatedAt
                  }
                  isRefreshing={Boolean(refreshingSections.vague_terms)}
                  disabled={isReanalyzingProject}
                  error={sectionErrors.vague_terms || ''}
                  onRefresh={onRefreshSection}
                />
              </div>
              {project.originalClientMessage && (
                <div className="rounded-xl border border-line bg-cream-elevated px-4 py-3.5">
                  <p className="text-sm leading-relaxed text-ink">
                    <HighlightedRequest
                      text={project.originalClientMessage}
                      vagueWords={vagueWordDetection}
                    />
                  </p>
                </div>
              )}

              {vagueWordDetection.length > 0 ? (
                <div className="space-y-3">
                  {vagueWordDetection.map((item, idx) => {
                    const term = typeof item === 'string' ? item : item.term
                    const sentence =
                      typeof item === 'object' ? item.sentence : ''
                    const messageId =
                      typeof item === 'object' ? item.messageId : ''
                    const reason =
                      typeof item === 'object' ? item.reason : ''
                    const suggestion =
                      typeof item === 'object' ? item.suggestion : ''

                    return (
                      <div
                        key={term || idx}
                        className="flex items-start gap-3.5 rounded-xl border border-burgundy-border bg-burgundy-soft/35 px-4 py-3.5"
                      >
                        <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-burgundy-border bg-offwhite text-burgundy">
                          <NavIcon
                            id="questions-checklist"
                            className="h-[18px] w-[18px]"
                          />
                        </span>
                        <div className="min-w-0 flex-1 space-y-1.5">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            {term && (
                              <span className="inline-block rounded-full bg-burgundy px-2.5 py-0.5 text-xs font-medium text-burgundy-contrast">
                                &ldquo;{term}&rdquo;
                              </span>
                            )}
                            {messageId && (
                              <span className="text-[11px] font-medium text-ink-subtle">
                                Ref: {messageId}
                              </span>
                            )}
                          </div>
                          {sentence && (
                            <p className="rounded-lg border border-burgundy-border/50 bg-offwhite px-3 py-1.5 text-xs leading-relaxed text-ink italic sm:text-sm">
                              &ldquo;{sentence}&rdquo;
                            </p>
                          )}
                          {reason && (
                            <p className="text-xs leading-relaxed text-ink sm:text-sm">
                              <span className="font-semibold">Why ambiguous:</span>{' '}
                              {reason}
                            </p>
                          )}
                          {suggestion && (
                            <p className="text-xs leading-relaxed text-ink-muted sm:text-sm">
                              <span className="font-semibold text-burgundy">
                                Clarification needed:
                              </span>{' '}
                              {suggestion}
                            </p>
                          )}
                        </div>
                      </div>
                    )
                  })}
                </div>
              ) : (
                <div className="rounded-xl border border-dashed border-line-strong bg-cream-elevated/70 px-4 py-8 text-center text-sm text-ink-muted">
                  No contradiction or vague words detected yet.
                </div>
              )}

              {contradictions.length > 0 && (
                <div className="space-y-2.5 border-t border-line pt-4">
                  <p className="text-xs font-semibold tracking-wider text-burgundy uppercase">
                    Conflicting Statements Detected
                  </p>
                  {contradictions.map((c) => (
                    <div
                      key={c.id || c.topic}
                      className="rounded-xl border border-burgundy-border bg-burgundy-soft/30 px-4 py-3 text-xs text-ink sm:text-sm"
                    >
                      <p className="font-medium text-burgundy">
                        {c.topic} ({c.severity})
                      </p>
                      <p className="mt-0.5 text-ink">{c.description}</p>
                      {Array.isArray(c.quotes) && c.quotes.length > 0 && (
                        <p className="mt-1 text-xs text-ink-muted italic">
                          Quotes: &ldquo;{c.quotes.join('&rdquo; vs &ldquo;')}&rdquo;
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {activeTab === 'clarity' && (
            <div>
              {projectClarity ? (() => {
                const overallClear = Math.max(
                  0,
                  Math.min(
                    100,
                    Math.round(
                      Number(projectClarity.clearPercentage ?? projectClarity.score ?? 0)
                    )
                  )
                )
                const overallMissing = 100 - overallClear
                const overallStatusLabel =
                  overallClear >= 70
                    ? 'High Clarity'
                    : overallClear >= 30
                      ? 'Moderate Clarity'
                      : 'Low Clarity'

                return (
                  <div className="space-y-5">
                    <div className="space-y-4 border-b border-line pb-5">
                      <div className="flex flex-wrap items-start justify-between gap-4">
                        <div className="flex items-start gap-3.5">
                          <span className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-burgundy-border bg-burgundy-soft text-burgundy">
                            <NavIcon id="clarity-hub" className="h-5 w-5" />
                          </span>
                          <div>
                            <div className="flex flex-wrap items-center gap-2.5">
                              <h2 className="font-serif text-xl font-medium text-ink">
                                Project Clarity
                              </h2>
                              <span
                                className={`rounded-full px-3 py-0.5 text-xs font-semibold ${
                                  overallClear >= 70
                                    ? 'bg-burgundy text-burgundy-contrast'
                                    : overallClear >= 30
                                      ? 'border border-burgundy-border bg-burgundy-soft text-burgundy'
                                      : 'border border-line-strong bg-champagne text-ink-muted'
                                }`}
                              >
                                {overallStatusLabel}
                              </span>
                            </div>
                            <p className="mt-0.5 text-xs text-ink-muted sm:text-sm">
                              Clear requirements verified from client details versus remaining missing information.
                            </p>
                          </div>
                        </div>
                        <SectionRefreshControl
                          compact
                          section="clarity"
                          label="Project Clarity"
                          lastUpdated={
                            project.sectionTimestamps?.clarity || project.updatedAt
                          }
                          isRefreshing={Boolean(refreshingSections.clarity)}
                          disabled={isReanalyzingProject}
                          error={sectionErrors.clarity || ''}
                          onRefresh={onRefreshSection}
                        />

                        <div className="flex flex-wrap items-center gap-4 rounded-xl border border-line bg-cream-elevated px-4 py-2.5">
                          <div>
                            <span className="block text-[10px] font-semibold tracking-wider text-burgundy uppercase">
                              Information Clear
                            </span>
                            <span className="font-display text-2xl font-semibold text-burgundy">
                              {overallClear}%
                            </span>
                          </div>
                          <span className="h-7 w-px bg-line-strong" aria-hidden="true" />
                          <div>
                            <span className="block text-[10px] font-semibold tracking-wider text-ink-muted uppercase">
                              Information Missing
                            </span>
                            <span className="font-display text-2xl font-semibold text-ink-muted">
                              {overallMissing}%
                            </span>
                          </div>
                        </div>
                      </div>

                      <DualProgressBar
                        filledPercent={overallClear}
                        filledLabel="Information Clear"
                        emptyLabel="Information Missing"
                        ariaLabel="Overall Project Clarity Breakdown"
                      />
                    </div>

                    {Array.isArray(projectClarity.dimensions) &&
                      projectClarity.dimensions.length > 0 && (
                        <div className="grid gap-3.5 sm:grid-cols-2">
                          {projectClarity.dimensions.map((dim) => {
                            const dimClear = Math.max(
                              0,
                              Math.min(
                                100,
                                Math.round(Number(dim.clearPercentage ?? dim.score ?? 0))
                              )
                            )
                            const dimMissing = 100 - dimClear
                            const dimStatusLabel =
                              dimClear >= 70
                                ? 'High Clarity'
                                : dimClear >= 30
                                  ? 'Moderate Clarity'
                                  : 'Low Clarity'
                            const dimFacts = Array.isArray(dim.confirmedFacts)
                              ? dim.confirmedFacts.filter(Boolean)
                              : []
                            const dimEvidence = Array.isArray(dim.evidence)
                              ? dim.evidence.filter(Boolean)
                              : []
                            const dimGaps = Array.isArray(dim.gaps)
                              ? dim.gaps.filter(Boolean)
                              : []

                            return (
                              <div
                                key={dim.label}
                                className="rounded-xl border border-line bg-cream-elevated px-4 py-3.5"
                              >
                                <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                                  <span className="text-sm font-semibold text-ink">
                                    {dim.label}
                                  </span>
                                  <span
                                    className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                                      dimClear >= 70
                                        ? 'bg-burgundy text-burgundy-contrast'
                                        : dimClear >= 30
                                          ? 'border border-burgundy-border bg-burgundy-soft text-burgundy'
                                          : 'border border-line bg-offwhite text-ink-muted'
                                    }`}
                                  >
                                    {dimStatusLabel}
                                  </span>
                                </div>

                                <DualProgressBar
                                  filledPercent={dimClear}
                                  filledLabel="Information Clear"
                                  emptyLabel="Information Missing"
                                  ariaLabel={`${dim.label} clarity: ${dimClear}% clear, ${dimMissing}% missing`}
                                />

                                {(dimFacts.length > 0 || dimEvidence.length > 0) && (
                                  <p className="mt-2.5 text-xs leading-relaxed text-ink">
                                    <span className="font-medium text-burgundy">
                                      Provided:
                                    </span>{' '}
                                    {dimFacts.length > 0
                                      ? dimFacts.join(', ')
                                      : `"${dimEvidence[0]}"`}
                                  </p>
                                )}
                                {dimGaps.length > 0 && (
                                  <p className="mt-1 text-xs leading-relaxed text-ink-muted">
                                    <span className="font-medium text-ink">
                                      Missing:
                                    </span>{' '}
                                    {dimGaps[0]}
                                  </p>
                                )}
                              </div>
                            )
                          })}
                        </div>
                      )}
                  </div>
                )
              })() : (
                <div className="rounded-xl border border-dashed border-line-strong bg-cream-elevated/70 px-4 py-8 text-center text-sm text-ink-muted">
                  No project clarity analysis available yet.
                </div>
              )}
            </div>
          )}
        </div>
      </section>

      <WorkflowFooter
        onPrevious={onPrevious}
        previousLabel="Previous · New Request"
        onNext={onNext}
        nextLabel="Next · Visual Resource"
      />
    </div>
  )
}
