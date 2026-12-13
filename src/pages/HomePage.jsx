import { ArrowRightIcon, ClarivioLogo } from '../components/icons/Icons'

function SculpturalArch() {
  return (
    <>
      <div
        aria-hidden="true"
        className="clarivio-lines-drift pointer-events-none absolute inset-0 z-0 overflow-hidden select-none"
      >
        <svg
          viewBox="0 0 1440 900"
          preserveAspectRatio="xMidYMid slice"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          className="h-full w-full"
        >
          <path
            d="M -120 265 C 240 165, 580 340, 960 215 C 1220 130, 1410 210, 1560 155"
            stroke="var(--motif-line)"
            strokeWidth="1.15"
            strokeLinecap="round"
            opacity="0.7"
          />
          <path
            d="M -120 302 C 255 200, 595 375, 975 250 C 1235 165, 1425 245, 1560 192"
            stroke="var(--motif-line-soft)"
            strokeWidth="1"
            strokeLinecap="round"
            opacity="0.75"
          />
        </svg>
      </div>

      <div
        aria-hidden="true"
        className="clarivio-arch-float pointer-events-none absolute right-0 bottom-0 z-0 h-[44%] w-[68%] overflow-hidden select-none sm:h-[64%] sm:w-[56%] lg:h-[80%] lg:w-[50%]"
      >
        <svg
          viewBox="0 0 680 540"
          preserveAspectRatio="xMaxYMax slice"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          className="h-full w-full"
        >
          <defs>
            <linearGradient
              id="arch-outer-rim"
              x1="120"
              y1="40"
              x2="580"
              y2="490"
              gradientUnits="userSpaceOnUse"
            >
              <stop offset="0%" stopColor="var(--arch-cream-start)" />
              <stop offset="55%" stopColor="var(--arch-cream-mid)" />
              <stop offset="100%" stopColor="var(--arch-cream-end)" />
            </linearGradient>

            <linearGradient
              id="arch-bevel-shadow"
              x1="150"
              y1="140"
              x2="520"
              y2="520"
              gradientUnits="userSpaceOnUse"
            >
              <stop offset="0%" stopColor="var(--arch-bevel-start)" />
              <stop offset="100%" stopColor="var(--arch-bevel-end)" />
            </linearGradient>

            <linearGradient
              id="arch-burgundy-cavity"
              x1="210"
              y1="170"
              x2="580"
              y2="510"
              gradientUnits="userSpaceOnUse"
            >
              <stop offset="0%" stopColor="var(--arch-burgundy-start)" />
              <stop offset="48%" stopColor="var(--arch-burgundy-mid)" />
              <stop offset="100%" stopColor="var(--arch-burgundy-end)" />
            </linearGradient>

            <radialGradient
              id="arch-inner-dome"
              cx="0"
              cy="0"
              r="1"
              gradientUnits="userSpaceOnUse"
              gradientTransform="translate(560 390) rotate(132) scale(340 290)"
            >
              <stop offset="0%" stopColor="var(--arch-cream-start)" />
              <stop offset="58%" stopColor="var(--arch-cream-mid)" />
              <stop offset="100%" stopColor="var(--arch-cream-end)" />
            </radialGradient>

            <filter
              id="arch-soft-shadow"
              x="-12%"
              y="-12%"
              width="124%"
              height="124%"
            >
              <feDropShadow
                dx="-10"
                dy="-6"
                stdDeviation="14"
                floodColor="#2B1C1B"
                floodOpacity="0.11"
              />
            </filter>
          </defs>

          <path
            d="M 105 540 C 122 252, 345 48, 680 34 L 680 540 Z"
            fill="url(#arch-outer-rim)"
            filter="url(#arch-soft-shadow)"
          />
          <path
            d="M 152 540 C 170 282, 372 95, 680 82 L 680 540 Z"
            fill="url(#arch-bevel-shadow)"
          />
          <path
            d="M 178 540 C 196 302, 386 122, 680 108 L 680 540 Z"
            fill="url(#arch-burgundy-cavity)"
          />
          <path
            d="M 272 540 C 318 395, 456 266, 680 236 L 680 540 Z"
            fill="url(#arch-inner-dome)"
          />
        </svg>
      </div>
    </>
  )
}

