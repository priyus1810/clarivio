import { useState } from 'react'
import { SectionRefreshControl } from '../components/common/SectionRefreshControl'
import { CheckIcon, PaperclipIcon, PlusIcon, RefreshIcon } from '../components/icons/Icons'
import { WorkflowFooter } from '../components/layout/WorkflowFooter'

function EmptyState({ message }) {
  return (
    <div className="rounded-xl border border-dashed border-line-strong bg-cream-elevated/70 px-4 py-5 text-center text-xs leading-relaxed text-ink-muted sm:text-sm">
      {message}
    </div>
  )
}

function RequirementCard({ item, className = '' }) {
  if (typeof item === 'string') {
    return (
      <div className={`rounded-lg border border-line bg-offwhite p-3 text-xs leading-relaxed text-ink sm:text-sm ${className}`}>
        {item}
      </div>
    )
  }
  const title = item?.title || ''
  const description = item?.description || item?.detail || ''
  const quotes = Array.isArray(item?.evidence) ? item.evidence : []
  const fallbackText = item?.text || item?.label || ''

  return (
    <div className={`rounded-lg border border-line bg-offwhite p-3 text-xs leading-relaxed text-ink sm:text-sm ${className}`}>
      {title ? (
        <>
          <p className="font-medium text-ink">{title}</p>
          {description && (
            <p className="mt-0.5 text-xs text-ink-muted">{description}</p>
          )}
        </>
      ) : (
        <p>{fallbackText}</p>
      )}
      {quotes.length > 0 && (
        <p className="mt-1.5 rounded-md border border-line/70 bg-champagne/40 px-2 py-1 text-[11px] text-ink-muted italic">
          Evidence: &ldquo;{quotes.join('"; "')}&rdquo;
        </p>
      )}
    </div>
  )
}

function renderItemText(item) {
  if (typeof item === 'string') return item
  if (item && typeof item === 'object') {
    return item.text || item.detail || item.description || item.title || item.label || ''
  }
  return ''
}

