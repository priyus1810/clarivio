export function DualProgressBar({
  filledPercent,
  filledLabel,
  emptyLabel,
  ariaLabel,
  showLegend = true,
}) {
  const safeFilled = Math.max(
    0,
    Math.min(100, Math.round(Number(filledPercent) || 0))
  )
  const safeEmpty = 100 - safeFilled

  return (
    <div>
      <div
        className="flex h-2.5 w-full overflow-hidden rounded-full border border-line-strong/80 bg-offwhite"
        role="progressbar"
        aria-label={ariaLabel}
        aria-valuenow={safeFilled}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        {safeFilled > 0 && (
          <div
            className="h-full bg-burgundy transition-all duration-300"
            style={{ width: `${safeFilled}%` }}
            title={filledLabel ? `${filledLabel}: ${safeFilled}%` : `${safeFilled}%`}
          />
        )}
      </div>

      {showLegend && (
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs font-medium">
          <span className="inline-flex items-center gap-1.5 text-burgundy">
            <span
              className="h-2.5 w-2.5 rounded-full bg-burgundy"
              aria-hidden="true"
            />
            {filledLabel}: {safeFilled}%
          </span>
          <span className="inline-flex items-center gap-1.5 text-ink-muted">
            <span
              className="h-2.5 w-2.5 rounded-full border border-line-strong bg-offwhite"
              aria-hidden="true"
            />
            {emptyLabel}: {safeEmpty}%
          </span>
        </div>
      )}
    </div>
  )
}

