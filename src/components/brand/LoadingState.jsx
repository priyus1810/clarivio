import { ClarivioLogo } from '../brand/ClarivioLogo'

export function LoadingState({ message = 'Loading...' }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex flex-1 flex-col items-center justify-center gap-4 px-6 py-12 text-center"
    >
      <ClarivioLogo size="lg" showWordmark />
      <p className="text-sm text-ink-muted">{message}</p>
    </div>
  )
}
