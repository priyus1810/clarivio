import { RefreshIcon } from '../icons/Icons'

function formatRefreshTimestamp(isoValue) {
  if (!isoValue) return ''
  const date = new Date(isoValue)
  if (Number.isNaN(date.getTime())) return ''
  try {
    return date.toLocaleTimeString([], {
      hour: 'numeric',
      minute: '2-digit',
    })
  } catch {
    return ''
  }
}

export function SectionRefreshControl({
  section,
  label = 'section',
  lastUpdated = '',
  isRefreshing = false,
  disabled = false,
  error = '',
  onRefresh,
  compact = false,
}) {
  if (!onRefresh) return null

  const formattedTime = formatRefreshTimestamp(lastUpdated)

  return (
    <div className="flex flex-col items-end gap-1.5">
      <div className="flex flex-wrap items-center gap-2">
        {formattedTime && (
          <span className="text-[11px] font-medium text-ink-subtle">
            Updated {formattedTime}
          </span>
        )}
        <button
          type="button"
          disabled={isRefreshing || disabled}
          aria-label={`Refresh ${label}`}
          onClick={() => onRefresh(section)}
          className={`inline-flex items-center gap-1.5 rounded-full border border-line-strong bg-offwhite font-medium text-ink transition-colors hover:border-burgundy-border hover:bg-champagne disabled:cursor-not-allowed disabled:opacity-55 ${
            compact ? 'px-2.5 py-1 text-[11px]' : 'px-3.5 py-1.5 text-xs'
          }`}
        >
          <RefreshIcon
            className={`h-3.5 w-3.5 text-burgundy ${
              isRefreshing ? 'animate-spin' : ''
            }`}
          />
          <span>{isRefreshing ? 'Refreshing...' : 'Refresh'}</span>
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-burgundy-border bg-burgundy-soft px-2.5 py-1 text-[11px] text-burgundy"
        >
          <span>{error}</span>
          <button
            type="button"
            disabled={isRefreshing || disabled}
            onClick={() => onRefresh(section)}
            className="font-semibold underline underline-offset-2 hover:opacity-80 disabled:opacity-50"
          >
            Retry
          </button>
        </div>
      )}
    </div>
  )
}

