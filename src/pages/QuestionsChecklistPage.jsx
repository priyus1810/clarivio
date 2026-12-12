import { useState } from 'react'
import { CheckIcon, CopyIcon } from '../components/icons/Icons'
import { WorkflowFooter } from '../components/layout/WorkflowFooter'

export function QuestionsChecklistPage({
  project,
  onToggleChecklistItem,
  onPrevious,
  onNext,
  onGoToDashboard,
}) {
  const [copiedSection, setCopiedSection] = useState(null)

  const copyText = async (key, content) => {
    try {
      await navigator.clipboard?.writeText(content)
    } catch {
      // Ignore clipboard permission errors
    }
    setCopiedSection(key)
    window.setTimeout(() => {
      setCopiedSection((prev) => (prev === key ? null : prev))
    }, 1800)
  }

  if (!project) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center py-12">
        <div className="w-full max-w-xl rounded-2xl border border-line-strong/80 bg-offwhite p-8 text-center">
          <h1 className="font-display text-3xl font-semibold text-ink">
            Questions &amp; Checklist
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

  const qc = project.questionsAndChecklist || {}
  const clarificationQuestions = qc.clarificationQuestions || []
  const deliverablesChecklist = qc.deliverablesChecklist || []
  const completedCount = deliverablesChecklist.filter((item) => item.completed).length

  const handleCopyQuestions = () => {
    if (clarificationQuestions.length === 0) return
    const formatted = clarificationQuestions
      .map((q, index) => `${index + 1}. ${typeof q === 'string' ? q : q.text}`)
      .join('\n')
    copyText('questions', formatted)
  }

  const handleCopyChecklist = () => {
    if (deliverablesChecklist.length === 0) return
    const formatted = deliverablesChecklist
      .map((item) => `- [${item.completed ? 'x' : ' '}] ${item.text}`)
      .join('\n')
    copyText('checklist', formatted)
  }

  return (
    <div className="flex flex-1 flex-col">
      <header className="mb-6">
        <h1 className="font-display text-3xl font-semibold tracking-[-0.02em] text-ink sm:text-4xl">
          Questions &amp; Checklist
        </h1>
      </header>

      <div className="grid flex-1 gap-6 lg:grid-cols-2">
        {/* Clarification Questions */}
        <section className="flex flex-col rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
          <div className="flex items-start justify-between gap-3 border-b border-line pb-4">
            <div>
              <h2 className="font-serif text-2xl font-medium text-ink">
                Clarification Questions
              </h2>
              <p className="mt-1 text-xs text-ink-muted">
                {clarificationQuestions.length}{' '}
                {clarificationQuestions.length === 1 ? 'question' : 'questions'}
              </p>
            </div>

            {clarificationQuestions.length > 0 && (
              <button
                type="button"
                onClick={handleCopyQuestions}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-burgundy-border bg-burgundy-soft px-3.5 py-1.5 text-xs font-medium text-burgundy transition-colors hover:bg-burgundy hover:text-burgundy-contrast"
              >
                {copiedSection === 'questions' ? (
                  <>
                    <CheckIcon className="h-3.5 w-3.5" />
                    <span>Copied</span>
                  </>
                ) : (
                  <>
                    <CopyIcon className="h-3.5 w-3.5" />
                    <span>Copy Questions</span>
                  </>
                )}
              </button>
            )}
          </div>

          {clarificationQuestions.length > 0 ? (
            <ol className="mt-5 space-y-3">
              {clarificationQuestions.map((question, index) => (
                <li
                  key={question.id || index}
                  className="flex gap-3 rounded-xl border border-line bg-cream-elevated px-4 py-3.5 text-sm leading-relaxed text-ink"
                >
                  <span className="font-serif text-base font-semibold text-burgundy">
                    {String(index + 1).padStart(2, '0')}
                  </span>
                  <span>
                    {typeof question === 'string' ? question : question.text}
                  </span>
                </li>
              ))}
            </ol>
          ) : (
            <div className="mt-5 flex flex-1 items-center justify-center rounded-xl border border-dashed border-line-strong bg-cream-elevated/70 p-6 text-center text-sm text-ink-muted">
              No clarification questions available.
            </div>
          )}
        </section>

        {/* Deliverables Checklist */}
        <section className="flex flex-col rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
          <div className="flex items-start justify-between gap-3 border-b border-line pb-4">
            <div>
              <h2 className="font-serif text-2xl font-medium text-ink">
                Deliverables Checklist
              </h2>
              <p className="mt-1 text-xs text-ink-muted">
                {completedCount} of {deliverablesChecklist.length} completed
              </p>
            </div>

            {deliverablesChecklist.length > 0 && (
              <button
                type="button"
                onClick={handleCopyChecklist}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-burgundy-border bg-burgundy-soft px-3.5 py-1.5 text-xs font-medium text-burgundy transition-colors hover:bg-burgundy hover:text-burgundy-contrast"
              >
                {copiedSection === 'checklist' ? (
                  <>
                    <CheckIcon className="h-3.5 w-3.5" />
                    <span>Copied</span>
                  </>
                ) : (
                  <>
                    <CopyIcon className="h-3.5 w-3.5" />
                    <span>Copy Checklist</span>
                  </>
                )}
              </button>
            )}
          </div>

          {deliverablesChecklist.length > 0 ? (
            <ul className="mt-5 space-y-2.5">
              {deliverablesChecklist.map((item) => (
                <li key={item.id}>
                  <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-line bg-cream-elevated px-4 py-3.5 transition-colors hover:border-burgundy-border">
                    <input
                      type="checkbox"
                      checked={Boolean(item.completed)}
                      onChange={() =>
                        onToggleChecklistItem(project.projectId, item.id)
                      }
                      className="mt-0.5 h-4 w-4 shrink-0 rounded border-line-strong accent-burgundy"
                    />
                    <span
                      className={`text-sm leading-relaxed ${
                        item.completed
                          ? 'text-ink-subtle line-through'
                          : 'text-ink'
                      }`}
                    >
                      {item.text}
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          ) : (
            <div className="mt-5 flex flex-1 items-center justify-center rounded-xl border border-dashed border-line-strong bg-cream-elevated/70 p-6 text-center text-sm text-ink-muted">
              No deliverables checklist items available.
            </div>
          )}
        </section>
      </div>

      <WorkflowFooter
        onPrevious={onPrevious}
        previousLabel="Previous · Visual Resource"
        onNext={onNext}
        nextLabel="Next · Project Brief"
      />
    </div>
  )
}
