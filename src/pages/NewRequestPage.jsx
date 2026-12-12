import { CheckIcon, PaperclipIcon } from '../components/icons/Icons'
import { WorkflowFooter } from '../components/layout/WorkflowFooter'

function EmptyState({ message }) {
  return (
    <div className="rounded-xl border border-dashed border-line-strong bg-cream-elevated/70 px-4 py-5 text-center text-xs leading-relaxed text-ink-muted sm:text-sm">
      {message}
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
  isAnalyzing = false,
  analysisError = '',
  onPrevious,
  onNext,
  onGoToDashboard,
}) {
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

  return (
    <div className="flex flex-1 flex-col">
      <header className="mb-6">
        <p className="text-xs font-medium tracking-[0.14em] text-burgundy uppercase">
          NEW INTAKE
        </p>
        <h1 className="mt-1.5 font-display text-3xl font-semibold tracking-[-0.02em] text-ink sm:text-4xl">
          New Request
        </h1>
      </header>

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

        {/* AI Analysis */}
        <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
          <h2 className="border-b border-line pb-3 font-serif text-2xl font-medium text-ink">
            AI Analysis
          </h2>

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
              <EmptyState message="No AI analysis available yet." />
            )}
          </div>
        </section>

        {/* Smart Classification: Exactly Confirmed, Unclear, Missing */}
        <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
          <h2 className="border-b border-line pb-3 font-serif text-2xl font-medium text-ink">
            Smart Classification
          </h2>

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
                    <div
                      key={item.id || idx}
                      className="rounded-lg border border-line bg-offwhite p-3 text-xs leading-relaxed text-ink sm:text-sm"
                    >
                      {renderItemText(item)}
                    </div>
                  ))
                ) : (
                  <EmptyState message="No confirmed information available yet." />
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
                    <div
                      key={item.id || idx}
                      className="rounded-lg border border-burgundy-border/60 bg-offwhite p-3 text-xs leading-relaxed text-ink sm:text-sm"
                    >
                      {renderItemText(item)}
                    </div>
                  ))
                ) : (
                  <EmptyState message="No unclear information available yet." />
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
                    <div
                      key={item.id || idx}
                      className="rounded-lg border border-line bg-offwhite p-3 text-xs leading-relaxed text-ink-muted sm:text-sm"
                    >
                      {renderItemText(item)}
                    </div>
                  ))
                ) : (
                  <EmptyState message="No missing information available yet." />
                )}
              </div>
            </div>
          </div>
        </section>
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
