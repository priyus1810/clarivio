import { useState } from 'react'
import { FlowingBackground } from '../components/background/FlowingBackground'
import {
  ArrowRightIcon,
  ClarivioLogo,
  EyeIcon,
  EyeOffIcon,
} from '../components/icons/Icons'

export function AuthPage({
  initialMode = 'login',
  onBackHome,
  onLogin,
  onSignUp,
  onContinueAsGuest,
}) {
  const [mode, setMode] = useState(initialMode)
  const [fullName, setFullName] = useState('')
  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')

  const isSignUp = mode === 'signup'

  const handleModeChange = (nextMode) => {
    setMode(nextMode)
    setFullName('')
    setUsername('')
    setEmail('')
    setPassword('')
    setShowPassword(false)
    setErrorMessage('')
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setErrorMessage('')
    setIsSubmitting(true)

    try {
      if (isSignUp) {
        await onSignUp({
          fullName: fullName.trim(),
          username: username.trim(),
          email: email.trim(),
          password,
        })
      } else {
        await onLogin({
          email: email.trim(),
          password,
        })
      }
    } catch (err) {
      setErrorMessage(
        err?.message || 'Authentication failed. Please check your credentials.'
      )
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleGuest = async () => {
    setErrorMessage('')
    setIsSubmitting(true)
    try {
      await onContinueAsGuest()
    } catch (err) {
      setErrorMessage(err?.message || 'Unable to start guest session.')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="relative flex min-h-dvh flex-col bg-ivory text-ink">
      <FlowingBackground variant="auth" />

      <header className="relative z-10 mx-auto flex w-full max-w-6xl items-center justify-between px-6 pt-6 pb-4 sm:px-10">
        <button
          type="button"
          onClick={onBackHome}
          className="flex items-center gap-2.5 text-left"
        >
          <ClarivioLogo className="h-8 w-8" />
          <span className="font-display text-2xl font-semibold tracking-[-0.02em] text-ink">
            Clarivio
          </span>
        </button>

        <button
          type="button"
          onClick={onBackHome}
          className="rounded-full border border-line-strong bg-offwhite/90 px-4 py-1.5 text-sm font-medium text-ink transition-colors hover:bg-champagne"
        >
          Back to Home
        </button>
      </header>

      <main className="relative z-10 flex flex-1 items-center justify-center px-4 py-10 sm:px-6">
        <div className="w-full max-w-md rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_12px_36px_rgba(26,22,21,0.07)] sm:p-8">
          <div
            role="tablist"
            aria-label="Authentication mode"
            className="grid grid-cols-2 rounded-xl border border-line bg-champagne/70 p-1"
          >
            <button
              type="button"
              role="tab"
              aria-selected={!isSignUp}
              onClick={() => handleModeChange('login')}
              className={`rounded-lg py-2 text-sm font-medium transition-colors ${
                !isSignUp
                  ? 'bg-burgundy text-burgundy-contrast'
                  : 'text-ink-muted hover:text-ink'
              }`}
            >
              Log In
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={isSignUp}
              onClick={() => handleModeChange('signup')}
              className={`rounded-lg py-2 text-sm font-medium transition-colors ${
                isSignUp
                  ? 'bg-burgundy text-burgundy-contrast'
                  : 'text-ink-muted hover:text-ink'
              }`}
            >
              Sign Up
            </button>
          </div>

          <div className="mt-6">
            <h1 className="font-serif text-3xl font-medium tracking-[-0.02em] text-ink">
              {isSignUp ? 'Create your account' : 'Welcome back'}
            </h1>
            <p className="mt-1.5 text-sm leading-relaxed text-ink-muted">
              {isSignUp
                ? 'Register with your Clarivio account credentials.'
                : 'Sign in with your Clarivio account credentials.'}
            </p>
          </div>

          <form
            onSubmit={handleSubmit}
            autoComplete="off"
            className="mt-6 space-y-4"
          >
            {errorMessage && (
              <div
                role="alert"
                className="rounded-xl border border-burgundy-border bg-burgundy-soft px-3.5 py-2.5 text-xs leading-relaxed text-burgundy"
              >
                {errorMessage}
              </div>
            )}

            {isSignUp && (
              <>
                <div>
                  <label
                    htmlFor="auth-name"
                    className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
                  >
                    Full Name
                  </label>
                  <input
                    id="auth-name"
                    type="text"
                    required
                    autoComplete="off"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>

                <div>
                  <label
                    htmlFor="auth-username"
                    className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
                  >
                    Username
                  </label>
                  <input
                    id="auth-username"
                    type="text"
                    required
                    autoComplete="off"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>
              </>
            )}

            <div>
              <label
                htmlFor="auth-email"
                className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
              >
                Work Email
              </label>
              <input
                id="auth-email"
                type="email"
                required
                autoComplete="off"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="auth-password"
                className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
              >
                Password
              </label>
              <div className="relative">
                <input
                  id="auth-password"
                  type={showPassword ? 'text' : 'password'}
                  required
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-xl border border-line-strong bg-cream-elevated py-2.5 pr-11 pl-3.5 text-sm text-ink focus:border-burgundy focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  aria-pressed={showPassword}
                  className="absolute inset-y-0 right-1.5 my-auto flex h-8 w-8 items-center justify-center rounded-lg text-ink-muted transition-colors hover:bg-champagne hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-burgundy"
                >
                  {showPassword ? (
                    <EyeOffIcon className="h-4 w-4" />
                  ) : (
                    <EyeIcon className="h-4 w-4" />
                  )}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="mt-2 inline-flex w-full items-center justify-center gap-2 rounded-full bg-burgundy px-5 py-3 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy disabled:opacity-55"
            >
              <span>
                {isSubmitting
                  ? 'Please wait...'
                  : isSignUp
                    ? 'Get Started'
                    : 'Log In'}
              </span>
              <ArrowRightIcon className="h-4 w-4" />
            </button>
          </form>

          <div className="my-5 flex items-center gap-3">
            <span className="h-px flex-1 bg-line" />
            <span className="text-xs font-medium tracking-wider text-ink-subtle uppercase">
              or
            </span>
            <span className="h-px flex-1 bg-line" />
          </div>

          <button
            type="button"
            disabled={isSubmitting}
            onClick={handleGuest}
            className="inline-flex w-full items-center justify-center gap-2 rounded-full border border-line-strong bg-cream-elevated px-5 py-2.5 text-sm font-medium text-ink transition-colors hover:border-burgundy-border hover:bg-champagne focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy disabled:opacity-55"
          >
            <span>Continue as Guest</span>
            <ArrowRightIcon className="h-4 w-4 text-burgundy" />
          </button>
        </div>
      </main>
    </div>
  )
}
