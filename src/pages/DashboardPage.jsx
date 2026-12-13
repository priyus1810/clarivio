import { useRef, useState } from 'react'
import { ClarivioLogo } from '../components/brand/ClarivioLogo'
import { CloseIcon, PaperclipIcon } from '../components/icons/Icons'

export function DashboardPage({ user, onSubmitRequest }) {
  const [requestText, setRequestText] = useState('')
  const [attachedFiles, setAttachedFiles] = useState([])
  const [validationError, setValidationError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const textareaRef = useRef(null)
  const fileInputRef = useRef(null)

  const trimmedText = requestText.trim()
  const displayUsername = user?.username || user?.fullName || 'User'

  const adjustTextareaHeight = (el) => {
    if (!el) return
    el.style.height = 'auto'
    const nextHeight = Math.min(Math.max(el.scrollHeight, 148), 320)
    el.style.height = `${nextHeight}px`
  }

  const handleTextChange = (event) => {
    setRequestText(event.target.value)
    if (validationError) setValidationError('')
    adjustTextareaHeight(event.target)
  }

  const handleFileChange = (event) => {
    const files = Array.from(event.target.files || [])
    if (files.length > 0) {
      setAttachedFiles((prev) => [
        ...prev,
        ...files.map((file) => ({
          id: `${file.name}-${file.size}-${Date.now()}`,
          name: file.name,
          size: file.size,
          type: file.type,
        })),
      ])
    }
    event.target.value = ''
  }

  const submitRequest = async () => {
    if (!trimmedText) {
      setValidationError('Please enter or paste a client request before submitting.')
      return
    }
    setValidationError('')
    setIsSubmitting(true)
    try {
      await onSubmitRequest({
        originalClientMessage: trimmedText,
        attachments: attachedFiles,
      })
      setRequestText('')
      setAttachedFiles([])
    } catch (err) {
      setValidationError(err?.message || 'Unable to save request.')
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleSubmit = (event) => {
    event.preventDefault()
    submitRequest()
  }

  const handleKeyDown = (event) => {
    if (
      event.key === 'Enter' &&
      !event.shiftKey &&
      !event.nativeEvent.isComposing
    ) {
      event.preventDefault()
      submitRequest()
    }
  }

  return (
    <div className="flex flex-1 flex-col items-center justify-center py-6 sm:py-10">
      <div className="w-full max-w-2xl">
        <header className="mb-8 text-center sm:mb-10">
          <div className="mb-3 flex justify-center">
            <ClarivioLogo size="sm" showWordmark />
          </div>
          <h1 className="mt-2 font-display text-4xl leading-tight font-semibold tracking-[-0.025em] text-ink sm:text-5xl">
            Welcome, {displayUsername}!!!
          </h1>
          <p className="mx-auto mt-3 max-w-xl text-base leading-relaxed text-ink-muted sm:text-lg">
            Turn your client&apos;s raw message into clear project
            requirements and a structured brief.
          </p>
        </header>

        <form
          onSubmit={handleSubmit}
          className="rounded-2xl border border-line-strong/80 bg-offwhite p-4 shadow-[0_10px_30px_rgba(26,22,21,0.06)] transition-colors focus-within:border-burgundy-border sm:p-5"
        >
          <label htmlFor="client-request-input" className="sr-only">
            Client project request
          </label>
          <textarea
            ref={textareaRef}
            id="client-request-input"
            rows={5}
            value={requestText}
            onChange={handleTextChange}
            onKeyDown={handleKeyDown}
            placeholder="Paste your client's project request here..."
            className="min-h-[148px] max-h-[320px] w-full resize-none bg-transparent text-sm leading-relaxed text-ink placeholder:text-ink-subtle focus:outline-none sm:text-base"
          />

          {attachedFiles.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {attachedFiles.map((file) => (
                <span
                  key={file.id}
                  className="inline-flex max-w-full items-center gap-2 rounded-lg border border-line bg-champagne/60 px-3 py-1.5 text-xs text-ink-muted"
                >
                  <PaperclipIcon className="h-3.5 w-3.5 shrink-0 text-burgundy" />
                  <span className="truncate font-medium text-ink">
                    {file.name}
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      setAttachedFiles((prev) =>
                        prev.filter((item) => item.id !== file.id)
                      )
                    }
                    aria-label={`Remove ${file.name}`}
                    className="ml-0.5 rounded p-0.5 text-ink-subtle transition-colors hover:bg-champagne-hover hover:text-ink"
                  >
                    <CloseIcon className="h-3.5 w-3.5" />
                  </button>
                </span>
              ))}
            </div>
          )}

          {validationError && (
            <p
              role="alert"
              className="mt-3 rounded-lg border border-burgundy-border bg-burgundy-soft px-3 py-2 text-xs text-burgundy"
            >
              {validationError}
            </p>
          )}

          <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-line/80 pt-3.5">
            <div className="flex items-center gap-3">
              <input
                ref={fileInputRef}
                type="file"
                multiple
                onChange={handleFileChange}
                className="sr-only"
                aria-label="Select files to attach"
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                aria-label="Attach file"
                title="Attach file"
                className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-line bg-cream-elevated text-ink-muted transition-colors hover:border-line-strong hover:bg-champagne hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy"
              >
                <PaperclipIcon className="h-[18px] w-[18px]" />
              </button>

              <span className="hidden text-xs text-ink-subtle sm:inline">
                Enter to submit · Shift + Enter for new line
              </span>
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="inline-flex items-center justify-center rounded-full bg-burgundy px-6 py-2.5 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy disabled:cursor-not-allowed disabled:opacity-55"
            >
              {isSubmitting ? 'Saving...' : 'Analyse'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
