import { Fragment, useState } from 'react'
import { DocumentCheckIcon, NavIcon } from '../components/icons/Icons'
import { WorkflowFooter } from '../components/layout/WorkflowFooter'

const CLARITY_TABS = [
  { id: 'evidence', label: 'Evidence Tracking' },
  { id: 'vague', label: 'Vague Word Usage' },
  { id: 'clarity', label: 'Project Clarity' },
]

function HighlightedRequest({ text, vagueWords }) {
  const terms = vagueWords
    .map((v) => (typeof v === 'string' ? v : v.term))
    .filter((t) => t && !t.includes(' '))

  if (terms.length === 0) {
    return <span>{text}</span>
  }

  const pattern = new RegExp(`\\b(${terms.join('|')})\\b`, 'gi')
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
  const projectClarity = clarityHub.projectClarity

  return (
    <div className="flex flex-1 flex-col justify-center">
      <section className="rounded-[28px] border border-line-strong/80 bg-champagne/80 p-6 shadow-[0_14px_38px_rgba(26,22,21,0.06)] sm:p-8">
        <h1 className="font-display text-3xl font-semibold tracking-[-0.02em] text-ink sm:text-[34px]">
          Clarity Hub
        </h1>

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
                    ? 'bg-burgundy text-burgundy-contrast shadow-[0_2px_8px_rgba(109,31,53,0.18)]'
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
              {evidenceTracking.length > 0 ? (
                evidenceTracking.map((item, idx) => (
                  <div
                    key={item.id || idx}
                    className="flex items-start gap-3.5 rounded-xl border border-line/80 bg-cream-elevated px-4 py-3.5"
                  >
                    <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-burgundy-border bg-burgundy-soft text-burgundy">
                      <DocumentCheckIcon className="h-5 w-5" />
                    </span>
                    <div className="min-w-0 flex-1">
                      {item.source && (
                        <span className="text-xs text-ink-subtle">
                          {item.source}
                        </span>
                      )}
                      <p className="mt-0.5 text-sm leading-relaxed text-ink">
                        {item.excerpt || item.text || String(item)}
                      </p>
                    </div>
                  </div>
                ))
              ) : (
                <div className="rounded-xl border border-dashed border-line-strong bg-cream-elevated/70 px-4 py-8 text-center text-sm text-ink-muted">
                  No evidence tracking results available yet.
                </div>
              )}
            </div>
          )}

          {activeTab === 'vague' && (
            <div className="space-y-4">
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
                        <div className="min-w-0 flex-1">
                          {term && (
                            <span className="inline-block rounded-full bg-burgundy px-2.5 py-0.5 text-xs font-medium text-burgundy-contrast">
                              &ldquo;{term}&rdquo;
                            </span>
                          )}
                          {reason && (
                            <p className="mt-1.5 text-sm text-ink">{reason}</p>
                          )}
                          {suggestion && (
                            <p className="mt-1 text-xs leading-relaxed text-ink-muted sm:text-sm">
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
                  No vague words detected yet.
                </div>
              )}
            </div>
          )}

          {activeTab === 'clarity' && (
            <div>
              {projectClarity ? (
                <div className="space-y-5">
                  <div className="flex flex-wrap items-center justify-between gap-4 border-b border-line pb-4">
                    <div className="flex items-start gap-3.5">
                      <span className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-burgundy-border bg-burgundy-soft text-burgundy">
                        <NavIcon id="clarity-hub" className="h-5 w-5" />
                      </span>
                      <div>
                        <h2 className="font-serif text-xl font-medium text-ink">
                          Project Clarity
                        </h2>
                        {projectClarity.summary && (
                          <p className="mt-0.5 text-sm text-ink-muted">
                            {projectClarity.summary}
                          </p>
                        )}
                      </div>
                    </div>

                    {typeof projectClarity.score === 'number' && (
                      <div className="text-left sm:text-right">
                        <span className="font-display text-3xl font-semibold text-burgundy">
                          {projectClarity.score}%
                        </span>
                      </div>
                    )}
                  </div>

                  {Array.isArray(projectClarity.dimensions) &&
                    projectClarity.dimensions.length > 0 && (
                      <div className="grid gap-3.5 sm:grid-cols-2">
                        {projectClarity.dimensions.map((dim) => (
                          <div
                            key={dim.label}
                            className="rounded-xl border border-line bg-cream-elevated px-4 py-3.5"
                          >
                            <div className="flex items-center justify-between text-xs font-medium">
                              <span className="text-ink">{dim.label}</span>
                              <span className="text-burgundy">
                                {dim.score}%
                              </span>
                            </div>
                            <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-champagne">
                              <div
                                className="h-full rounded-full bg-burgundy transition-all duration-300"
                                style={{ width: `${dim.score}%` }}
                              />
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                </div>
              ) : (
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
