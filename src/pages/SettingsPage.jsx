import { useEffect, useId, useRef, useState } from 'react'
import { DualProgressBar } from '../components/common/DualProgressBar'
import {
  CheckIcon,
  CloseIcon,
  EyeIcon,
  EyeOffIcon,
  LogOutIcon,
  MoonIcon,
  SunIcon,
  UserProfileIcon,
} from '../components/icons/Icons'
import { ACCENT_PRESETS, DEFAULT_APPEARANCE, useTheme } from '../context/useTheme'
import { clarivioSettingsApi } from '../services/backendAdapter'

const LANGUAGE_OPTIONS = [
  'English',
  'Spanish',
  'French',
  'German',
  'Hindi',
  'Tamil',
]

const RESPONSE_STYLES = [
  { id: 'Professional', label: 'Professional', hint: 'Structured, client-ready freelancer tone' },
  { id: 'Friendly', label: 'Friendly', hint: 'Approachable and collaborative phrasing' },
  { id: 'Formal', label: 'Formal', hint: 'Contract-grade executive precision' },
  { id: 'Creative', label: 'Creative', hint: 'Idea-rich design & strategy exploration' },
]

const RESPONSE_LENGTHS = [
  { id: 'Short', label: 'Short', hint: 'Tight bullet summaries' },
  { id: 'Balanced', label: 'Balanced', hint: 'Clear concise points & context' },
  { id: 'Detailed', label: 'Detailed', hint: 'Comprehensive breakdowns' },
]

const DEFAULT_AI_PREFS = {
  responseStyle: 'Professional',
  creativityLevel: 0.3,
  responseLength: 'Balanced',
  preferredLanguage: 'English',
  modelName: 'qwen3.5:4b',
  contextAwareness: true,
  rememberPreviousMessages: true,
  evidenceStrictMode: true,
  defaultBehavior:
    'Extract evidence-backed requirements and highlight unclear details without assuming facts.',
}

const SETTINGS_TABS = [
  { id: 'account', label: 'Account Settings' },
  { id: 'ai', label: 'AI Preferences' },
  { id: 'appearance', label: 'Appearance' },
  { id: 'storage', label: 'Data & Storage' },
  { id: 'integrations', label: 'Integrations' },
]

function formatBytes(bytes = 0) {
  const num = Number(bytes) || 0
  if (num < 1024) return `${num} B`
  if (num < 1024 * 1024) return `${(num / 1024).toFixed(1)} KB`
  if (num < 1024 * 1024 * 1024) return `${(num / (1024 * 1024)).toFixed(2)} MB`
  return `${(num / (1024 * 1024 * 1024)).toFixed(2)} GB`
}

function getBrowserCacheByteEstimate() {
  if (typeof window === 'undefined') return 0
  try {
    let total = 0
    for (let i = 0; i < window.localStorage.length; i += 1) {
      const k = window.localStorage.key(i)
      const v = k ? window.localStorage.getItem(k) || '' : ''
      if (k && k.startsWith('clarivio')) {
        total += (k.length + v.length) * 2
      }
    }
    return total
  } catch {
    return 0
  }
}

function ConfirmationDialog({ dialog, onCancel, onConfirm, busy }) {
  const [confirmInput, setConfirmInput] = useState('')
  const titleId = useId()
  if (!dialog) return null

  const needsPassword = Boolean(dialog.requirePassword)
  const canConfirm = !busy && (!needsPassword || confirmInput.trim().length > 0)

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/45 p-4 backdrop-blur-[2px]"
      onClick={onCancel}
    >
      <div
        className="w-full max-w-md rounded-2xl border border-line-strong bg-offwhite p-6 shadow-[0_18px_48px_rgba(26,22,21,0.2)]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3">
          <h3 id={titleId} className="font-serif text-xl font-medium text-ink">
            {dialog.title}
          </h3>
          <button
            type="button"
            onClick={onCancel}
            aria-label="Close confirmation dialog"
            className="rounded-lg p-1 text-ink-muted hover:bg-champagne hover:text-ink"
          >
            <CloseIcon className="h-4 w-4" />
          </button>
        </div>

        <p className="mt-2.5 text-sm leading-relaxed text-ink-muted">
          {dialog.message}
        </p>

        {needsPassword && (
          <div className="mt-4">
            <label
              htmlFor="confirm-dialog-password"
              className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
            >
              Confirm Account Password
            </label>
            <input
              id="confirm-dialog-password"
              type="password"
              value={confirmInput}
              onChange={(e) => setConfirmInput(e.target.value)}
              placeholder="Enter password to confirm"
              className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
            />
          </div>
        )}

        <div className="mt-6 flex flex-wrap justify-end gap-2.5">
          <button
            type="button"
            onClick={onCancel}
            disabled={busy}
            className="rounded-full border border-line-strong bg-cream-elevated px-4 py-2 text-xs font-medium text-ink hover:bg-champagne disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={!canConfirm}
            onClick={() => onConfirm(confirmInput)}
            className="rounded-full bg-burgundy px-5 py-2 text-xs font-medium text-burgundy-contrast hover:bg-burgundy-hover disabled:opacity-50"
          >
            {busy ? 'Working...' : dialog.confirmLabel || 'Confirm'}
          </button>
        </div>
      </div>
    </div>
  )
}

