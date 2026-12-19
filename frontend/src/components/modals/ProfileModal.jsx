import { useEffect, useState } from 'react'
import { CloseIcon } from '../icons/Icons'

export function ProfileModal({ user, onSave, onClose }) {
  const [fullName, setFullName] = useState(user?.fullName || '')
  const [username, setUsername] = useState(user?.username || '')
  const [email, setEmail] = useState(user?.email || '')
  const [contactNumber, setContactNumber] = useState(user?.contactNumber || '')
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    function handleKeyDown(event) {
      if (event.key === 'Escape') {
        onClose()
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [onClose])

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (!fullName.trim() || !username.trim()) {
      setError('Full name and username are required.')
      return
    }
    setError('')
    setIsSaving(true)
    try {
      await onSave({
        fullName: fullName.trim(),
        username: username.trim(),
        email: email.trim(),
        contactNumber: contactNumber.trim(),
      })
      onClose()
    } catch (err) {
      setError(err?.message || 'Unable to save profile.')
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="profile-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 px-4 backdrop-blur-[1px]"
      onClick={onClose}
    >
      <div
        className="w-full max-w-md rounded-2xl border border-line-strong bg-offwhite p-6 shadow-[0_16px_44px_rgba(26,22,21,0.14)] sm:p-7"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between border-b border-line pb-4">
          <h2
            id="profile-modal-title"
            className="font-serif text-2xl font-medium text-ink"
          >
            My Profile
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close profile modal"
            className="rounded-lg p-1.5 text-ink-muted transition-colors hover:bg-champagne hover:text-ink"
          >
            <CloseIcon className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          {error && (
            <p className="rounded-xl border border-burgundy-border bg-burgundy-soft px-3.5 py-2 text-xs text-burgundy">
              {error}
            </p>
          )}

          <div>
            <label
              htmlFor="profile-fullname"
              className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
            >
              Full Name
            </label>
            <input
              id="profile-fullname"
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="profile-username"
              className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
            >
              Username
            </label>
            <input
              id="profile-username"
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="profile-email"
              className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
            >
              Email Address
            </label>
            <input
              id="profile-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="profile-contact"
              className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
            >
              Contact Number
            </label>
            <input
              id="profile-contact"
              type="tel"
              value={contactNumber}
              onChange={(e) => setContactNumber(e.target.value)}
              className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
            />
          </div>

          <div className="flex justify-end gap-2.5 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-full border border-line-strong px-5 py-2 text-sm font-medium text-ink transition-colors hover:bg-champagne"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSaving}
              className="rounded-full bg-burgundy px-5 py-2 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover disabled:opacity-50"
            >
              {isSaving ? 'Saving...' : 'Save Profile'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