export function NewRequestPage({
  project,
  isOpenedFromHistory = false,
  isAddRequestOpen = false,
  onToggleAddRequest,
  isAddingFollowUp = false,
  followUpError = '',
  onSubmitFollowUpRequest,
  isAnalyzing = false,
  analysisError = '',
  isReanalyzingProject = false,
  reanalyzeError = '',
  onReanalyzeProject,
  refreshingSections = {},
  sectionErrors = {},
  onRefreshSection,
  onPrevious,
  onNext,
  onGoToDashboard,
}) {
  const [followUpText, setFollowUpText] = useState('')
  const [localFollowUpError, setLocalFollowUpError] = useState('')
  if (!project) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center py-12">
        <div className="w-full max-w-xl rounded-2xl border border-line-strong/80 bg-offwhite p-8 text-center shadow-[0_10px_28px_rgba(26,22,21,0.05)]">
          <p className="text-xs font-medium tracking-[0.14em] text-burgundy uppercase">
            NEW INTAKE
          </p>
          <h1 className="mt-1.5 font-display text-3xl font-semibold text-ink">
            New Request
          </h1>
          <p className="mt-3 text-sm text-ink-muted">
            No active client request selected yet. Submit a message from the
            Dashboard to begin.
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

  const analysis = project.analysis || {}
  const aiAnalysis = analysis.aiAnalysis
  const confirmed = analysis.confirmedInformation || []
  const unclear = analysis.unclearInformation || []
  const missing = analysis.missingInformation || []
  const comparison = project.aiMeta?.comparison
  const combinedError = localFollowUpError || followUpError

  const handleFollowUpSubmit = async (event) => {
    if (event) event.preventDefault()
    const trimmed = followUpText.trim()
    if (!trimmed) {
      setLocalFollowUpError('Please paste the new client request before submitting.')
      return
    }
    setLocalFollowUpError('')
    try {
      await onSubmitFollowUpRequest?.(trimmed)
      setFollowUpText('')
    } catch (err) {
      setLocalFollowUpError(
        err?.message || 'Unable to re-analyse project with the new request.'
      )
    }
  }

  const handleFollowUpKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      if (!isAddingFollowUp) {
        void handleFollowUpSubmit()
      }
    }
  }

  return (
    <div className="flex flex-1 flex-col">
      <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-medium tracking-[0.14em] text-burgundy uppercase">
            NEW INTAKE
          </p>
          <h1 className="mt-1.5 font-display text-3xl font-semibold tracking-[-0.02em] text-ink sm:text-4xl">
            {project.projectTitle || 'New Request'}
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          {isOpenedFromHistory && onSubmitFollowUpRequest && (
            <div
              role="tablist"
              aria-label="Workspace intake views"
              className="inline-flex items-center rounded-full border border-line-strong bg-offwhite p-1"
            >
              <button
                type="button"
                role="tab"
                aria-selected={!isAddRequestOpen}
                onClick={() => onToggleAddRequest?.(false)}
                className={`rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors ${
                  !isAddRequestOpen
                    ? 'bg-burgundy text-burgundy-contrast'
                    : 'text-ink-muted hover:text-ink'
                }`}
              >
                Request Overview
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={Boolean(isAddRequestOpen)}
                onClick={() => onToggleAddRequest?.(!isAddRequestOpen)}
                className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors ${
                  isAddRequestOpen
                    ? 'bg-burgundy text-burgundy-contrast'
                    : 'text-ink-muted hover:text-ink'
                }`}
              >
                <PlusIcon className="h-3.5 w-3.5" />
                <span>Add Request</span>
              </button>
            </div>
          )}
          {onReanalyzeProject && (
            <button
              type="button"
              disabled={isReanalyzingProject || isAnalyzing || isAddingFollowUp}
              onClick={onReanalyzeProject}
              className="inline-flex items-center gap-2 rounded-full border border-burgundy-border bg-burgundy-soft px-4 py-2 text-xs font-medium text-burgundy transition-colors hover:bg-burgundy hover:text-burgundy-contrast disabled:cursor-not-allowed disabled:opacity-55"
            >
              <RefreshIcon
                className={`h-3.5 w-3.5 ${isReanalyzingProject ? 'animate-spin' : ''}`}
              />
              <span>
                {isReanalyzingProject
                  ? 'Re-analysing Project...'
                  : 'Re-analyse Entire Project'}
              </span>
            </button>
          )}
        </div>
      </header>

      {isOpenedFromHistory && isAddRequestOpen && onSubmitFollowUpRequest && (
        <section
          aria-label="Add new client request chatbox"
          className="mb-6 rounded-2xl border border-burgundy-border bg-offwhite p-5 shadow-[0_10px_28px_rgba(109,31,53,0.08)] sm:p-6"
        >
          <div className="flex flex-wrap items-start justify-between gap-2 border-b border-line pb-3">
            <div>
              <h2 className="font-serif text-lg font-medium text-ink">
                Add New Client Request
              </h2>
              <p className="mt-0.5 text-xs text-ink-muted">
                Paste a new request from your client. Clarivio will re-analyse the
                entire project combining previous message(s) and this new request.
              </p>
            </div>
            <button
              type="button"
              onClick={() => onToggleAddRequest?.(false)}
              className="rounded-full border border-line-strong px-3 py-1 text-xs font-medium text-ink-muted transition-colors hover:bg-champagne hover:text-ink"
            >
              Close
            </button>
          </div>

          <form onSubmit={handleFollowUpSubmit} className="mt-4 space-y-3">
            <label htmlFor="add-followup-request-input" className="sr-only">
              Paste newly added client request
            </label>
            <textarea
              id="add-followup-request-input"
              rows={3}
              value={followUpText}
              onChange={(e) => {
                setFollowUpText(e.target.value)
                if (localFollowUpError) setLocalFollowUpError('')
              }}
              onKeyDown={handleFollowUpKeyDown}
              disabled={isAddingFollowUp}
              placeholder="Paste the client's new follow-up request or added requirements here..."
              className="w-full resize-y rounded-xl border border-line-strong bg-cream-elevated px-4 py-3 text-sm leading-relaxed text-ink placeholder:text-ink-subtle focus:border-burgundy focus:outline-none disabled:opacity-60"
            />

            {combinedError && (
              <p
                role="alert"
                className="rounded-xl border border-burgundy-border bg-burgundy-soft px-3.5 py-2 text-xs text-burgundy"
              >
                {combinedError}
              </p>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] text-ink-subtle">
                Enter to submit · Shift + Enter for new line
              </span>
              <button
                type="submit"
                disabled={isAddingFollowUp || isReanalyzingProject}
                className="rounded-full bg-burgundy px-5 py-2 text-xs font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover disabled:cursor-not-allowed disabled:opacity-55 sm:text-sm"
              >
                {isAddingFollowUp
                  ? 'Re-analysing Project...'
                  : 'Re-analyse Entire Project'}
              </button>
            </div>
          </form>
        </section>
      )}

      {reanalyzeError && (
        <div
          role="alert"
          className="mb-4 flex items-center justify-between gap-3 rounded-xl border border-burgundy-border bg-burgundy-soft px-4 py-2.5 text-xs text-burgundy"
        >
          <span>{reanalyzeError}</span>
          {onReanalyzeProject && (
            <button
              type="button"
              disabled={isReanalyzingProject}
              onClick={onReanalyzeProject}
              className="font-semibold underline underline-offset-2"
            >
              Retry
            </button>
          )}
        </div>
      )}

      <div className="flex-1 space-y-6">
        {/* Submitted Original Client Message */}
        <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
            <h2 className="font-serif text-xl font-medium text-ink">
              Client Message
            </h2>
            {project.attachments?.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {project.attachments.map((file) => (
                  <span
                    key={file.id || file.name}
                    className="inline-flex items-center gap-1.5 rounded-full border border-line bg-champagne/50 px-3 py-1 text-xs text-ink-muted"
                  >
                    <PaperclipIcon className="h-3.5 w-3.5 text-burgundy" />
                    <span>{file.name}</span>
                  </span>
                ))}
              </div>
            )}
          </div>
          <p className="mt-4 whitespace-pre-wrap text-sm leading-relaxed text-ink sm:text-base">
            {project.originalClientMessage}
          </p>
        </section>

        {/* Requirement Summary */}
        <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-3">
            <h2 className="font-serif text-2xl font-medium text-ink">
              Requirement Summary
            </h2>
            <SectionRefreshControl
              section="summary"
              label="Requirement Summary"
              lastUpdated={project.sectionTimestamps?.summary || project.updatedAt}
              isRefreshing={Boolean(refreshingSections.summary)}
              disabled={isReanalyzingProject || isAnalyzing}
              error={sectionErrors.summary || ''}
              onRefresh={onRefreshSection}
            />
          </div>

          <div className="mt-4">
            {isAnalyzing ? (
              <div className="rounded-xl border border-line bg-cream-elevated px-4 py-6 text-center text-sm text-ink-muted">
                Analysing client message...
              </div>
            ) : analysisError ? (
              <div
                role="alert"
                className="rounded-xl border border-burgundy-border bg-burgundy-soft px-4 py-3 text-sm text-burgundy"
              >
                {analysisError}
              </div>
            ) : aiAnalysis ? (
              <div className="space-y-3 text-sm leading-relaxed text-ink sm:text-base">
                {typeof aiAnalysis === 'string' ? (
                  <p className="whitespace-pre-wrap rounded-xl border border-line bg-cream-elevated px-4 py-3.5">
                    {aiAnalysis}
                  </p>
                ) : (
                  <>
                    {aiAnalysis.summary && (
                      <p className="rounded-xl border border-line bg-cream-elevated px-4 py-3.5">
                        {aiAnalysis.summary}
                      </p>
                    )}
                    {Array.isArray(aiAnalysis.items) &&
                      aiAnalysis.items.length > 0 && (
                        <ul className="space-y-2">
                          {aiAnalysis.items.map((item, idx) => (
                            <li
                              key={idx}
                              className="rounded-xl border border-line bg-cream-elevated px-4 py-3 text-sm text-ink"
                            >
                              {renderItemText(item)}
                            </li>
                          ))}
                        </ul>
                      )}
                  </>
                )}
              </div>
            ) : (
              <EmptyState message="No requirement summary available yet." />
            )}
          </div>
        </section>

        {/* Classification: Confirmed, Unclear, Missing */}
        <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-3">
            <h2 className="font-serif text-2xl font-medium text-ink">
              Requirement Classification
            </h2>
            <SectionRefreshControl
              section="classification"
              label="Requirement Classification"
              lastUpdated={
                project.sectionTimestamps?.classification || project.updatedAt
              }
              isRefreshing={Boolean(refreshingSections.classification)}
              disabled={isReanalyzingProject || isAnalyzing}
              error={sectionErrors.classification || ''}
              onRefresh={onRefreshSection}
            />
          </div>

          <div className="mt-5 grid gap-5 lg:grid-cols-3">
            {/* 1. Confirmed Information */}
            <div className="flex flex-col rounded-xl border border-line bg-cream-elevated p-4">
              <div className="flex items-center justify-between border-b border-line pb-3">
                <span className="inline-flex items-center gap-2 text-xs font-semibold tracking-wider text-ink uppercase">
                  <span className="flex h-5 w-5 items-center justify-center rounded-full bg-burgundy text-burgundy-contrast">
                    <CheckIcon className="h-3 w-3" />
                  </span>
                  <span>Confirmed Information</span>
                </span>
                <span className="text-xs font-medium text-burgundy">
                  {confirmed.length}
                </span>
              </div>

              <div className="mt-3 space-y-2.5">
                {confirmed.length > 0 ? (
                  confirmed.map((item, idx) => (
                    <RequirementCard key={item.id || idx} item={item} />
                  ))
                ) : (
                  <EmptyState message="No confirmed requirements yet." />
                )}
              </div>
            </div>

            {/* 2. Unclear Information */}
            <div className="flex flex-col rounded-xl border border-burgundy-border bg-burgundy-soft/30 p-4">
              <div className="flex items-center justify-between border-b border-burgundy-border/70 pb-3">
                <span className="inline-flex items-center gap-2 text-xs font-semibold tracking-wider text-burgundy uppercase">
                  <span className="flex h-5 w-5 items-center justify-center rounded-full border border-burgundy-border bg-offwhite text-[11px] font-bold text-burgundy">
                    ?
                  </span>
                  <span>Unclear Information</span>
                </span>
                <span className="text-xs font-medium text-burgundy">
                  {unclear.length}
                </span>
              </div>

              <div className="mt-3 space-y-2.5">
                {unclear.length > 0 ? (
                  unclear.map((item, idx) => (
                    <RequirementCard
                      key={item.id || idx}
                      item={item}
                      className="border-burgundy-border/60"
                    />
                  ))
                ) : (
                  <EmptyState message="No unclear requirements yet." />
                )}
              </div>
            </div>

            {/* 3. Missing Information */}
            <div className="flex flex-col rounded-xl border border-line-strong bg-champagne/45 p-4">
              <div className="flex items-center justify-between border-b border-line-strong/60 pb-3">
                <span className="inline-flex items-center gap-2 text-xs font-semibold tracking-wider text-ink uppercase">
                  <span className="flex h-5 w-5 items-center justify-center rounded-full border border-line-strong bg-offwhite text-[11px] font-bold text-ink">
                    !
                  </span>
                  <span>Missing Information</span>
                </span>
                <span className="text-xs font-medium text-ink-muted">
                  {missing.length}
                </span>
              </div>

              <div className="mt-3 space-y-2.5">
                {missing.length > 0 ? (
                  missing.map((item, idx) => (
                    <RequirementCard
                      key={item.id || idx}
                      item={item}
                      className="text-ink-muted"
                    />
                  ))
                ) : (
                  <EmptyState message="No missing information detected." />
                )}
              </div>
            </div>
          </div>
        </section>

        {comparison?.has_previous_analysis && (
          <section className="rounded-2xl border border-burgundy-border/70 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
            <h2 className="border-b border-line pb-3 font-serif text-2xl font-medium text-ink">
              Version &amp; Scope Comparison (v{project.versionNumber || 1}.0)
            </h2>
            <div className="mt-4 space-y-2.5 text-sm text-ink">
              {typeof comparison.clarity_score_before === 'number' &&
                typeof comparison.clarity_score_after === 'number' && (
                  <p className="font-medium text-burgundy">
                    Clarity Score Change: {comparison.clarity_score_before}% →{' '}
                    {comparison.clarity_score_after}% (
                    {comparison.clarity_score_delta >= 0 ? '+' : ''}
                    {comparison.clarity_score_delta}%)
                  </p>
                )}
              {Array.isArray(comparison.added_requirements) &&
                comparison.added_requirements.length > 0 && (
                  <p>
                    <strong>Added Requirements:</strong>{' '}
                    {comparison.added_requirements.join(', ')}
                  </p>
                )}
              {Array.isArray(comparison.resolved_unclear_items) &&
                comparison.resolved_unclear_items.length > 0 && (
                  <p>
                    <strong>Resolved Unclear Items:</strong>{' '}
                    {comparison.resolved_unclear_items.join(', ')}
                  </p>
                )}
            </div>
          </section>
        )}

      </div>

      <WorkflowFooter
        onPrevious={onPrevious}
        previousLabel="Previous · Dashboard"
        onNext={onNext}
        nextLabel="Next · Clarity Hub"
      />
    </div>
  )
}