function ToggleRow({ id, label, description, checked, onChange, disabled = false }) {
  return (
    <div className="flex items-start justify-between gap-4 rounded-xl border border-line bg-cream-elevated p-4">
      <div className="min-w-0">
        <label htmlFor={id} className="block cursor-pointer text-sm font-medium text-ink">
          {label}
        </label>
        {description && (
          <p className="mt-0.5 text-xs leading-relaxed text-ink-muted">{description}</p>
        )}
      </div>
      <button
        id={id}
        type="button"
        role="switch"
        aria-checked={Boolean(checked)}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full border transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy disabled:cursor-not-allowed disabled:opacity-50 ${
          checked
            ? 'border-burgundy bg-burgundy'
            : 'border-line-strong bg-champagne'
        }`}
      >
        <span
          className={`inline-block h-4 w-4 transform rounded-full bg-offwhite shadow-xs transition-transform ${
            checked ? 'translate-x-5.5' : 'translate-x-1'
          }`}
        />
      </button>
    </div>
  )
}

export function SettingsPage({
  user,
  onUpdateUser,
  onRefreshProjects,
  onLogOut,
  onNotify,
  initialTab,
  onNavigateAuth,
}) {
  const {
    theme,
    themeMode,
    systemScheme,
    appearance,
    setAppearance,
    resetAppearance,
  } = useTheme()

  const [activeTab, setActiveTab] = useState(
    () => initialTab || (user?.userId ? 'account' : 'appearance')
  )

  // Section 1: Account state
  const [fullName, setFullName] = useState(user?.fullName || '')
  const [username, setUsername] = useState(user?.username || '')
  const [email, setEmail] = useState(user?.email || '')
  const [contactNumber, setContactNumber] = useState(user?.contactNumber || '')
  const [profilePicture, setProfilePicture] = useState(user?.profilePicture || '')
  const [accountSaving, setAccountSaving] = useState(false)
  const [accountFeedback, setAccountFeedback] = useState({ type: '', text: '' })
  const fileInputRef = useRef(null)

  // Password change state
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPasswords, setShowPasswords] = useState(false)
  const [passwordSaving, setPasswordSaving] = useState(false)
  const [passwordFeedback, setPasswordFeedback] = useState({ type: '', text: '' })
  const [isExportingAccount, setIsExportingAccount] = useState(false)

  // Section 2: AI preferences state
  const [aiPrefs, setAiPrefs] = useState({
    ...DEFAULT_AI_PREFS,
    preferredLanguage: user?.preferredLanguage || 'English',
  })
  const [supportedModels, setSupportedModels] = useState(['qwen3.5:4b'])
  const [aiSaving, setAiSaving] = useState(false)
  const [aiFeedback, setAiFeedback] = useState({ type: '', text: '' })

  // Section 3: Appearance feedback state
  const [appearanceSaving, setAppearanceSaving] = useState(false)
  const [appearanceFeedback, setAppearanceFeedback] = useState({ type: '', text: '' })

  // Section 4: Data & Storage state
  const [storageSummary, setStorageSummary] = useState(null)
  const [storageLoading, setStorageLoading] = useState(false)
  const [storageFeedback, setStorageFeedback] = useState({ type: '', text: '' })
  const [browserBytes, setBrowserBytes] = useState(getBrowserCacheByteEstimate)

  // Section 5: Integrations state
  const [integrations, setIntegrations] = useState(null)
  const [integrationsLoading, setIntegrationsLoading] = useState(false)
  const [providerInputs, setProviderInputs] = useState({})
  const [integrationBusyId, setIntegrationBusyId] = useState(null)
  const [integrationFeedback, setIntegrationFeedback] = useState({ type: '', text: '' })

  // Shared confirmation modal state
  const [confirmDialog, setConfirmDialog] = useState(null)
  const [confirmBusy, setConfirmBusy] = useState(false)

  const notifyUser = (type, text, setter) => {
    if (setter) setter({ type, text })
    onNotify?.(type, text)
  }

  const userId = user?.userId || ''
  const userPreferredLanguage = user?.preferredLanguage || 'English'

  const loadStorage = async () => {
    if (!userId) return
    setStorageLoading(true)
    try {
      const summary = await clarivioSettingsApi.getStorageSummary(userId)
      setStorageSummary(summary)
      setBrowserBytes(getBrowserCacheByteEstimate())
    } catch (err) {
      setStorageFeedback({
        type: 'error',
        text: err?.message || 'Unable to load storage telemetry.',
      })
    } finally {
      setStorageLoading(false)
    }
  }

  const loadIntegrations = async () => {
    if (!userId) return
    setIntegrationsLoading(true)
    try {
      const payload = await clarivioSettingsApi.getIntegrations(userId)
      setIntegrations(payload)
      if (Array.isArray(payload?.availableModels) && payload.availableModels.length > 0) {
        setSupportedModels(payload.availableModels)
      }
    } catch (err) {
      setIntegrationFeedback({
        type: 'error',
        text: err?.message || 'Unable to inspect integration status.',
      })
    } finally {
      setIntegrationsLoading(false)
    }
  }

  useEffect(() => {
    let ignore = false
    async function hydratePreferences() {
      if (!userId) return
      try {
        const prefs = await clarivioSettingsApi.getPreferences(userId)
        if (ignore || !prefs) return
        if (prefs.ai) {
          setAiPrefs({
            ...DEFAULT_AI_PREFS,
            ...prefs.ai,
            preferredLanguage:
              userPreferredLanguage || prefs.ai.preferredLanguage || 'English',
          })
        }
        if (Array.isArray(prefs.supportedModels) && prefs.supportedModels.length > 0) {
          setSupportedModels(prefs.supportedModels)
        }
        if (prefs.appearance) {
          setAppearance(prefs.appearance)
        }
      } catch {
        // Keep local/default preferences if backend is unreachable
      }
    }
    void hydratePreferences()
    return () => {
      ignore = true
    }
  }, [userId, userPreferredLanguage, setAppearance])

  const handleSelectTab = (tabId) => {
    setActiveTab(tabId)
    if (tabId === 'storage' && !storageSummary) {
      void loadStorage()
    }
    if (tabId === 'integrations' && !integrations) {
      void loadIntegrations()
    }
  }

  // ---------------- Section 1 Handlers ----------------
  const handleProfileImageChange = (event) => {
    const file = event.target.files?.[0]
    if (!file) return
    if (file.size > 2 * 1024 * 1024) {
      setAccountFeedback({
        type: 'error',
        text: 'Profile picture must be smaller than 2 MB.',
      })
      event.target.value = ''
      return
    }
    const reader = new FileReader()
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setProfilePicture(reader.result)
        setAccountFeedback({ type: '', text: '' })
      }
    }
    reader.readAsDataURL(file)
    event.target.value = ''
  }

  const handleSaveAccountProfile = async (event) => {
    event.preventDefault()
    if (!fullName.trim() || !username.trim()) {
      setAccountFeedback({
        type: 'error',
        text: 'Profile name and username are required.',
      })
      return
    }
    setAccountFeedback({ type: '', text: '' })
    setAccountSaving(true)
    try {
      await onUpdateUser({
        fullName: fullName.trim(),
        username: username.trim(),
        email: email.trim(),
        contactNumber: contactNumber.trim(),
        profilePicture,
        preferredLanguage: aiPrefs.preferredLanguage,
        themePreference: themeMode,
      })
      setAccountFeedback({ type: 'success', text: 'Account profile saved.' })
    } catch (err) {
      setAccountFeedback({
        type: 'error',
        text: err?.message || 'Failed to save account details.',
      })
    } finally {
      setAccountSaving(false)
    }
  }

  const handleResetAccountDraft = () => {
    setFullName(user?.fullName || '')
    setUsername(user?.username || '')
    setEmail(user?.email || '')
    setContactNumber(user?.contactNumber || '')
    setProfilePicture(user?.profilePicture || '')
    setAccountFeedback({ type: '', text: '' })
  }

  const handlePasswordSubmit = async (event) => {
    event.preventDefault()
    setPasswordFeedback({ type: '', text: '' })
    if (!currentPassword || !newPassword) {
      setPasswordFeedback({
        type: 'error',
        text: 'Enter your current password and a new password.',
      })
      return
    }
    if (newPassword.length < 6) {
      setPasswordFeedback({
        type: 'error',
        text: 'New password must be at least 6 characters.',
      })
      return
    }
    if (newPassword !== confirmPassword) {
      setPasswordFeedback({
        type: 'error',
        text: 'New password and confirmation do not match.',
      })
      return
    }

    setPasswordSaving(true)
    try {
      await clarivioSettingsApi.changePassword(user.userId, {
        currentPassword,
        newPassword,
      })
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
      notifyUser('success', 'Password updated successfully.', setPasswordFeedback)
    } catch (err) {
      setPasswordFeedback({
        type: 'error',
        text: err?.message || 'Unable to change password.',
      })
    } finally {
      setPasswordSaving(false)
    }
  }

  const handleExportAccount = async () => {
    if (!user?.userId) return
    setIsExportingAccount(true)
    setAccountFeedback({ type: '', text: '' })
    try {
      const data = await clarivioSettingsApi.exportAccountData(user.userId)
      const blob = new Blob([JSON.stringify(data, null, 2)], {
        type: 'application/json',
      })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `clarivio-account-${user.username || user.userId}.json`
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      URL.revokeObjectURL(url)
      notifyUser('success', 'Account data exported.', setAccountFeedback)
    } catch (err) {
      setAccountFeedback({
        type: 'error',
        text: err?.message || 'Unable to export account data.',
      })
    } finally {
      setIsExportingAccount(false)
    }
  }

  // ---------------- Section 2 Handlers ----------------
  const handleSaveAiPrefs = async (event) => {
    event.preventDefault()
    if (!user?.userId) return
    setAiSaving(true)
    setAiFeedback({ type: '', text: '' })
    try {
      const saved = await clarivioSettingsApi.savePreferences(user.userId, {
        ai: aiPrefs,
      })
      if (saved?.ai) setAiPrefs(saved.ai)
      if (aiPrefs.preferredLanguage !== user?.preferredLanguage) {
        await onUpdateUser({ preferredLanguage: aiPrefs.preferredLanguage })
      }
      notifyUser('success', 'AI preferences saved to your account.', setAiFeedback)
    } catch (err) {
      setAiFeedback({
        type: 'error',
        text: err?.message || 'Failed to save AI preferences.',
      })
    } finally {
      setAiSaving(false)
    }
  }

  const handleResetAiPrefs = async () => {
    const defaults = {
      ...DEFAULT_AI_PREFS,
      modelName: supportedModels[0] || DEFAULT_AI_PREFS.modelName,
    }
    setAiPrefs(defaults)
    if (!user?.userId) return
    setAiSaving(true)
    try {
      await clarivioSettingsApi.savePreferences(user.userId, { ai: defaults })
      await onUpdateUser({ preferredLanguage: defaults.preferredLanguage })
      notifyUser('success', 'AI preferences reset to defaults.', setAiFeedback)
    } catch (err) {
      setAiFeedback({ type: 'error', text: err?.message || 'Reset failed.' })
    } finally {
      setAiSaving(false)
    }
  }

  // ---------------- Section 3 Handlers ----------------
  const persistAppearancePatch = async (patch, message = 'Appearance saved.') => {
    const next = { ...appearance, ...patch }
    setAppearance(patch)
    if (!user?.userId) {
      setAppearanceFeedback({
        type: 'success',
        text: 'Appearance updated in this browser. Log in to sync preferences to your account.',
      })
      return
    }
    setAppearanceSaving(true)
    setAppearanceFeedback({ type: '', text: '' })
    try {
      await clarivioSettingsApi.savePreferences(user.userId, { appearance: next })
      if (patch.themeMode && onUpdateUser) {
        await onUpdateUser({ themePreference: patch.themeMode })
      }
      setAppearanceFeedback({ type: 'success', text: message })
    } catch (err) {
      setAppearanceFeedback({
        type: 'error',
        text: err?.message || 'Unable to save appearance setting.',
      })
    } finally {
      setAppearanceSaving(false)
    }
  }

  const handleResetAppearance = async () => {
    resetAppearance()
    await persistAppearancePatch(DEFAULT_APPEARANCE, 'Appearance reset to Clarivio defaults.')
  }

  // ---------------- Section 4 Handlers ----------------
  const runConfirmAction = async (passwordInput) => {
    if (!confirmDialog?.onExecute) return
    setConfirmBusy(true)
    try {
      await confirmDialog.onExecute(passwordInput)
      setConfirmDialog(null)
    } catch (err) {
      const msg = err?.message || 'Action failed.'
      setStorageFeedback({ type: 'error', text: msg })
      setAccountFeedback({ type: 'error', text: msg })
    } finally {
      setConfirmBusy(false)
    }
  }

  const handleClearTempFiles = () => {
    setConfirmDialog({
      title: 'Clear Temporary Files',
      message:
        'Remove cached image downloads and temporary analysis caches? Saved projects, chat history, and custom deliverables will not be deleted.',
      confirmLabel: 'Clear Temporary Files',
      onExecute: async () => {
        const res = await clarivioSettingsApi.clearTemporaryFiles(user.userId)
        try {
          window.localStorage.removeItem(`clarivio_projects_${user.userId}`)
        } catch {
          // Ignore storage restrictions
        }
        if (res?.storage) setStorageSummary(res.storage)
        setBrowserBytes(getBrowserCacheByteEstimate())
        notifyUser(
          'success',
          `Cleared ${res?.deletedFiles || 0} temp image(s) and ${res?.deletedCacheEntries || 0} cache entry(s) (${formatBytes(res?.freedBytes || 0)} freed).`,
          setStorageFeedback
        )
      },
    })
  }

  // ---------------- Section 5 Handlers ----------------
  const handleConnectProvider = async (providerId) => {
    const credential = (providerInputs[providerId] || '').trim()
    if (!credential) {
      setIntegrationFeedback({
        type: 'error',
        text: 'Enter a valid credential or endpoint URL before connecting.',
      })
      return
    }
    setIntegrationBusyId(providerId)
    setIntegrationFeedback({ type: '', text: '' })
    try {
      const res = await clarivioSettingsApi.connectIntegration(
        user.userId,
        providerId,
        credential
      )
      if (res?.integrations) setIntegrations(res.integrations)
      setProviderInputs((prev) => ({ ...prev, [providerId]: '' }))
      notifyUser('success', 'Integration credential stored securely on server.', setIntegrationFeedback)
    } catch (err) {
      setIntegrationFeedback({
        type: 'error',
        text: err?.message || 'Unable to connect integration.',
      })
    } finally {
      setIntegrationBusyId(null)
    }
  }

  const handleDisconnectProvider = (provider) => {
    setConfirmDialog({
      title: `Disconnect ${provider.name}`,
      message: `Remove your saved credential for ${provider.name} from the server?`,
      confirmLabel: 'Disconnect',
      onExecute: async () => {
        setIntegrationBusyId(provider.id)
        try {
          const res = await clarivioSettingsApi.disconnectIntegration(user.userId, provider.id)
          if (res?.integrations) setIntegrations(res.integrations)
          notifyUser('success', `${provider.name} disconnected.`, setIntegrationFeedback)
        } finally {
          setIntegrationBusyId(null)
        }
      },
    })
  }

  const totalStorageBytes = (storageSummary?.totalBytes || 0) + browserBytes
  const isGuestAccount = Boolean(user?.isGuest || user?.userId === 'guest')

  return (
    <div className="flex flex-1 flex-col">
      <header className="mb-6">
        <p className="text-xs font-medium tracking-[0.14em] text-burgundy uppercase">
          Workspace Preferences
        </p>
        <h1 className="mt-1 font-display text-3xl font-semibold tracking-[-0.02em] text-ink sm:text-4xl">
          Settings
        </h1>
        <p className="mt-1.5 text-sm text-ink-muted">
          Manage your profile, AI behavior, workspace appearance, storage usage, and connected services.
        </p>
      </header>

      {/* Section Navigation */}
      <nav
        aria-label="Settings sections"
        role="tablist"
        className="mb-6 flex gap-2 overflow-x-auto pb-1"
      >
        {SETTINGS_TABS.map((tab) => {
          const selected = activeTab === tab.id
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={selected}
              onClick={() => handleSelectTab(tab.id)}
              className={`shrink-0 rounded-full px-4 py-2 text-xs font-medium transition-colors sm:text-sm ${
                selected
                  ? 'bg-burgundy text-burgundy-contrast shadow-xs'
                  : 'border border-line-strong bg-offwhite text-ink hover:bg-champagne'
              }`}
            >
              {tab.label}
            </button>
          )
        })}
      </nav>

      <div className="flex-1 space-y-6">
        {!userId && activeTab !== 'appearance' && (
          <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-8">
            <h2 className="font-serif text-2xl font-medium text-ink">
              Sign in required
            </h2>
            <p className="mt-1.5 text-sm leading-relaxed text-ink-muted">
              Appearance settings apply immediately in your browser. Log in or start a workspace session to manage Account Settings, AI Preferences, Data &amp; Storage, and Integrations.
            </p>
            {onNavigateAuth && (
              <div className="mt-4 flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() => onNavigateAuth('login')}
                  className="rounded-full bg-burgundy px-5 py-2 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover"
                >
                  Log In
                </button>
                <button
                  type="button"
                  onClick={() => onNavigateAuth('signup')}
                  className="rounded-full border border-line-strong bg-cream-elevated px-5 py-2 text-sm font-medium text-ink transition-colors hover:bg-champagne"
                >
                  Create Account
                </button>
              </div>
            )}
          </section>
        )}

        {/* ==================== 1. ACCOUNT SETTINGS ==================== */}
        {userId && activeTab === 'account' && (
          <div role="tabpanel" aria-label="Account Settings" className="space-y-6">
            <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-8">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-4">
                <div>
                  <h2 className="font-serif text-2xl font-medium text-ink">
                    Account Settings
                  </h2>
                  <p className="mt-0.5 text-xs text-ink-muted">
                    Update your display identity, profile photo, and contact details.
                  </p>
                </div>
                <span className="rounded-full border border-burgundy-border bg-burgundy-soft px-3 py-1 text-xs font-medium text-burgundy">
                  {isGuestAccount ? 'Guest Session' : 'Registered Account'}
                </span>
              </div>

              <form onSubmit={handleSaveAccountProfile} className="mt-5 space-y-5">
                {accountFeedback.text && (
                  <p
                    role={accountFeedback.type === 'error' ? 'alert' : 'status'}
                    className={`rounded-xl border px-4 py-2.5 text-xs ${
                      accountFeedback.type === 'error'
                        ? 'border-burgundy-border bg-burgundy-soft text-burgundy'
                        : 'border-line-strong bg-champagne/60 text-ink'
                    }`}
                  >
                    {accountFeedback.text}
                  </p>
                )}

                {/* Profile Picture Upload / Change */}
                <div className="flex flex-wrap items-center gap-4">
                  {profilePicture ? (
                    <img
                      src={profilePicture}
                      alt={fullName || username || 'Profile'}
                      className="h-16 w-16 rounded-full border border-burgundy-border object-cover"
                    />
                  ) : (
                    <span className="flex h-16 w-16 items-center justify-center rounded-full border border-burgundy-border bg-burgundy-soft text-burgundy">
                      <UserProfileIcon className="h-7 w-7" />
                    </span>
                  )}

                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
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
                        {profilePicture ? 'Change Photo' : 'Upload Photo'}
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
                    <p className="text-[11px] text-ink-muted">
                      PNG, JPG, or WebP up to 2 MB. Click Save Changes to persist.
                    </p>
                  </div>
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="settings-fullname"
                      className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
                    >
                      Profile Name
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

                <div className="flex flex-wrap items-center justify-end gap-3 border-t border-line pt-4">
                  <button
                    type="button"
                    onClick={handleResetAccountDraft}
                    className="rounded-full border border-line-strong bg-cream-elevated px-4 py-2 text-xs font-medium text-ink transition-colors hover:bg-champagne"
                  >
                    Reset
                  </button>
                  <button
                    type="submit"
                    disabled={accountSaving}
                    className="rounded-full bg-burgundy px-6 py-2 text-xs font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover disabled:opacity-55 sm:text-sm"
                  >
                    {accountSaving ? 'Saving...' : 'Save Changes'}
                  </button>
                </div>
              </form>
            </section>

            {/* Password Security */}
            <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-8">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-4">
                <div>
                  <h3 className="font-serif text-xl font-medium text-ink">
                    Change Password
                  </h3>
                  <p className="mt-0.5 text-xs text-ink-muted">
                    Update your login credentials stored securely with scrypt hashing.
                  </p>
                </div>
                {!isGuestAccount && (
                  <button
                    type="button"
                    onClick={() => setShowPasswords((prev) => !prev)}
                    className="inline-flex items-center gap-1.5 rounded-full border border-line-strong bg-cream-elevated px-3 py-1 text-xs font-medium text-ink hover:bg-champagne"
                  >
                    {showPasswords ? (
                      <>
                        <EyeOffIcon className="h-3.5 w-3.5" />
                        <span>Hide</span>
                      </>
                    ) : (
                      <>
                        <EyeIcon className="h-3.5 w-3.5" />
                        <span>Show</span>
                      </>
                    )}
                  </button>
                )}
              </div>

              {isGuestAccount ? (
                <p className="mt-4 rounded-xl border border-line bg-cream-elevated px-4 py-3 text-xs leading-relaxed text-ink-muted">
                  Password management is unavailable for Guest sessions. Create a registered account or sign in to set and change a password.
                </p>
              ) : (
                <form onSubmit={handlePasswordSubmit} className="mt-5 space-y-4">
                  {passwordFeedback.text && (
                    <p
                      role={passwordFeedback.type === 'error' ? 'alert' : 'status'}
                      className={`rounded-xl border px-4 py-2.5 text-xs ${
                        passwordFeedback.type === 'error'
                          ? 'border-burgundy-border bg-burgundy-soft text-burgundy'
                          : 'border-line-strong bg-champagne/60 text-ink'
                      }`}
                    >
                      {passwordFeedback.text}
                    </p>
                  )}

                  <div className="grid gap-4 sm:grid-cols-3">
                    <div>
                      <label
                        htmlFor="settings-current-pw"
                        className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
                      >
                        Current Password
                      </label>
                      <input
                        id="settings-current-pw"
                        type={showPasswords ? 'text' : 'password'}
                        value={currentPassword}
                        onChange={(e) => setCurrentPassword(e.target.value)}
                        autoComplete="current-password"
                        className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
                      />
                    </div>
                    <div>
                      <label
                        htmlFor="settings-new-pw"
                        className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
                      >
                        New Password
                      </label>
                      <input
                        id="settings-new-pw"
                        type={showPasswords ? 'text' : 'password'}
                        value={newPassword}
                        onChange={(e) => setNewPassword(e.target.value)}
                        autoComplete="new-password"
                        className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
                      />
                    </div>
                    <div>
                      <label
                        htmlFor="settings-confirm-pw"
                        className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
                      >
                        Confirm Password
                      </label>
                      <input
                        id="settings-confirm-pw"
                        type={showPasswords ? 'text' : 'password'}
                        value={confirmPassword}
                        onChange={(e) => setConfirmPassword(e.target.value)}
                        autoComplete="new-password"
                        className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
                      />
                    </div>
                  </div>

                  <div className="flex justify-end">
                    <button
                      type="submit"
                      disabled={passwordSaving}
                      className="rounded-full bg-burgundy px-5 py-2 text-xs font-medium text-burgundy-contrast hover:bg-burgundy-hover disabled:opacity-55"
                    >
                      {passwordSaving ? 'Updating...' : 'Update Password'}
                    </button>
                  </div>
                </form>
              )}
            </section>

            {/* Account Management */}
            <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-8">
              <h3 className="font-serif text-xl font-medium text-ink">
                Account Management
              </h3>
              <p className="mt-0.5 text-xs text-ink-muted">
                Export your stored profile and project archive, sign out, or permanently remove a registered account.
              </p>

              <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-cream-elevated p-4">
                <div className="space-y-0.5 text-xs">
                  <div className="font-medium text-ink">
                    Account ID: <span className="font-mono text-ink-muted">{user?.userId || 'guest'}</span>
                  </div>
                  <div className="text-ink-muted">
                    {user?.createdAt
                      ? `Member since ${new Date(user.createdAt).toLocaleDateString()}`
                      : 'Active workspace session'}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2.5">
                  <button
                    type="button"
                    disabled={isExportingAccount}
                    onClick={handleExportAccount}
                    className="rounded-full border border-line-strong bg-offwhite px-4 py-2 text-xs font-medium text-ink hover:bg-champagne disabled:opacity-55"
                  >
                    {isExportingAccount ? 'Exporting...' : 'Export Account Data'}
                  </button>

                  {onLogOut && (
                    <button
                      type="button"
                      onClick={onLogOut}
                      className="inline-flex items-center gap-1.5 rounded-full border border-line-strong bg-offwhite px-4 py-2 text-xs font-medium text-ink hover:bg-champagne"
                    >
                      <LogOutIcon className="h-3.5 w-3.5" />
                      <span>Sign Out</span>
                    </button>
                  )}

                  {!isGuestAccount && (
                    <button
                      type="button"
                      onClick={() =>
                        setConfirmDialog({
                          title: 'Delete Registered Account',
                          message:
                            'This permanently deletes your user account, preferences, projects, reports, and generated visual files from Clarivio. Enter your password to confirm.',
                          requirePassword: true,
                          confirmLabel: 'Delete Account',
                          onExecute: async (pw) => {
                            await clarivioSettingsApi.deleteAccount(user.userId, pw)
                            onNotify?.('success', 'Account deleted.')
                            if (onLogOut) await onLogOut()
                          },
                        })
                      }
                      className="rounded-full border border-burgundy-border bg-burgundy-soft px-4 py-2 text-xs font-medium text-burgundy hover:bg-burgundy hover:text-burgundy-contrast"
                    >
                      Delete Account
                    </button>
                  )}
                </div>
              </div>
            </section>
          </div>
        )}

        {/* ==================== 2. AI PREFERENCES ==================== */}
        {userId && activeTab === 'ai' && (
          <section
            role="tabpanel"
            aria-label="AI Preferences"
            className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-8"
          >
            <div className="border-b border-line pb-4">
              <h2 className="font-serif text-2xl font-medium text-ink">
                AI Preferences
              </h2>
              <p className="mt-0.5 text-xs text-ink-muted">
                Configure response style, creativity balance, length, language, supported local model, and context behavior.
              </p>
            </div>

            <form onSubmit={handleSaveAiPrefs} className="mt-5 space-y-6">
              {aiFeedback.text && (
                <p
                  role={aiFeedback.type === 'error' ? 'alert' : 'status'}
                  className={`rounded-xl border px-4 py-2.5 text-xs ${
                    aiFeedback.type === 'error'
                      ? 'border-burgundy-border bg-burgundy-soft text-burgundy'
                      : 'border-line-strong bg-champagne/60 text-ink'
                  }`}
                >
                  {aiFeedback.text}
                </p>
              )}

              {/* Response Style */}
              <div>
                <span className="mb-2 block text-xs font-medium tracking-wide text-ink-muted uppercase">
                  AI Response Style
                </span>
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  {RESPONSE_STYLES.map((styleOpt) => {
                    const active = aiPrefs.responseStyle === styleOpt.id
                    return (
                      <button
                        key={styleOpt.id}
                        type="button"
                        onClick={() =>
                          setAiPrefs((prev) => ({ ...prev, responseStyle: styleOpt.id }))
                        }
                        className={`rounded-xl border p-3.5 text-left transition-colors ${
                          active
                            ? 'border-burgundy bg-burgundy-soft text-ink'
                            : 'border-line bg-cream-elevated text-ink hover:bg-champagne'
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="text-sm font-medium">{styleOpt.label}</span>
                          {active && <CheckIcon className="h-4 w-4 text-burgundy" />}
                        </div>
                        <p className="mt-1 text-[11px] text-ink-muted">{styleOpt.hint}</p>
                      </button>
                    )
                  })}
                </div>
              </div>

              {/* Creativity Level & Response Length */}
              <div className="grid gap-6 lg:grid-cols-2">
                <div className="rounded-xl border border-line bg-cream-elevated p-4">
                  <div className="flex items-center justify-between gap-2">
                    <label
                      htmlFor="ai-creativity-range"
                      className="text-xs font-medium tracking-wide text-ink-muted uppercase"
                    >
                      Creativity Level
                    </label>
                    <span className="rounded-full bg-offwhite px-2.5 py-0.5 text-xs font-semibold text-burgundy">
                      {Number(aiPrefs.creativityLevel).toFixed(1)}
                    </span>
                  </div>
                  <input
                    id="ai-creativity-range"
                    type="range"
                    min="0"
                    max="1"
                    step="0.1"
                    value={aiPrefs.creativityLevel}
                    onChange={(e) =>
                      setAiPrefs((prev) => ({
                        ...prev,
                        creativityLevel: Number(e.target.value),
                      }))
                    }
                    className="mt-3 w-full cursor-pointer accent-burgundy"
                  />
                  <div className="mt-1.5 flex justify-between text-[11px] text-ink-muted">
                    <span>0.0 · Strict Factual</span>
                    <span>0.3 · Balanced</span>
                    <span>1.0 · Expressive</span>
                  </div>
                </div>

                <div>
                  <span className="mb-2 block text-xs font-medium tracking-wide text-ink-muted uppercase">
                    Response Length
                  </span>
                  <div className="grid grid-cols-3 gap-2.5">
                    {RESPONSE_LENGTHS.map((lenOpt) => {
                      const active = aiPrefs.responseLength === lenOpt.id
                      return (
                        <button
                          key={lenOpt.id}
                          type="button"
                          onClick={() =>
                            setAiPrefs((prev) => ({ ...prev, responseLength: lenOpt.id }))
                          }
                          className={`rounded-xl border p-3 text-left transition-colors ${
                            active
                              ? 'border-burgundy bg-burgundy text-burgundy-contrast'
                              : 'border-line bg-cream-elevated text-ink hover:bg-champagne'
                          }`}
                        >
                          <div className="text-xs font-semibold">{lenOpt.label}</div>
                          <div
                            className={`mt-0.5 text-[10px] ${
                              active ? 'text-burgundy-contrast/85' : 'text-ink-muted'
                            }`}
                          >
                            {lenOpt.hint}
                          </div>
                        </button>
                      )
                    })}
                  </div>
                </div>
              </div>

              {/* Language & Supported AI Model */}
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="settings-language"
                    className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
                  >
                    Preferred Language
                  </label>
                  <select
                    id="settings-language"
                    value={aiPrefs.preferredLanguage}
                    onChange={(e) =>
                      setAiPrefs((prev) => ({
                        ...prev,
                        preferredLanguage: e.target.value,
                      }))
                    }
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
                  <label
                    htmlFor="settings-ai-model"
                    className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
                  >
                    Supported AI Model
                  </label>
                  <select
                    id="settings-ai-model"
                    value={aiPrefs.modelName}
                    onChange={(e) =>
                      setAiPrefs((prev) => ({ ...prev, modelName: e.target.value }))
                    }
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
                  >
                    {supportedModels.map((modelId) => (
                      <option key={modelId} value={modelId}>
                        {modelId} (Installed in Ollama)
                      </option>
                    ))}
                  </select>
                  <p className="mt-1 text-[11px] text-ink-muted">
                    Only models currently installed and verified on your local Ollama instance appear here.
                  </p>
                </div>
              </div>

              {/* Context Awareness & Default Behaviour */}
              <div className="space-y-3">
                <span className="block text-xs font-medium tracking-wide text-ink-muted uppercase">
                  Context Awareness Preferences
                </span>
                <div className="grid gap-3 md:grid-cols-2">
                  <ToggleRow
                    id="toggle-context-awareness"
                    label="Use conversation context"
                    description="Link extracted requirements and clarification questions across stages."
                    checked={aiPrefs.contextAwareness}
                    onChange={(val) =>
                      setAiPrefs((prev) => ({ ...prev, contextAwareness: val }))
                    }
                  />
                  <ToggleRow
                    id="toggle-remember-messages"
                    label="Remember follow-up history"
                    description="Track scope changes between client revisions in History."
                    checked={aiPrefs.rememberPreviousMessages}
                    onChange={(val) =>
                      setAiPrefs((prev) => ({ ...prev, rememberPreviousMessages: val }))
                    }
                  />
                  <ToggleRow
                    id="toggle-evidence-strict"
                    label="Strict verbatim evidence"
                    description="Keep unquoted assumptions out of Confirmed requirements."
                    checked={aiPrefs.evidenceStrictMode}
                    onChange={(val) =>
                      setAiPrefs((prev) => ({ ...prev, evidenceStrictMode: val }))
                    }
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="settings-default-behavior"
                  className="mb-1.5 block text-xs font-medium tracking-wide text-ink-muted uppercase"
                >
                  Default AI Behaviour Instruction
                </label>
                <textarea
                  id="settings-default-behavior"
                  rows={2}
                  value={aiPrefs.defaultBehavior}
                  onChange={(e) =>
                    setAiPrefs((prev) => ({ ...prev, defaultBehavior: e.target.value }))
                  }
                  className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2.5 text-sm text-ink focus:border-burgundy focus:outline-none"
                />
              </div>

              <div className="flex flex-wrap items-center justify-end gap-3 border-t border-line pt-4">
                <button
                  type="button"
                  disabled={aiSaving}
                  onClick={handleResetAiPrefs}
                  className="rounded-full border border-line-strong bg-cream-elevated px-4 py-2 text-xs font-medium text-ink hover:bg-champagne disabled:opacity-55"
                >
                  Reset to Defaults
                </button>
                <button
                  type="submit"
                  disabled={aiSaving}
                  className="rounded-full bg-burgundy px-6 py-2 text-xs font-medium text-burgundy-contrast hover:bg-burgundy-hover disabled:opacity-55 sm:text-sm"
                >
                  {aiSaving ? 'Saving...' : 'Save Changes'}
                </button>
              </div>
            </form>
          </section>
        )}

        {/* ==================== 3. APPEARANCE ==================== */}
        {activeTab === 'appearance' && (
          <section
            role="tabpanel"
            aria-label="Appearance"
            className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-8"
          >
            <div className="border-b border-line pb-4">
              <h2 className="font-serif text-2xl font-medium text-ink">
                Appearance
              </h2>
              <p className="mt-0.5 text-xs text-ink-muted">
                Customize color scheme, accent palette, typography scale, density, and motion across Clarivio.
              </p>
            </div>

            <div className="mt-5 space-y-6">
              {appearanceFeedback.text && (
                <p
                  role={appearanceFeedback.type === 'error' ? 'alert' : 'status'}
                  className={`rounded-xl border px-4 py-2.5 text-xs ${
                    appearanceFeedback.type === 'error'
                      ? 'border-burgundy-border bg-burgundy-soft text-burgundy'
                      : 'border-line-strong bg-champagne/60 text-ink'
                  }`}
                >
                  {appearanceFeedback.text}
                </p>
              )}

              {/* Theme Mode: Light, Dark, System Default */}
              <div>
                <span className="mb-2 block text-xs font-medium tracking-wide text-ink-muted uppercase">
                  Color Theme ({theme === 'dark' ? 'Dark Active' : 'Light Active'})
                </span>
                <div className="grid gap-3 sm:grid-cols-3">
                  <button
                    type="button"
                    onClick={() => persistAppearancePatch({ themeMode: 'light' })}
                    className={`inline-flex items-center justify-center gap-2 rounded-xl border px-4 py-3 text-sm font-medium transition-colors ${
                      themeMode === 'light'
                        ? 'border-burgundy bg-burgundy text-burgundy-contrast'
                        : 'border-line bg-cream-elevated text-ink hover:bg-champagne'
                    }`}
                  >
                    <SunIcon className="h-4 w-4" />
                    <span>Light Mode</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => persistAppearancePatch({ themeMode: 'dark' })}
                    className={`inline-flex items-center justify-center gap-2 rounded-xl border px-4 py-3 text-sm font-medium transition-colors ${
                      themeMode === 'dark'
                        ? 'border-burgundy bg-burgundy text-burgundy-contrast'
                        : 'border-line bg-cream-elevated text-ink hover:bg-champagne'
                    }`}
                  >
                    <MoonIcon className="h-4 w-4" />
                    <span>Dark Mode</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => persistAppearancePatch({ themeMode: 'system' })}
                    className={`inline-flex items-center justify-center gap-2 rounded-xl border px-4 py-3 text-sm font-medium transition-colors ${
                      themeMode === 'system'
                        ? 'border-burgundy bg-burgundy text-burgundy-contrast'
                        : 'border-line bg-cream-elevated text-ink hover:bg-champagne'
                    }`}
                  >
                    <span>System Default ({systemScheme === 'dark' ? 'Dark' : 'Light'})</span>
                  </button>
                </div>
              </div>

              {/* Accent Color Selection */}
              <div>
                <span className="mb-2 block text-xs font-medium tracking-wide text-ink-muted uppercase">
                  Accent Color
                </span>
                <div className="flex flex-wrap gap-3">
                  {ACCENT_PRESETS.map((preset) => {
                    const active =
                      (appearance.accentColor || '#6d1f35').toLowerCase() ===
                      preset.hex.toLowerCase()
                    return (
                      <button
                        key={preset.id}
                        type="button"
                        onClick={() => persistAppearancePatch({ accentColor: preset.hex })}
                        className={`inline-flex items-center gap-2.5 rounded-full border px-3.5 py-2 text-xs font-medium transition-colors ${
                          active
                            ? 'border-burgundy bg-burgundy-soft text-ink'
                            : 'border-line bg-cream-elevated text-ink hover:bg-champagne'
                        }`}
                      >
                        <span
                          className="h-4 w-4 rounded-full border border-black/15"
                          style={{ backgroundColor: preset.hex }}
                          aria-hidden="true"
                        />
                        <span>{preset.label}</span>
                        {active && <CheckIcon className="h-3.5 w-3.5 text-burgundy" />}
                      </button>
                    )
                  })}
                </div>
              </div>

              {/* Font Size & Interface Density */}
              <div className="grid gap-6 sm:grid-cols-2">
                <div>
                  <span className="mb-2 block text-xs font-medium tracking-wide text-ink-muted uppercase">
                    Font Size
                  </span>
                  <div className="grid grid-cols-3 gap-2.5">
                    {[
                      { id: 'small', label: 'Small' },
                      { id: 'medium', label: 'Medium' },
                      { id: 'large', label: 'Large' },
                    ].map((opt) => {
                      const active = appearance.fontSize === opt.id
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => persistAppearancePatch({ fontSize: opt.id })}
                          className={`rounded-xl border px-3 py-2.5 text-xs font-medium transition-colors ${
                            active
                              ? 'border-burgundy bg-burgundy text-burgundy-contrast'
                              : 'border-line bg-cream-elevated text-ink hover:bg-champagne'
                          }`}
                        >
                          {opt.label}
                        </button>
                      )
                    })}
                  </div>
                </div>

                <div>
                  <span className="mb-2 block text-xs font-medium tracking-wide text-ink-muted uppercase">
                    Interface Density
                  </span>
                  <div className="grid grid-cols-3 gap-2.5">
                    {[
                      { id: 'compact', label: 'Compact' },
                      { id: 'comfortable', label: 'Comfortable' },
                      { id: 'spacious', label: 'Spacious' },
                    ].map((opt) => {
                      const active = appearance.interfaceDensity === opt.id
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() =>
                            persistAppearancePatch({ interfaceDensity: opt.id })
                          }
                          className={`rounded-xl border px-3 py-2.5 text-xs font-medium transition-colors ${
                            active
                              ? 'border-burgundy bg-burgundy text-burgundy-contrast'
                              : 'border-line bg-cream-elevated text-ink hover:bg-champagne'
                          }`}
                        >
                          {opt.label}
                        </button>
                      )
                    })}
                  </div>
                </div>
              </div>

              {/* Animation Preferences */}
              <ToggleRow
                id="toggle-reduce-motion"
                label="Reduce interface animations & floating motion"
                description="Minimizes decorative background drift and page transitions for focus or accessibility."
                checked={appearance.reduceAnimations}
                disabled={appearanceSaving}
                onChange={(val) =>
                  persistAppearancePatch({ reduceAnimations: val }, 'Motion preference updated.')
                }
              />

              <div className="flex flex-wrap items-center justify-end gap-3 border-t border-line pt-4">
                <button
                  type="button"
                  disabled={appearanceSaving}
                  onClick={handleResetAppearance}
                  className="rounded-full border border-line-strong bg-cream-elevated px-4 py-2 text-xs font-medium text-ink hover:bg-champagne disabled:opacity-55"
                >
                  Reset to Default Theme
                </button>
                <button
                  type="button"
                  disabled={appearanceSaving}
                  onClick={() => persistAppearancePatch({}, 'Appearance preferences saved.')}
                  className="rounded-full bg-burgundy px-6 py-2 text-xs font-medium text-burgundy-contrast hover:bg-burgundy-hover disabled:opacity-55 sm:text-sm"
                >
                  {appearanceSaving ? 'Saving...' : 'Save Changes'}
                </button>
              </div>
            </div>
          </section>
        )}

        {/* ==================== 4. DATA & STORAGE ==================== */}
        {userId && activeTab === 'storage' && (
          <div role="tabpanel" aria-label="Data & Storage" className="space-y-6">
            <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-8">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
                <div>
                  <h2 className="font-serif text-2xl font-medium text-ink">
                    Data &amp; Storage
                  </h2>
                  <p className="mt-0.5 text-xs text-ink-muted">
                    Monitor actual SQLite, disk image, uploaded attachment, and cache usage across your workspace.
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={storageLoading}
                    onClick={loadStorage}
                    className="rounded-full border border-line-strong bg-cream-elevated px-4 py-1.5 text-xs font-medium text-ink hover:bg-champagne disabled:opacity-55"
                  >
                    {storageLoading ? 'Scanning...' : 'Refresh Usage'}
                  </button>
                  <button
                    type="button"
                    onClick={handleClearTempFiles}
                    className="rounded-full bg-burgundy px-4 py-1.5 text-xs font-medium text-burgundy-contrast hover:bg-burgundy-hover"
                  >
                    Clear Temporary Files
                  </button>
                </div>
              </div>

              {storageFeedback.text && (
                <p
                  role={storageFeedback.type === 'error' ? 'alert' : 'status'}
                  className={`mt-4 rounded-xl border px-4 py-2.5 text-xs ${
                    storageFeedback.type === 'error'
                      ? 'border-burgundy-border bg-burgundy-soft text-burgundy'
                      : 'border-line-strong bg-champagne/60 text-ink'
                  }`}
                >
                  {storageFeedback.text}
                </p>
              )}

              {/* Storage Usage Indicator */}
              {(() => {
                const cap = storageSummary?.capacity
                const hasRealCapacity =
                  typeof cap?.totalBytes === 'number' &&
                  cap.totalBytes > 0 &&
                  typeof cap?.usedBytes === 'number' &&
                  typeof cap?.availableBytes === 'number'
                const usedPct = hasRealCapacity
                  ? Math.max(
                      0,
                      Math.min(100, Math.round((cap.usedBytes / cap.totalBytes) * 100))
                    )
                  : null
                const availablePct = usedPct !== null ? 100 - usedPct : null

                return (
                  <div className="mt-5 rounded-xl border border-line bg-cream-elevated p-4 sm:p-5">
                    {!storageSummary ? (
                      <div className="rounded-lg border border-dashed border-line-strong bg-offwhite px-4 py-5 text-center text-xs text-ink-muted">
                        {storageLoading
                          ? 'Loading live storage usage from backend...'
                          : 'Storage information unavailable. Click Refresh Usage to inspect storage.'}
                      </div>
                    ) : !hasRealCapacity ? (
                      <div className="rounded-lg border border-dashed border-line-strong bg-offwhite px-4 py-5 text-center text-xs text-ink-muted">
                        Total drive capacity telemetry is unavailable on this host. Workspace data size: {formatBytes(totalStorageBytes)}.
                      </div>
                    ) : (
                      <div className="space-y-4">
                        <div className="flex flex-wrap items-center justify-between gap-4">
                          <div>
                            <h3 className="text-sm font-semibold text-ink">
                              Storage Usage
                            </h3>
                            <p className="mt-0.5 text-xs text-ink-muted">
                              Total Capacity: <span className="font-medium text-ink">{formatBytes(cap.totalBytes)}</span> · Clarivio Workspace: <span className="font-medium text-burgundy">{formatBytes(totalStorageBytes)}</span>
                            </p>
                          </div>

                          <div className="flex flex-wrap items-center gap-4 rounded-xl border border-line bg-offwhite px-4 py-2">
                            <div>
                              <span className="block text-[10px] font-semibold tracking-wider text-burgundy uppercase">
                                Storage Used
                              </span>
                              <span className="text-sm font-semibold text-burgundy">
                                {formatBytes(cap.usedBytes)} ({usedPct}%)
                              </span>
                            </div>
                            <span className="h-6 w-px bg-line-strong" aria-hidden="true" />
                            <div>
                              <span className="block text-[10px] font-semibold tracking-wider text-ink-muted uppercase">
                                Storage Available
                              </span>
                              <span className="text-sm font-semibold text-ink-muted">
                                {formatBytes(cap.availableBytes)} ({availablePct}%)
                              </span>
                            </div>
                          </div>
                        </div>

                        <DualProgressBar
                          filledPercent={usedPct}
                          filledLabel="Storage Used"
                          emptyLabel="Storage Available"
                          ariaLabel={`Storage usage: ${usedPct}% used, ${availablePct}% available`}
                        />
                      </div>
                    )}

                    {storageSummary && (
                      <div className="mt-4 grid gap-2 text-xs sm:grid-cols-2 lg:grid-cols-4">
                        <div className="rounded-lg border border-line bg-offwhite px-3 py-2">
                          <span className="text-ink-muted">Projects &amp; Reports</span>
                          <div className="mt-0.5 font-semibold text-ink">
                            {formatBytes(storageSummary?.breakdown?.projectsBytes)}
                          </div>
                        </div>
                        <div className="rounded-lg border border-line bg-offwhite px-3 py-2">
                          <span className="text-ink-muted">Uploaded Files</span>
                          <div className="mt-0.5 font-semibold text-ink">
                            {formatBytes(storageSummary?.breakdown?.attachmentsBytes)}
                          </div>
                        </div>
                        <div className="rounded-lg border border-line bg-offwhite px-3 py-2">
                          <span className="text-ink-muted">Generated Images</span>
                          <div className="mt-0.5 font-semibold text-ink">
                            {formatBytes(storageSummary?.breakdown?.generatedImagesBytes)}
                          </div>
                        </div>
                        <div className="rounded-lg border border-line bg-offwhite px-3 py-2">
                          <span className="text-ink-muted">Temporary + Browser Cache</span>
                          <div className="mt-0.5 font-semibold text-ink">
                            {formatBytes(
                              (storageSummary?.breakdown?.temporaryCacheBytes || 0) + browserBytes
                            )}
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                )
              })()}

              {/* Saved Projects & Chat History */}
              <div className="mt-6 grid gap-6 lg:grid-cols-2">
                <div className="space-y-2.5">
                  <h3 className="font-serif text-lg font-medium text-ink">
                    Saved Projects ({storageSummary?.projects?.length || 0})
                  </h3>
                  {!storageSummary?.projects?.length ? (
                    <p className="rounded-xl border border-line bg-cream-elevated p-4 text-xs text-ink-muted">
                      No saved projects in storage.
                    </p>
                  ) : (
                    <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
                      {storageSummary.projects.map((p) => (
                        <div
                          key={p.projectId}
                          className="flex items-center justify-between gap-2 rounded-xl border border-line bg-cream-elevated px-3.5 py-2.5 text-xs"
                        >
                          <div className="min-w-0">
                            <div className="truncate font-medium text-ink">{p.title}</div>
                            <div className="text-[11px] text-ink-muted">
                              {p.reportsCount} report(s) · {formatBytes(p.sizeBytes)}
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() =>
                              setConfirmDialog({
                                title: 'Delete Saved Project',
                                message: `Permanently delete "${p.title}" including reports and generated images?`,
                                confirmLabel: 'Delete Project',
                                onExecute: async () => {
                                  const res = await clarivioSettingsApi.deleteProject(
                                    user.userId,
                                    p.projectId
                                  )
                                  if (res?.storage) setStorageSummary(res.storage)
                                  await onRefreshProjects?.()
                                  notifyUser('success', `Deleted "${p.title}".`, setStorageFeedback)
                                },
                              })
                            }
                            className="shrink-0 rounded-full border border-burgundy-border bg-burgundy-soft px-3 py-1 text-[11px] font-medium text-burgundy hover:bg-burgundy hover:text-burgundy-contrast"
                          >
                            Delete
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="space-y-2.5">
                  <h3 className="font-serif text-lg font-medium text-ink">
                    Chat History Management ({storageSummary?.chatThreads?.length || 0})
                  </h3>
                  {!storageSummary?.chatThreads?.length ? (
                    <p className="rounded-xl border border-line bg-cream-elevated p-4 text-xs text-ink-muted">
                      No client message threads stored.
                    </p>
                  ) : (
                    <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
                      {storageSummary.chatThreads.map((chat) => (
                        <div
                          key={chat.projectId}
                          className="flex items-center justify-between gap-2 rounded-xl border border-line bg-cream-elevated px-3.5 py-2.5 text-xs"
                        >
                          <div className="min-w-0">
                            <div className="truncate font-medium text-ink">{chat.title}</div>
                            <div className="text-[11px] text-ink-muted">
                              {chat.messagesCount} message(s)
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() =>
                              setConfirmDialog({
                                title: 'Clear Conversation History',
                                message: `Clear stored client messages for "${chat.title}" while keeping the latest report structure?`,
                                confirmLabel: 'Clear Chat',
                                onExecute: async () => {
                                  const res = await clarivioSettingsApi.clearChatHistory(
                                    user.userId,
                                    chat.projectId
                                  )
                                  if (res?.storage) setStorageSummary(res.storage)
                                  await onRefreshProjects?.()
                                  notifyUser(
                                    'success',
                                    `Cleared chat messages for "${chat.title}".`,
                                    setStorageFeedback
                                  )
                                },
                              })
                            }
                            className="shrink-0 rounded-full border border-line-strong bg-offwhite px-3 py-1 text-[11px] font-medium text-ink hover:bg-champagne"
                          >
                            Clear Chat
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="space-y-2.5">
                  <h3 className="font-serif text-lg font-medium text-ink">
                    Uploaded Files ({storageSummary?.attachments?.length || 0})
                  </h3>
                  {!storageSummary?.attachments?.length ? (
                    <p className="rounded-xl border border-line bg-cream-elevated p-4 text-xs text-ink-muted">
                      No uploaded attachments found.
                    </p>
                  ) : (
                    <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
                      {storageSummary.attachments.map((att) => (
                        <div
                          key={`${att.projectId}-${att.id}`}
                          className="flex items-center justify-between gap-2 rounded-xl border border-line bg-cream-elevated px-3.5 py-2.5 text-xs"
                        >
                          <div className="min-w-0">
                            <div className="truncate font-medium text-ink">{att.name}</div>
                            <div className="text-[11px] text-ink-muted">
                              {att.projectTitle} · {formatBytes(att.sizeBytes)}
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() =>
                              setConfirmDialog({
                                title: 'Remove Uploaded File Reference',
                                message: `Remove "${att.name}" from "${att.projectTitle}"?`,
                                confirmLabel: 'Remove File',
                                onExecute: async () => {
                                  const res = await clarivioSettingsApi.deleteAttachment(
                                    user.userId,
                                    att.projectId,
                                    att.id
                                  )
                                  if (res?.storage) setStorageSummary(res.storage)
                                  await onRefreshProjects?.()
                                  notifyUser('success', `Removed "${att.name}".`, setStorageFeedback)
                                },
                              })
                            }
                            className="shrink-0 rounded-full border border-line-strong bg-offwhite px-3 py-1 text-[11px] font-medium text-ink hover:bg-champagne"
                          >
                            Remove
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="space-y-2.5">
                  <h3 className="font-serif text-lg font-medium text-ink">
                    Generated Images ({storageSummary?.generatedImages?.length || 0})
                  </h3>
                  {!storageSummary?.generatedImages?.length ? (
                    <p className="rounded-xl border border-line bg-cream-elevated p-4 text-xs text-ink-muted">
                      No raster images stored on disk yet.
                    </p>
                  ) : (
                    <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
                      {storageSummary.generatedImages.map((img) => (
                        <div
                          key={`${img.projectId}-${img.filename}`}
                          className="flex items-center justify-between gap-2 rounded-xl border border-line bg-cream-elevated px-3.5 py-2.5 text-xs"
                        >
                          <div className="min-w-0">
                            <div className="truncate font-medium text-ink">{img.filename}</div>
                            <div className="text-[11px] text-ink-muted">
                              {img.projectTitle} · {formatBytes(img.sizeBytes)}
                            </div>
                          </div>
                          <div className="flex shrink-0 items-center gap-1.5">
                            <a
                              href={img.previewUrl}
                              target="_blank"
                              rel="noreferrer"
                              className="rounded-full border border-line-strong bg-offwhite px-2.5 py-1 text-[11px] font-medium text-ink hover:bg-champagne"
                            >
                              View
                            </a>
                            <button
                              type="button"
                              onClick={() =>
                                setConfirmDialog({
                                  title: 'Delete Generated Image',
                                  message: `Delete "${img.filename}" from disk storage? Curated website previews remain unaffected.`,
                                  confirmLabel: 'Delete Image',
                                  onExecute: async () => {
                                    const res = await clarivioSettingsApi.deleteGeneratedImage(
                                      user.userId,
                                      img.projectId,
                                      img.filename
                                    )
                                    if (res?.storage) setStorageSummary(res.storage)
                                    notifyUser(
                                      'success',
                                      `Deleted "${img.filename}".`,
                                      setStorageFeedback
                                    )
                                  },
                                })
                              }
                              className="rounded-full border border-burgundy-border bg-burgundy-soft px-3 py-1 text-[11px] font-medium text-burgundy hover:bg-burgundy hover:text-burgundy-contrast"
                            >
                              Delete
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </section>
          </div>
        )}

        {/* ==================== 5. INTEGRATIONS ==================== */}
        {userId && activeTab === 'integrations' && (
          <div role="tabpanel" aria-label="Integrations" className="space-y-6">
            {integrationFeedback.text && (
              <p
                role={integrationFeedback.type === 'error' ? 'alert' : 'status'}
                className={`rounded-xl border px-4 py-2.5 text-xs ${
                  integrationFeedback.type === 'error'
                    ? 'border-burgundy-border bg-burgundy-soft text-burgundy'
                    : 'border-line-strong bg-champagne/60 text-ink'
                }`}
              >
                {integrationFeedback.text}
              </p>
            )}

            {/* Connected Applications */}
            <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-8">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
                <div>
                  <h2 className="font-serif text-2xl font-medium text-ink">
                    Connected Applications
                  </h2>
                  <p className="mt-0.5 text-xs text-ink-muted">
                    Live backend runtimes and authenticated provider keys active on your server.
                  </p>
                </div>
                <button
                  type="button"
                  disabled={integrationsLoading}
                  onClick={loadIntegrations}
                  className="rounded-full border border-line-strong bg-cream-elevated px-4 py-1.5 text-xs font-medium text-ink hover:bg-champagne disabled:opacity-55"
                >
                  {integrationsLoading ? 'Checking...' : 'Refresh Status'}
                </button>
              </div>

              <div className="mt-4 space-y-2.5">
                {(integrations?.connectedApplications || []).map((appItem) => (
                  <div
                    key={appItem.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-cream-elevated px-4 py-3 text-xs"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-medium text-ink">{appItem.name}</span>
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[10px] font-medium ${
                            appItem.status === 'connected'
                              ? 'border border-burgundy-border bg-burgundy-soft text-burgundy'
                              : 'border border-line bg-offwhite text-ink-muted'
                          }`}
                        >
                          {appItem.status === 'connected' ? 'Connected' : 'Offline'}
                        </span>
                      </div>
                      <p className="mt-0.5 text-ink-muted">
                        {appItem.type} · {appItem.detail}
                      </p>
                    </div>

                    {appItem.canDisconnect && (
                      <button
                        type="button"
                        disabled={integrationBusyId === appItem.id}
                        onClick={() => handleDisconnectProvider(appItem)}
                        className="rounded-full border border-burgundy-border bg-burgundy-soft px-3.5 py-1.5 text-xs font-medium text-burgundy hover:bg-burgundy hover:text-burgundy-contrast"
                      >
                        Disconnect
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </section>

            {/* Workspace OAuth Apps (Google Drive, Gmail, GitHub, Slack) */}
            <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-8">
              <div className="border-b border-line pb-4">
                <h3 className="font-serif text-xl font-medium text-ink">
                  Workspace Apps (OAuth)
                </h3>
                <p className="mt-0.5 text-xs text-ink-muted">
                  OAuth integrations require server client IDs and callback secrets before users can connect safely.
                </p>
              </div>

              <div className="mt-4 grid gap-4 md:grid-cols-2">
                {(integrations?.oauthApps || []).map((appItem) => (
                  <div
                    key={appItem.id}
                    className="flex flex-col justify-between rounded-xl border border-line bg-cream-elevated p-4"
                  >
                    <div>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-serif text-lg font-medium text-ink">
                          {appItem.name}
                        </span>
                        <span className="rounded-full border border-line-strong bg-offwhite px-2.5 py-0.5 text-[10px] font-medium text-ink-muted">
                          {appItem.statusLabel}
                        </span>
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-ink-muted">
                        {appItem.description}
                      </p>
                    </div>

                    <div className="mt-4 flex items-center justify-between gap-2 border-t border-line pt-3">
                      <span className="text-[11px] text-ink-muted">
                        {appItem.available
                          ? 'OAuth provider ready'
                          : 'Unavailable until server OAuth credentials are configured'}
                      </span>
                      <button
                        type="button"
                        disabled
                        className="rounded-full border border-line bg-offwhite px-3.5 py-1.5 text-xs font-medium text-ink-muted opacity-65"
                      >
                        {appItem.available ? 'Connect' : 'Coming Soon'}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </section>

            {/* Server-Side API Key Management */}
            <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-8">
              <div className="border-b border-line pb-4">
                <h3 className="font-serif text-xl font-medium text-ink">
                  API Key Management
                </h3>
                <p className="mt-0.5 text-xs text-ink-muted">
                  API credentials are stored exclusively in backend server storage and never exposed back to the browser.
                </p>
              </div>

              <div className="mt-4 space-y-4">
                {(integrations?.apiProviders || []).map((provider) => (
                  <div
                    key={provider.id}
                    className="rounded-xl border border-line bg-cream-elevated p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="text-sm font-semibold text-ink">
                          {provider.name}
                        </span>
                        <p className="mt-0.5 text-xs text-ink-muted">
                          {provider.description}
                        </p>
                      </div>
                      <span
                        className={`rounded-full px-3 py-0.5 text-[11px] font-medium ${
                          provider.connected
                            ? 'border border-burgundy-border bg-burgundy-soft text-burgundy'
                            : 'border border-line bg-offwhite text-ink-muted'
                        }`}
                      >
                        {provider.connected
                          ? `Connected (${provider.maskedCredential})`
                          : 'Not Connected'}
                      </span>
                    </div>

                    <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-center">
                      <input
                        type={provider.inputType === 'url' ? 'url' : 'password'}
                        value={providerInputs[provider.id] || ''}
                        onChange={(e) =>
                          setProviderInputs((prev) => ({
                            ...prev,
                            [provider.id]: e.target.value,
                          }))
                        }
                        placeholder={
                          provider.connected
                            ? `Update ${provider.credentialLabel}`
                            : provider.placeholder
                        }
                        aria-label={provider.credentialLabel}
                        autoComplete="off"
                        className="flex-1 rounded-xl border border-line-strong bg-offwhite px-3.5 py-2 text-xs text-ink focus:border-burgundy focus:outline-none sm:text-sm"
                      />
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          disabled={integrationBusyId === provider.id}
                          onClick={() => handleConnectProvider(provider.id)}
                          className="rounded-full bg-burgundy px-4 py-2 text-xs font-medium text-burgundy-contrast hover:bg-burgundy-hover disabled:opacity-55"
                        >
                          {integrationBusyId === provider.id
                            ? 'Saving...'
                            : provider.connected
                              ? 'Update Key'
                              : 'Connect'}
                        </button>
                        {provider.connected && provider.source === 'user_saved' && (
                          <button
                            type="button"
                            disabled={integrationBusyId === provider.id}
                            onClick={() => handleDisconnectProvider(provider)}
                            className="rounded-full border border-line-strong bg-offwhite px-4 py-2 text-xs font-medium text-ink hover:bg-champagne disabled:opacity-55"
                          >
                            Disconnect
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          </div>
        )}
      </div>

      <ConfirmationDialog
        dialog={confirmDialog}
        busy={confirmBusy}
        onCancel={() => {
          if (!confirmBusy) setConfirmDialog(null)
        }}
        onConfirm={runConfirmAction}
      />
    </div>
  )
}
