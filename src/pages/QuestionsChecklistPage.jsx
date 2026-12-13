import { useState } from 'react'
import { SectionRefreshControl } from '../components/common/SectionRefreshControl'
import { CheckIcon, CopyIcon } from '../components/icons/Icons'
import { WorkflowFooter } from '../components/layout/WorkflowFooter'

export function QuestionsChecklistPage({
  project,
  jobProgress = null,
  isReanalyzingProject = false,
  refreshingSections = {},
  sectionErrors = {},
  onRefreshSection,
  onToggleChecklistItem,
  onAddChecklistItem,
  onSubmitClarifications,
  onPrevious,
  onNext,
  onGoToDashboard,
}) {
  const [copiedSection, setCopiedSection] = useState(null)
  const [draftAnswers, setDraftAnswers] = useState({})
  const [isReanalyzing, setIsReanalyzing] = useState(false)
  const [answersError, setAnswersError] = useState('')
  const [newItemTitle, setNewItemTitle] = useState('')
  const [isAddingItem, setIsAddingItem] = useState(false)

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

  const handleSubmitClientAnswers = async (event) => {
    event.preventDefault()
    if (!onSubmitClarifications || !project) return
    const answered = clarificationQuestions
      .map((q) => {
        const qText = typeof q === 'string' ? q : q.text
        const key = q.id || qText
        const ans = (draftAnswers[key] || '').trim()
        return ans ? { question: qText, answer: ans } : null
      })
      .filter(Boolean)

    if (answered.length === 0) {
      setAnswersError('Enter at least one client answer before re-analysing.')
      return
    }
    setAnswersError('')
    setIsReanalyzing(true)
    try {
      await onSubmitClarifications(project, answered, true)
      setDraftAnswers({})
    } catch (err) {
      setAnswersError(
        err?.message || 'Unable to submit clarification answers.'
      )
    } finally {
      setIsReanalyzing(false)
    }
  }

  const isQuestionsPending =
    jobProgress?.pendingPages?.includes('questions_checklist') &&
    (jobProgress.status === 'queued' || jobProgress.status === 'running')

  const handleAddDeliverable = async (event) => {
    event.preventDefault()
    if (!onAddChecklistItem || !project || !newItemTitle.trim()) return
    setIsAddingItem(true)
    try {
      await onAddChecklistItem(project.projectId, { title: newItemTitle.trim() })
      setNewItemTitle('')
    } catch (err) {
      setAnswersError(err?.message || 'Unable to add deliverable.')
    } finally {
      setIsAddingItem(false)
    }
  }

  return (
    <div className="flex flex-1 flex-col">
      <header className="mb-6">
        <h1 className="font-display text-3xl font-semibold tracking-[-0.02em] text-ink sm:text-4xl">
          Questions &amp; Checklist
        </h1>
        {isQuestionsPending && (
          <p
            role="status"
            className="mt-3 rounded-xl border border-line bg-offwhite px-4 py-2.5 text-xs text-ink-muted"
          >
            Generating client clarification questions and deliverables checklist in background...
          </p>
        )}
      </header>

      <div className="grid flex-1 gap-6 lg:grid-cols-2">
        {/* Clarification Questions */}
        <section className="flex flex-col rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-4">
            <div>
              <h2 className="font-serif text-2xl font-medium text-ink">
                Clarification Questions
              </h2>
              <p className="mt-1 text-xs text-ink-muted">
                {clarificationQuestions.length}{' '}
                {clarificationQuestions.length === 1 ? 'question' : 'questions'}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <SectionRefreshControl
                compact
                section="questions"
                label="Clarification Questions"
                lastUpdated={
                  project.sectionTimestamps?.questions || project.updatedAt
                }
                isRefreshing={Boolean(refreshingSections.questions)}
                disabled={isReanalyzingProject}
                error={sectionErrors.questions || ''}
                onRefresh={onRefreshSection}
              />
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
          </div>

          {clarificationQuestions.length > 0 ? (
            <form onSubmit={handleSubmitClientAnswers} className="mt-5 space-y-4">
              <ol className="space-y-3">
                {clarificationQuestions.map((question, index) => {
                  const qText =
                    typeof question === 'string' ? question : question.text
                  const qKey = question.id || qText
                  const inputId = `clarify-answer-${index}`
                  return (
                    <li
                      key={qKey || index}
                      className="space-y-2 rounded-xl border border-line bg-cream-elevated px-4 py-3.5 text-sm leading-relaxed text-ink"
                    >
                      <div className="flex gap-3">
                        <span className="font-serif text-base font-semibold text-burgundy">
                          {String(index + 1).padStart(2, '0')}
                        </span>
                        <div className="flex-1">
                          <span>{qText}</span>
                          {question.savedAnswer && (
                            <p className="mt-1.5 rounded-lg border border-line bg-offwhite px-2.5 py-1.5 text-xs text-ink-muted">
                              <strong className="font-medium text-ink">Client Reply:</strong>{' '}
                              {question.savedAnswer}
                            </p>
                          )}
                        </div>
                      </div>
                      {onSubmitClarifications && (
                        <div>
                          <label htmlFor={inputId} className="sr-only">
                            Client answer for question {index + 1}
                          </label>
                          <input
                            id={inputId}
                            type="text"
                            value={draftAnswers[qKey] || ''}
                            onChange={(e) => {
                              setDraftAnswers((prev) => ({
                                ...prev,
                                [qKey]: e.target.value,
                              }))
                              if (answersError) setAnswersError('')
                            }}
                            placeholder="Optional: paste client reply here..."
                            className="w-full rounded-lg border border-line-strong bg-offwhite px-3 py-1.5 text-xs text-ink placeholder:text-ink-subtle focus:border-burgundy focus:outline-none"
                          />
                        </div>
                      )}
                    </li>
                  )
                })}
              </ol>

              {onSubmitClarifications && (
                <>
                  {answersError && (
                    <p
                      role="alert"
                      className="rounded-lg border border-burgundy-border bg-burgundy-soft px-3 py-2 text-xs text-burgundy"
                    >
                      {answersError}
                    </p>
                  )}
                  <div className="flex justify-end">
                    <button
                      type="submit"
                      disabled={isReanalyzing}
                      className="rounded-full bg-burgundy px-4 py-2 text-xs font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover disabled:cursor-not-allowed disabled:opacity-55"
                    >
                      {isReanalyzing
                        ? 'Re-Analysing Answers...'
                        : 'Save Client Answers & Re-Analyse'}
                    </button>
                  </div>
                </>
              )}
            </form>
          ) : (
            <div className="mt-5 flex flex-1 items-center justify-center rounded-xl border border-dashed border-line-strong bg-cream-elevated/70 p-6 text-center text-sm text-ink-muted">
              No clarification questions available.
            </div>
          )}
        </section>

        {/* Deliverables Checklist */}
        <section className="flex flex-col rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-4">
            <div>
              <h2 className="font-serif text-2xl font-medium text-ink">
                Deliverables Checklist
              </h2>
              <p className="mt-1 text-xs text-ink-muted">
                {completedCount} of {deliverablesChecklist.length} completed
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <SectionRefreshControl
                compact
                section="checklist"
                label="Deliverables Checklist"
                lastUpdated={
                  project.sectionTimestamps?.checklist || project.updatedAt
                }
                isRefreshing={Boolean(refreshingSections.checklist)}
                disabled={isReanalyzingProject}
                error={sectionErrors.checklist || ''}
                onRefresh={onRefreshSection}
              />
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
          </div>

          {deliverablesChecklist.length > 0 ? (
            <ul className="mt-5 space-y-2.5">
              {deliverablesChecklist.map((item) => (
                <li
                  key={item.id}
                  className="rounded-xl border border-line bg-cream-elevated px-4 py-3.5 transition-colors hover:border-burgundy-border"
                >
                  <div className="flex items-start gap-3">
                    <label
                      htmlFor={`deliverable-${item.id}`}
                      className="flex flex-1 cursor-pointer items-start gap-3"
                    >
                      <input
                        id={`deliverable-${item.id}`}
                        type="checkbox"
                        checked={Boolean(item.completed)}
                        onChange={() =>
                          onToggleChecklistItem(
                            project.projectId,
                            item.id,
                            'completed'
                          )
                        }
                        className="mt-0.5 h-4 w-4 shrink-0 rounded border-line-strong accent-burgundy"
                      />
                      <span className="flex-1">
                        <span
                          className={`block text-sm leading-relaxed ${
                            item.completed
                              ? 'text-ink-subtle line-through'
                              : 'text-ink'
                          }`}
                        >
                          {item.text}
                        </span>
                        {item.description && (
                          <span className="mt-0.5 block text-xs text-ink-muted">
                            {item.description}
                          </span>
                        )}
                      </span>
                    </label>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <div className="mt-5 flex flex-1 items-center justify-center rounded-xl border border-dashed border-line-strong bg-cream-elevated/70 p-6 text-center text-sm text-ink-muted">
              No deliverables checklist items available.
            </div>
          )}

          {onAddChecklistItem && (
            <form
              onSubmit={handleAddDeliverable}
              className="mt-4 flex flex-wrap gap-2 border-t border-line pt-4"
            >
              <label htmlFor="add-deliverable-input" className="sr-only">
                Add deliverable item
              </label>
              <input
                id="add-deliverable-input"
                type="text"
                value={newItemTitle}
                onChange={(e) => setNewItemTitle(e.target.value)}
                placeholder="Add custom deliverable..."
                className="min-w-[180px] flex-1 rounded-full border border-line-strong bg-cream-elevated px-4 py-2 text-xs text-ink placeholder:text-ink-subtle focus:border-burgundy focus:outline-none sm:text-sm"
              />
              <button
                type="submit"
                disabled={isAddingItem || !newItemTitle.trim()}
                className="rounded-full border border-burgundy-border bg-burgundy-soft px-4 py-2 text-xs font-medium text-burgundy transition-colors hover:bg-burgundy hover:text-burgundy-contrast disabled:opacity-55"
              >
                {isAddingItem ? 'Adding...' : 'Add Deliverable'}
              </button>
            </form>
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
