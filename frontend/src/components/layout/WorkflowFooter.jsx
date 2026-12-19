import { ArrowLeftIcon, ArrowRightIcon } from '../icons/Icons'

export function WorkflowFooter({
  onPrevious,
  previousLabel = 'Previous',
  onNext,
  nextLabel = 'Next',
}) {
  return (
    <nav
      aria-label="Workflow step navigation"
      className="mt-8 flex items-center justify-between gap-4 border-t border-line pt-6"
    >
      {onPrevious ? (
        <button
          type="button"
          onClick={onPrevious}
          className="inline-flex items-center gap-2 rounded-full border border-line-strong bg-offwhite px-5 py-2.5 text-sm font-medium text-ink transition-colors hover:bg-champagne focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy"
        >
          <ArrowLeftIcon className="h-4 w-4" />
          <span>{previousLabel}</span>
        </button>
      ) : (
        <div />
      )}

      {onNext ? (
        <button
          type="button"
          onClick={onNext}
          className="inline-flex items-center gap-2 rounded-full bg-burgundy px-6 py-2.5 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy"
        >
          <span>{nextLabel}</span>
          <ArrowRightIcon className="h-4 w-4" />
        </button>
      ) : (
        <div />
      )}
    </nav>
  )
}
