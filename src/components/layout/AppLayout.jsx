import { useState } from 'react'
import { FlowingBackground } from '../background/FlowingBackground'
import { ClarivioLogo, MenuIcon } from '../icons/Icons'
import { Sidebar } from './Sidebar'

export function AppLayout({
  navItems,
  activeItemId,
  onSelectItem,
  onNavigateHome,
  onOpenProfile,
  onLogOut,
  user,
  children,
}) {
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false)
  const activeItem = navItems.find((item) => item.id === activeItemId)
  const mobilePageLabel =
    activeItem?.label ?? (activeItemId === 'new-request' ? 'New Request' : '')

  return (
    <div className="relative min-h-dvh bg-ivory text-ink">
      {/* Consistent sculptural flowing curved-line motif behind all pages */}
      <FlowingBackground variant="workspace" />

      {/* Fixed left sidebar (responsive drawer on smaller viewports) */}
      <Sidebar
        items={navItems}
        activeItemId={activeItemId}
        onSelectItem={onSelectItem}
        onNavigateHome={onNavigateHome}
        onOpenProfile={onOpenProfile}
        onLogOut={onLogOut}
        user={user}
        isMobileOpen={isMobileSidebarOpen}
        onCloseMobile={() => setIsMobileSidebarOpen(false)}
      />

      {/* Main application column */}
      <div className="relative z-10 flex min-h-dvh flex-col lg:pl-64">
        {/* Responsive top bar on mobile/tablet */}
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-line bg-champagne/95 px-4 py-3 backdrop-blur-xs lg:hidden">
          <button
            type="button"
            onClick={onNavigateHome}
            className="flex items-center gap-2.5 text-left"
          >
            <ClarivioLogo className="h-7 w-7" />
            <span className="font-display text-lg font-semibold tracking-[-0.01em] text-ink">
              Clarivio
            </span>
          </button>

          <div className="flex items-center gap-3">
            {mobilePageLabel && (
              <span className="text-xs font-medium text-ink-muted">
                {mobilePageLabel}
              </span>
            )}
            <button
              type="button"
              onClick={() => setIsMobileSidebarOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-lg border border-line-strong bg-offwhite p-1.5 text-ink transition-colors hover:bg-champagne-hover"
            >
              <MenuIcon className="h-5 w-5" />
            </button>
          </div>
        </header>

        {/* Main content workspace */}
        <main className="flex flex-1 flex-col px-4 py-6 sm:px-8 sm:py-8 lg:px-12 lg:py-10">
          <div className="mx-auto flex w-full max-w-5xl flex-1 flex-col">
            {children}
          </div>
        </main>
      </div>
    </div>
  )
}
