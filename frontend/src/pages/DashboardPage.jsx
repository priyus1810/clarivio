import { useRef, useState } from 'react'
import { ClarivioLogo } from '../components/brand/ClarivioLogo'
import { CloseIcon, PaperclipIcon } from '../components/icons/Icons'
import { getPreferredGreetingName } from '../types/models'

const TEXT_FILE_EXTENSIONS = /\.(txt|md|markdown|csv|json|log|html|htm|xml|yaml|yml|rtf)$/i
const MAX_READABLE_ATTACHMENT_BYTES = 256 * 1024

export function DashboardPage({
  user,
  draftText = '',
  draftAttachments = [],
  onDraftChange,
  onSubmitRequest,
}) {
  const [requestText, setRequestText] = useState(draftText)
  const [attachedFiles, setAttachedFiles] = useState(draftAttachments)
  const [validationError, setValidationError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const submitLockRef = useRef(false)
  const textareaRef = useRef(null)
  const fileInputRef = useRef(null)

  const trimmedText = requestText.trim()
  const preferredGreetingName = getPreferredGreetingName(user)
  const welcomeHeading = preferredGreetingName
    ? `Welcome, ${preferredGreetingName}!`
    : 'Welcome!'

  const adjustTextareaHeight = (el) => {
    if (!el) return
    el.style.height = 'auto'
    const nextHeight = Math.min(Math.max(el.scrollHeight, 148), 320)
    el.style.height = `${nextHeight}px`
  }

  const handleTextChange = (event) => {
    const nextValue = event.target.value
    setRequestText(nextValue)
    onDraftChange?.({ text: nextValue })
    if (validationError) setValidationError('')
    adjustTextareaHeight(event.target)
  }

  const handleFileChange = async (event) => {
    const files = Array.from(event.target.files || [])
    if (files.length > 0) {
      const processed = await Promise.all(
        files.map(async (file) => {
          const isReadableType =
            file.type.startsWith('text/') ||
            TEXT_FILE_EXTENSIONS.test(file.name)
          let contentText = ''
          if (isReadableType && file.size <= MAX_READABLE_ATTACHMENT_BYTES) {
            try {
              contentText = (await file.text()).trim()
            } catch {
              contentText = ''
            }
          }
          return {
            id: `${file.name}-${file.size}-${Date.now()}`,
            name: file.name,
            size: file.size,
            type: file.type,
            isTextReadable: Boolean(contentText),
            contentText,
          }
        })
      )
      setAttachedFiles((prev) => {
        const nextFiles = [...prev, ...processed]
        onDraftChange?.({ attachments: nextFiles })
        return nextFiles
      })
    }
    event.target.value = ''
  }

  const submitRequest = async () => {
    if (submitLockRef.current || isSubmitting) return
    if (!trimmedText) {
      setValidationError('Please enter or paste a client request before submitting.')
      return
    }
    submitLockRef.current = true
    setValidationError('')
    setIsSubmitting(true)
    try {
      await onSubmitRequest({
        originalClientMessage: trimmedText,
        attachments: attachedFiles,
      })
    } catch (err) {
      setValidationError(err?.message || 'Unable to save request.')
    } finally {
      submitLockRef.current = false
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
            {welcomeHeading}
          </h1>
          <p className="mx-auto mt-3 max-w-xl text-base leading-relaxed text-ink-muted sm:text-lg">
            Turn your client&apos;s raw message into clear project
            requirements and a structured brief.
          </p>
        </header>

        <form
          onSubmit={handleSubmit}
          autoComplete="off"
          className="rounded-2xl border border-line-strong/80 bg-offwhite p-4 shadow-[0_10px_30px_rgba(26,22,21,0.06)] transition-colors focus-within:border-burgundy-border sm:p-5"
        >
          <label htmlFor="client-request-input" className="sr-only">
            Client project request
          </label>
          <textarea
            ref={textareaRef}
            id="client-request-input"
            name="client_request_input"
            autoComplete="off"
            rows={5}
            disabled={isSubmitting}
            value={requestText}
            onChange={handleTextChange}
            onKeyDown={handleKeyDown}
            placeholder="Paste your client's project request here..."
            className="min-h-[148px] max-h-[320px] w-full resize-none bg-transparent text-sm leading-relaxed text-ink placeholder:text-ink-subtle focus:outline-none disabled:cursor-not-allowed disabled:opacity-70 sm:text-base"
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
                  <span className="text-[10px] text-ink-subtle">
                    {file.isTextReadable ? '(text included)' : '(name only)'}
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      setAttachedFiles((prev) => {
                        const nextFiles = prev.filter((item) => item.id !== file.id)
                        onDraftChange?.({ attachments: nextFiles })
                        return nextFiles
                      })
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
                disabled={isSubmitting}
                onClick={() => fileInputRef.current?.click()}
                aria-label="Attach file"
                title="Attach file"
                className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-line bg-cream-elevated text-ink-muted transition-colors hover:border-line-strong hover:bg-champagne hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy disabled:cursor-not-allowed disabled:opacity-55"
              >
                <PaperclipIcon className="h-[18px] w-[18px]" />
              </button>

              <span className="hidden text-xs text-ink-subtle sm:inline">
                Enter to submit · Shift + Enter for new line
              </span>
              {(requestText.trim().length > 0 || attachedFiles.length > 0) && !isSubmitting && (
                <button
                  type="button"
                  onClick={() => {
                    setRequestText('')
                    setAttachedFiles([])
                    setValidationError('')
                    onDraftChange?.({ text: '', attachments: [] })
                    if (textareaRef.current) {
                      textareaRef.current.style.height = ''
                    }
                  }}
                  className="text-xs font-medium text-ink-muted underline decoration-line-strong underline-offset-2 transition-colors hover:text-ink"
                >
                  Clear
                </button>
              )}
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="inline-flex items-center justify-center gap-2 rounded-full bg-burgundy px-6 py-2.5 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy disabled:cursor-not-allowed disabled:opacity-65"
            >
              {isSubmitting && (
                <span
                  aria-hidden="true"
                  className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-burgundy-contrast/35 border-t-burgundy-contrast"
                />
              )}
              <span>{isSubmitting ? 'Analysing...' : 'Analyse'}</span>
            </button>
          </div>
          {isSubmitting && (
            <div
              role="status"
              className="mt-3 flex items-center gap-2.5 rounded-lg border border-burgundy-border/70 bg-cream-elevated px-3.5 py-2.5 text-xs font-medium text-ink"
            >
              <span
                aria-hidden="true"
                className="h-2 w-2 shrink-0 animate-pulse rounded-full bg-burgundy"
              />
              <span>
                Analysing client request and building your complete breakdown — please wait...
              </span>
            </div>
          )}
        </form>
      </div>
    </div>
  )
}
