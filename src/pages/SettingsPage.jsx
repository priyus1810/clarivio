import { useRef, useState } from 'react'
import { CheckIcon, MoonIcon, SunIcon, UserProfileIcon } from '../components/icons/Icons'
import { useTheme } from '../context/useTheme'

const LANGUAGE_OPTIONS = [
  'English',
  'Spanish',
  'French',
  'German',
  'Hindi',
  'Tamil',
]

export function SettingsPage({ user, onUpdateUser }) {
  const { theme, setTheme } = useTheme()
  const [fullName, setFullName] = useState(user?.fullName || '')
  const [username, setUsername] = useState(user?.username || '')
  const [email, setEmail] = useState(user?.email || '')
  const [contactNumber, setContactNumber] = useState(user?.contactNumber || '')
  const [profilePicture, setProfilePicture] = useState(user?.profilePicture || '')
  const [preferredLanguage, setPreferredLanguage] = useState(
    user?.preferredLanguage || 'English'
  )
  const [isSaving, setIsSaving] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')
  const [savedNotice, setSavedNotice] = useState(false)
  const fileInputRef = useRef(null)

  const handleProfileImageChange = (event) => {
    const file = event.target.files?.[0]
    if (!file) return
    const reader = new FileReader()
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setProfilePicture(reader.result)
      }
    }
    reader.readAsDataURL(file)
    event.target.value = ''
  }

  const handleSavePersonalInfo = async (event) => {
    event.preventDefault()
    if (!fullName.trim() || !username.trim()) {
      setErrorMessage('Full Name and Username are required.')
      return
    }
    setErrorMessage('')
    setIsSaving(true)
    try {
      await onUpdateUser({
        fullName: fullName.trim(),
        username: username.trim(),
        email: email.trim(),
        contactNumber: contactNumber.trim(),
        profilePicture,
        preferredLanguage,
        themePreference: theme,
      })
      setSavedNotice(true)
      window.setTimeout(() => setSavedNotice(false), 1800)
    } catch (err) {
      setErrorMessage(err?.message || 'Failed to save profile information.')
    } finally {
      setIsSaving(false)
    }
  }

  const handleLanguageChange = async (event) => {
    const nextLanguage = event.target.value
    setPreferredLanguage(nextLanguage)
    await onUpdateUser({
      preferredLanguage: nextLanguage,
    })
  }

  const handleThemeChange = async (nextTheme) => {
    setTheme(nextTheme)
    await onUpdateUser({
      themePreference: nextTheme,
    })
  }

  return (
    <div className="flex flex-1 flex-col">
      <header className="mb-6">
        <h1 className="font-display text-3xl font-semibold tracking-[-0.02em] text-ink sm:text-4xl">
          Settings
        </h1>
      </header>

      <div className="flex-1 space-y-6">
        {/* A. Personal Information */}
        <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-8">
          <h2 className="font-serif text-2xl font-medium text-ink">
            Personal Information
          </h2>

          <form onSubmit={handleSavePersonalInfo} className="mt-5 space-y-5">
            {errorMessage && (
              <p
                role="alert"
                className="rounded-xl border border-burgundy-border bg-burgundy-soft px-4 py-2.5 text-xs text-burgundy"
              >
                {errorMessage}
              </p>
            )}

            {/* Profile Picture */}
            <div className="flex flex-wrap items-center gap-4">
              {profilePicture ? (
                <img
                  src={profilePicture}
                  alt={fullName || username || 'Profile'}
                  className="h-14 w-14 rounded-full border border-burgundy-border object-cover"
                />
              ) : (
                <span className="flex h-14 w-14 items-center justify-center rounded-full border border-burgundy-border bg-burgundy-soft text-burgundy">
                  <UserProfileIcon className="h-6 w-6" />
                </span>
              )}

              <div className="flex flex-wrap items-center gap-2.5">
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/*"
                  onChange={handleProfileImageChange}
                  className="sr-only"
                  aria-label="Upload profile picture"
                />
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="rounded-full border border-line-strong bg-cream-elevated px-4 py-1.5 text-xs font-medium text-ink transition-colors hover:bg-champagne"
                >
                  Upload Photo
                </button>
                {profilePicture && (
                  <button
                    type="button"
                    onClick={() => setProfilePicture('')}
                    className="rounded-full border border-line px-3.5 py-1.5 text-xs font-medium text-ink-muted transition-colors hover:bg-champagne hover:text-ink"
                  >
                    Remove
                  </button>
                )}
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="settings-fullname"
                  className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
                >
                  Full Name
                </label>
                <input
                  id="settings-fullname"
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="settings-username"
                  className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
                >
                  Username
                </label>
                <input
                  id="settings-username"
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="settings-email"
                  className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
                >
                  Email Address
                </label>
                <input
                  id="settings-email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="settings-contact"
                  className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
                >
                  Contact Number
                </label>
                <input
                  id="settings-contact"
                  type="tel"
                  value={contactNumber}
                  onChange={(e) => setContactNumber(e.target.value)}
                  className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
                />
              </div>
            </div>

            <div className="flex items-center justify-end gap-3 pt-2">
              {savedNotice && (
                <span className="inline-flex items-center gap-1.5 text-xs font-medium text-burgundy">
                  <CheckIcon className="h-3.5 w-3.5" />
                  <span>Saved</span>
                </span>
              )}
              <button
                type="submit"
                disabled={isSaving}
                className="rounded-full bg-burgundy px-6 py-2.5 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy disabled:opacity-55"
              >
                {isSaving ? 'Saving...' : 'Save Changes'}
              </button>
            </div>
          </form>
        </section>

        {/* B. Profile Preferences */}
        <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-8">
          <h2 className="font-serif text-2xl font-medium text-ink">
            Profile Preferences
          </h2>

          <div className="mt-5 grid gap-6 sm:grid-cols-2">
            <div>
              <label
                htmlFor="settings-language"
                className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
              >
                Preferred Language
              </label>
              <select
                id="settings-language"
                value={preferredLanguage}
                onChange={handleLanguageChange}
                className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
              >
                {LANGUAGE_OPTIONS.map((lang) => (
                  <option key={lang} value={lang}>
                    {lang}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <span className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase">
                Theme Preference
              </span>
              <div className="grid grid-cols-2 gap-3">
                <button
                  type="button"
                  onClick={() => handleThemeChange('light')}
                  className={`inline-flex items-center justify-center gap-2 rounded-xl border px-4 py-2.5 text-sm font-medium transition-colors ${
                    theme === 'light'
                      ? 'border-burgundy bg-burgundy text-burgundy-contrast'
                      : 'border-line bg-cream-elevated text-ink hover:bg-champagne'
                  }`}
                >
                  <SunIcon className="h-4 w-4" />
                  <span>Light</span>
                </button>

                <button
                  type="button"
                  onClick={() => handleThemeChange('dark')}
                  className={`inline-flex items-center justify-center gap-2 rounded-xl border px-4 py-2.5 text-sm font-medium transition-colors ${
                    theme === 'dark'
                      ? 'border-burgundy bg-burgundy text-burgundy-contrast'
                      : 'border-line bg-cream-elevated text-ink hover:bg-champagne'
                  }`}
                >
                  <MoonIcon className="h-4 w-4" />
                  <span>Dark</span>
                </button>
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>
  )
}
