import { useEffect, useId, useRef, useState } from 'react'
import { useTheme } from '../../context/useTheme'
import { getPreferredDisplayName } from '../../types/models'
import {
  ChevronSelectorIcon,
  LogOutIcon,
  MoonIcon,
  SunIcon,
  UserProfileIcon,
} from '../icons/Icons'

function getInitials(name = '') {
  const parts = name.trim().split(/\s+/).filter(Boolean)
  if (parts.length === 0) return 'U'
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase()
}

export function UserProfileMenu({ user, onOpenProfile, onLogOut }) {
  const { theme, toggleTheme } = useTheme()
  const [isOpen, setIsOpen] = useState(false)
  const containerRef = useRef(null)
  const menuId = useId()

  useEffect(() => {
    if (!isOpen) return

    function handlePointerDown(event) {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target)
      ) {
        setIsOpen(false)
      }
    }

    function handleKeyDown(event) {
      if (event.key === 'Escape') {
        setIsOpen(false)
      }
    }

    document.addEventListener('mousedown', handlePointerDown)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handlePointerDown)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [isOpen])

  const isDark = theme === 'dark'
  const resolvedFullName = getPreferredDisplayName(user)
  const displayName =
    resolvedFullName ||
    (user?.isGuest || user?.userId === 'guest' ? 'Guest' : 'Clarivio User')
  const secondaryLabel = user?.username
    ? `@${user.username}`
    : user?.email || ''
  const initials = getInitials(displayName)

  return (
    <div ref={containerRef} className="relative border-t border-line pt-3">
      {isOpen && (
        <div
          id={menuId}
          role="menu"
          aria-label="User profile options"
          className="absolute right-0 bottom-full left-0 mb-2 rounded-xl border border-line-strong/80 bg-offwhite p-1.5 shadow-[0_10px_28px_rgba(26,22,21,0.1)]"
        >
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setIsOpen(false)
              onOpenProfile?.()
            }}
            className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium text-ink transition-colors hover:bg-champagne/80 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy"
          >
            <UserProfileIcon className="h-4 w-4 text-burgundy" />
            <span>My Profile</span>
          </button>

          <button
            type="button"
            role="menuitem"
            onClick={() => {
              toggleTheme()
              setIsOpen(false)
            }}
            className="mt-0.5 flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm text-ink transition-colors hover:bg-champagne/80 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy"
          >
            <span className="flex items-center gap-2.5 font-medium">
              {isDark ? (
                <SunIcon className="h-4 w-4 text-burgundy" />
              ) : (
                <MoonIcon className="h-4 w-4 text-burgundy" />
              )}
              <span>Mode ({isDark ? 'Dark' : 'Light'})</span>
            </span>
          </button>

          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setIsOpen(false)
              onLogOut?.()
            }}
            className="mt-1 flex w-full items-center gap-2.5 rounded-lg border-t border-line px-3 pt-2.5 pb-2 text-left text-sm font-medium text-ink-muted transition-colors hover:bg-champagne/80 hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy"
          >
            <LogOutIcon className="h-4 w-4 text-ink-subtle" />
            <span>Log Out</span>
          </button>
        </div>
      )}

      <button
        type="button"
        aria-expanded={isOpen}
        aria-haspopup="menu"
        aria-controls={isOpen ? menuId : undefined}
        onClick={() => setIsOpen((prev) => !prev)}
        className={`flex w-full items-center gap-3 rounded-xl px-2.5 py-2 text-left transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy ${
          isOpen ? 'bg-champagne-hover' : 'hover:bg-champagne-hover/70'
        }`}
      >
        {user?.profilePicture ? (
          <img
            src={user.profilePicture}
            alt={displayName}
            className="h-9 w-9 shrink-0 rounded-full border border-burgundy-border object-cover"
          />
        ) : (
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-burgundy-border bg-burgundy-soft text-xs font-semibold tracking-wide text-burgundy">
            {initials}
          </span>
        )}

        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium text-ink">
            {displayName}
          </span>
          {secondaryLabel && (
            <span className="block truncate text-xs text-ink-muted">
              {secondaryLabel}
            </span>
          )}
        </span>

        <ChevronSelectorIcon className="h-4 w-4 shrink-0 text-ink-subtle" />
      </button>
    </div>
  )
}
