import { useEffect, useState } from 'react'
import { CheckIcon, CloseIcon, CopyIcon } from '../components/icons/Icons'
import { WorkflowFooter } from '../components/layout/WorkflowFooter'

export function VisualResourcePage({
  project,
  onPrevious,
  onNext,
  onGoToDashboard,
}) {
  const [copiedKey, setCopiedKey] = useState(null)
  const [previewItem, setPreviewItem] = useState(null)

  useEffect(() => {
    if (!previewItem) return
    function handleKeyDown(event) {
      if (event.key === 'Escape') {
        setPreviewItem(null)
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [previewItem])

  const handleCopy = async (key, value) => {
    try {
      await navigator.clipboard?.writeText(value)
    } catch {
      // Clipboard fallback ignored if restricted
    }
    setCopiedKey(key)
    window.setTimeout(() => {
      setCopiedKey((prev) => (prev === key ? null : prev))
    }, 1600)
  }

  if (!project) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center py-12">
        <div className="w-full max-w-xl rounded-2xl border border-line-strong/80 bg-offwhite p-8 text-center">
          <h1 className="font-display text-3xl font-semibold text-ink">
            Visual Resource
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

  const visualResources = project.visualResources || {}
  const visualSuggestions = visualResources.visualSuggestions || []
  const moodboards = visualResources.moodboards || []
  const referenceImages = visualResources.referenceImages || []
  const designRecommendations = visualResources.designRecommendations || []

  const hasAnyVisuals =
    visualSuggestions.length > 0 ||
    moodboards.length > 0 ||
    referenceImages.length > 0 ||
    designRecommendations.length > 0

  return (
    <div className="flex flex-1 flex-col">
      <header className="mb-6">
        <h1 className="font-display text-3xl font-semibold tracking-[-0.02em] text-ink sm:text-4xl">
          Visual Resource
        </h1>
      </header>

      <div className="flex-1 space-y-6">
        {!hasAnyVisuals ? (
          <section className="flex flex-1 items-center justify-center rounded-2xl border border-line-strong/80 bg-offwhite p-10 text-center shadow-[0_8px_24px_rgba(26,22,21,0.04)]">
            <div className="max-w-md space-y-2">
              <p className="font-serif text-xl font-medium text-ink">
                No visual resources generated
              </p>
              <p className="text-sm leading-relaxed text-ink-muted">
                AI-generated visual suggestions, moodboards, reference images,
                and design recommendations will appear here once generated for
                this project.
              </p>
            </div>
          </section>
        ) : (
          <>
            {(moodboards.length > 0 || referenceImages.length > 0) && (
              <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
                <h2 className="border-b border-line pb-4 font-serif text-2xl font-medium text-ink">
                  Moodboards &amp; Reference Images
                </h2>

                <div className="mt-5 grid gap-5 md:grid-cols-3">
                  {[...moodboards, ...referenceImages].map((item, idx) => {
                    const key = item.id || `vis-${idx}`
                    const promptKey = `prompt-${key}`
                    const isCopied = copiedKey === promptKey
                    return (
                      <article
                        key={key}
                        className="flex flex-col overflow-hidden rounded-xl border border-line bg-cream-elevated transition-colors hover:border-burgundy-border"
                      >
                        {item.imageUrl && (
                          <button
                            type="button"
                            onClick={() => setPreviewItem(item)}
                            className="group relative aspect-[4/3] w-full overflow-hidden border-b border-line bg-champagne/40 text-left"
                            aria-label={`Preview ${item.title || 'visual'}`}
                          >
                            <img
                              src={item.imageUrl}
                              alt={item.title || 'Generated visual'}
                              className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                            />
                          </button>
                        )}

                        <div className="flex flex-1 flex-col justify-between p-4">
                          <div>
                            {item.category && (
                              <span className="text-[11px] font-medium tracking-[0.1em] text-burgundy uppercase">
                                {item.category}
                              </span>
                            )}
                            {item.title && (
                              <h3 className="mt-1 font-serif text-lg font-medium text-ink">
                                {item.title}
                              </h3>
                            )}
                            {(item.prompt || item.description) && (
                              <p className="mt-1.5 text-xs leading-relaxed text-ink-muted">
                                {item.prompt || item.description}
                              </p>
                            )}
                          </div>

                          {(item.imageUrl || item.prompt) && (
                            <div className="mt-4 flex items-center justify-between gap-2 border-t border-line pt-3">
                              {item.imageUrl ? (
                                <button
                                  type="button"
                                  onClick={() => setPreviewItem(item)}
                                  className="rounded-full border border-line-strong bg-offwhite px-3.5 py-1.5 text-xs font-medium text-ink transition-colors hover:border-burgundy-border hover:bg-champagne"
                                >
                                  Preview
                                </button>
                              ) : (
                                <span />
                              )}

                              {item.prompt && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    handleCopy(promptKey, item.prompt)
                                  }
                                  className="inline-flex items-center gap-1 text-xs font-medium text-burgundy hover:text-burgundy-hover"
                                >
                                  {isCopied ? (
                                    <>
                                      <CheckIcon className="h-3.5 w-3.5" />
                                      <span>Copied</span>
                                    </>
                                  ) : (
                                    <>
                                      <CopyIcon className="h-3.5 w-3.5" />
                                      <span>Copy Prompt</span>
                                    </>
                                  )}
                                </button>
                              )}
                            </div>
                          )}
                        </div>
                      </article>
                    )
                  })}
                </div>
              </section>
            )}

            {(visualSuggestions.length > 0 ||
              designRecommendations.length > 0) && (
              <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
                <div className="grid gap-8 lg:grid-cols-2">
                  <div>
                    <h2 className="font-serif text-2xl font-medium text-ink">
                      Visual Suggestions
                    </h2>
                    {visualSuggestions.length > 0 ? (
                      <div className="mt-4 space-y-3">
                        {visualSuggestions.map((item, idx) => (
                          <div
                            key={item.id || idx}
                            className="rounded-xl border border-line bg-cream-elevated p-4"
                          >
                            {item.title && (
                              <h3 className="font-serif text-lg font-medium text-burgundy">
                                {item.title}
                              </h3>
                            )}
                            <p className="mt-1 text-sm leading-relaxed text-ink-muted">
                              {item.notes || item.description || String(item)}
                            </p>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="mt-4 text-sm text-ink-muted">
                        No visual suggestions available.
                      </p>
                    )}
                  </div>

                  <div>
                    <h2 className="font-serif text-2xl font-medium text-ink">
                      Design Recommendations
                    </h2>
                    {designRecommendations.length > 0 ? (
                      <div className="mt-4 divide-y divide-line rounded-xl border border-line bg-cream-elevated">
                        {designRecommendations.map((item, idx) => (
                          <div key={item.id || idx} className="px-4 py-3.5">
                            {item.title && (
                              <p className="text-sm font-medium text-ink">
                                {item.title}
                              </p>
                            )}
                            <p className="mt-0.5 text-xs leading-relaxed text-ink-muted sm:text-sm">
                              {item.description || item.detail || String(item)}
                            </p>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="mt-4 text-sm text-ink-muted">
                        No design recommendations available.
                      </p>
                    )}
                  </div>
                </div>
              </section>
            )}
          </>
        )}
      </div>

      <WorkflowFooter
        onPrevious={onPrevious}
        previousLabel="Previous · Clarity Hub"
        onNext={onNext}
        nextLabel="Next · Questions & Checklist"
      />

      {previewItem && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="visual-preview-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/45 p-4 backdrop-blur-[2px]"
          onClick={() => setPreviewItem(null)}
        >
          <div
            className="w-full max-w-3xl overflow-hidden rounded-2xl border border-line-strong bg-offwhite shadow-[0_20px_50px_rgba(26,22,21,0.22)]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-line px-5 py-4 sm:px-6">
              <div>
                {previewItem.category && (
                  <span className="text-[11px] font-medium tracking-[0.12em] text-burgundy uppercase">
                    {previewItem.category}
                  </span>
                )}
                <h3
                  id="visual-preview-title"
                  className="mt-0.5 font-serif text-xl font-medium text-ink"
                >
                  {previewItem.title || 'Visual Preview'}
                </h3>
              </div>

              <button
                type="button"
                onClick={() => setPreviewItem(null)}
                aria-label="Close visual preview"
                className="rounded-lg p-1.5 text-ink-muted transition-colors hover:bg-champagne hover:text-ink"
              >
                <CloseIcon className="h-5 w-5" />
              </button>
            </div>

            <div className="bg-champagne/40 p-4 sm:p-6">
              <img
                src={previewItem.imageUrl}
                alt={previewItem.title || 'Visual preview'}
                className="mx-auto max-h-[60dvh] w-full rounded-xl border border-line object-contain"
              />
            </div>

            {previewItem.prompt && (
              <div className="border-t border-line px-5 py-4 text-xs leading-relaxed text-ink-muted sm:px-6 sm:text-sm">
                {previewItem.prompt}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
