import { ClarivioLogo, CloseIcon, NavIcon } from '../icons/Icons'
import { UserProfileMenu } from './UserProfileMenu'

export function Sidebar({
  items,
  activeItemId,
  onSelectItem,
  onNavigateHome,
  onOpenProfile,
  onLogOut,
  user,
  isMobileOpen = false,
  onCloseMobile,
}) {
  const handleSelect = (id) => {
    onSelectItem(id)
    if (onCloseMobile) {
      onCloseMobile()
    }
  }

  return (
    <>
      {isMobileOpen && (
        <div
          aria-hidden="true"
          onClick={onCloseMobile}
          className="fixed inset-0 z-30 bg-ink/25 backdrop-blur-[1px] transition-opacity lg:hidden"
        />
      )}

      <aside
        aria-label="Primary navigation"
        className={`fixed inset-y-0 left-0 z-40 flex w-68 flex-col border-r border-line bg-champagne px-4 py-5 transition-transform duration-200 ease-out lg:z-20 lg:w-64 lg:translate-x-0 ${
          isMobileOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {/* Brand Header */}
        <div className="flex items-center justify-between border-b border-line pb-5">
          <button
            type="button"
            onClick={onNavigateHome}
            className="flex items-center gap-3 rounded-lg px-1.5 py-1 text-left transition-colors hover:bg-champagne-hover/70"
            title="Return to Home"
          >
            <ClarivioLogo className="h-8 w-8 shrink-0" />
            <span className="font-display text-[22px] leading-none font-semibold tracking-[-0.02em] text-ink">
              Clarivio
            </span>
          </button>

          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="rounded-md p-1.5 text-ink-muted transition-colors hover:bg-champagne-hover hover:text-ink lg:hidden"
          >
            <CloseIcon className="h-5 w-5" />
          </button>
        </div>

        {/* Navigation Links */}
        <nav className="mt-6 flex-1 space-y-1.5 overflow-y-auto pr-0.5">
          {items.map((item) => {
            const isActive = item.id === activeItemId
            return (
              <button
                key={item.id}
                type="button"
                aria-current={isActive ? 'page' : undefined}
                onClick={() => handleSelect(item.id)}
                className={`group relative flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-sm transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy ${
                  isActive
                    ? 'bg-burgundy font-medium text-burgundy-contrast shadow-[0_2px_8px_rgba(109,31,53,0.18)]'
                    : 'font-normal text-ink-muted hover:bg-champagne-hover/85 hover:text-ink'
                }`}
              >
                <NavIcon
                  id={item.id}
                  className={`h-[18px] w-[18px] shrink-0 transition-colors ${
                    isActive
                      ? 'text-burgundy-contrast'
                      : 'text-ink-subtle group-hover:text-ink'
                  }`}
                />
                <span className="truncate">{item.label}</span>
              </button>
            )
          })}
        </nav>

        {/* Bottom User Profile & Dropdown */}
        <div className="mt-4 pt-2">
          <UserProfileMenu
            user={user}
            onOpenProfile={() => {
              onOpenProfile?.()
              if (onCloseMobile) onCloseMobile()
            }}
            onLogOut={() => {
              onLogOut?.()
              if (onCloseMobile) onCloseMobile()
            }}
          />
        </div>
      </aside>
    </>
  )
}