export function HomePage({ onNavigateAuth, onOpenSettings }) {
  const scrollToSection = (sectionId) => {
    const element = document.getElementById(sectionId)
    if (element) {
      element.scrollIntoView({ behavior: 'smooth' })
    }
  }

  return (
    <div className="min-h-dvh bg-ivory text-ink">
      {/* Above-the-fold Hero */}
      <div className="relative flex min-h-dvh flex-col overflow-hidden">
        <header className="relative z-20 mx-auto flex w-full max-w-7xl items-center justify-between px-6 pt-6 pb-4 sm:px-12 lg:px-16">
          <button
            type="button"
            onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
            className="flex items-center gap-2.5 font-display text-2xl font-semibold tracking-[-0.025em] text-ink sm:text-[26px]"
          >
            <ClarivioLogo className="h-7 w-7" />
            <span>Clarivio</span>
          </button>

          <nav
            aria-label="Marketing navigation"
            className="hidden items-center gap-10 md:flex"
          >
            <button
              type="button"
              onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
              className="relative pb-1 text-[15px] font-medium text-ink"
            >
              Home
              <span
                aria-hidden="true"
                className="absolute right-0 bottom-0 left-0 h-[1.5px] bg-ink"
              />
            </button>
            <button
              type="button"
              onClick={() => scrollToSection('features')}
              className="pb-1 text-[15px] font-normal text-ink-muted transition-colors hover:text-ink"
            >
              Features
            </button>
            <button
              type="button"
              onClick={() => scrollToSection('how-it-works')}
              className="pb-1 text-[15px] font-normal text-ink-muted transition-colors hover:text-ink"
            >
              How It Works
            </button>
          </nav>

          <div className="flex items-center gap-2.5 sm:gap-3">
            <button
              type="button"
              onClick={() => onNavigateAuth('login')}
              className="rounded-full border border-line-strong px-5 py-2 text-sm font-medium text-ink transition-colors hover:bg-champagne sm:px-6"
            >
              Log In
            </button>
            <button
              type="button"
              onClick={() => (onOpenSettings ? onOpenSettings() : onNavigateAuth('signup'))}
              className="rounded-full bg-burgundy px-5 py-2 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover sm:px-6"
            >
              Settings
            </button>
          </div>
        </header>

        <main className="relative z-10 mx-auto flex w-full max-w-7xl flex-1 items-center px-6 pt-8 pb-24 sm:px-12 sm:pb-28 lg:px-16">
          <div className="max-w-2xl">
            <h1
              className="bg-clip-text font-display text-[68px] leading-[0.95] font-semibold tracking-[-0.03em] text-transparent sm:text-[98px] lg:text-[124px]"
              style={{
                backgroundImage:
                  'linear-gradient(to right, var(--hero-grad-start), var(--hero-grad-mid), var(--hero-grad-end))',
              }}
            >
              Clarivio
            </h1>

            <p className="mt-4 font-display text-[21px] leading-snug tracking-[-0.01em] text-ink/85 italic sm:mt-5 sm:text-[25px] lg:text-[27px]">
              Turn unclear ideas into clear briefs.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3.5 sm:mt-10 sm:gap-4">
              <button
                type="button"
                onClick={() => onNavigateAuth('signup')}
                className="inline-flex items-center gap-2.5 rounded-full bg-burgundy px-7 py-3 text-[15px] font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover"
              >
                <span>Get Started</span>
                <ArrowRightIcon className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => onNavigateAuth('login')}
                className="rounded-full border border-line-strong px-8 py-3 text-[15px] font-medium text-ink transition-colors hover:bg-champagne"
              >
                Log In
              </button>
            </div>
          </div>
        </main>

        <SculpturalArch />
      </div>

      {/* Features Section */}
      <section
        id="features"
        className="border-t border-line bg-champagne/65 px-6 py-20 sm:px-12 lg:px-16"
      >
        <div className="mx-auto max-w-7xl">
          <p className="text-xs font-medium tracking-[0.14em] text-burgundy uppercase">
            Features
          </p>
          <h2 className="mt-2 font-display text-3xl font-medium tracking-[-0.02em] text-ink sm:text-4xl">
            Clear project requirements from the very first message.
          </h2>
          <div className="mt-10 grid gap-6 md:grid-cols-3">
            <div className="rounded-xl border border-line bg-offwhite p-6">
              <h3 className="font-serif text-xl font-medium text-ink">
                Requirement Analysis &amp; Classification
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-ink-muted">
                Reads client messages and separates confirmed, unclear, and
                missing details.
              </p>
            </div>
            <div className="rounded-xl border border-line bg-offwhite p-6">
              <h3 className="font-serif text-xl font-medium text-ink">
                Clarity Hub &amp; Visual Studio
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-ink-muted">
                Highlights vague words, tracks original client evidence, and
                organizes visual references.
              </p>
            </div>
            <div className="rounded-xl border border-line bg-offwhite p-6">
              <h3 className="font-serif text-xl font-medium text-ink">
                Project Brief
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-ink-muted">
                Generates an editable project brief with client questions,
                checklists, and PDF export.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* How It Works Section */}
      <section
        id="how-it-works"
        className="border-t border-line bg-ivory px-6 py-20 sm:px-12 lg:px-16"
      >
        <div className="mx-auto max-w-7xl">
          <p className="text-xs font-medium tracking-[0.14em] text-burgundy uppercase">
            How It Works
          </p>
          <h2 className="mt-2 font-display text-3xl font-medium tracking-[-0.02em] text-ink sm:text-4xl">
            Four simple steps to a clear project brief.
          </h2>
          <div className="mt-10 grid gap-6 md:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-line bg-offwhite p-6">
              <span className="font-display text-2xl font-semibold text-burgundy">
                01
              </span>
              <h3 className="mt-3 font-serif text-xl font-medium text-ink">
                Paste Client Message
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-ink-muted">
                Enter or paste what your client sent into the Dashboard box.
              </p>
            </div>

            <div className="rounded-xl border border-line bg-offwhite p-6">
              <span className="font-display text-2xl font-semibold text-burgundy">
                02
              </span>
              <h3 className="mt-3 font-serif text-xl font-medium text-ink">
                Review Intake
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-ink-muted">
                See what is confirmed, what is unclear, and what is missing.
              </p>
            </div>

            <div className="rounded-xl border border-line bg-offwhite p-6">
              <span className="font-display text-2xl font-semibold text-burgundy">
                03
              </span>
              <h3 className="mt-3 font-serif text-xl font-medium text-ink">
                Check Clarity &amp; Visuals
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-ink-muted">
                Spot vague words, check visual ideas, and review client
                questions.
              </p>
            </div>

            <div className="rounded-xl border border-line bg-offwhite p-6">
              <span className="font-display text-2xl font-semibold text-burgundy">
                04
              </span>
              <h3 className="mt-3 font-serif text-xl font-medium text-ink">
                Save &amp; Download Brief
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-ink-muted">
                Edit your final Project Brief, copy it, or download it as a PDF.
              </p>
            </div>
          </div>

          <div className="mt-10">
            <button
              type="button"
              onClick={() => onNavigateAuth('signup')}
              className="inline-flex items-center gap-2 rounded-full bg-burgundy px-7 py-3 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover"
            >
              <span>Get Started</span>
              <ArrowRightIcon className="h-4 w-4" />
            </button>
          </div>
        </div>
      </section>
    </div>
  )
}
