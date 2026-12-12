export function FlowingBackground({ variant = 'workspace' }) {
  const isWorkspace = variant === 'workspace'

  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-0 overflow-hidden select-none"
    >
      {/* Full-canvas layered flowing curves & upper sweeping champagne ribbon */}
      <svg
        viewBox="0 0 1440 900"
        preserveAspectRatio="xMidYMid slice"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="h-full w-full"
      >
        <defs>
          <linearGradient
            id="bg-champagne-ribbon"
            x1="0"
            y1="140"
            x2="1320"
            y2="780"
            gradientUnits="userSpaceOnUse"
          >
            <stop offset="0%" stopColor="var(--arch-cream-start)" />
            <stop offset="55%" stopColor="var(--arch-cream-mid)" />
            <stop offset="100%" stopColor="var(--arch-cream-end)" />
          </linearGradient>

          <linearGradient
            id="bg-ribbon-bevel"
            x1="120"
            y1="80"
            x2="1240"
            y2="760"
            gradientUnits="userSpaceOnUse"
          >
            <stop offset="0%" stopColor="var(--arch-bevel-start)" />
            <stop offset="100%" stopColor="var(--arch-bevel-end)" />
          </linearGradient>

          <filter
            id="bg-sculptural-shadow"
            x="-10%"
            y="-10%"
            width="120%"
            height="120%"
          >
            <feDropShadow
              dx="0"
              dy="8"
              stdDeviation="16"
              floodColor="#241615"
              floodOpacity="0.06"
            />
          </filter>
        </defs>

        {/* Upper-left to mid-right sweeping sculptural champagne arc */}
        <g
          className="clarivio-ribbon-float"
          opacity={isWorkspace ? '0.68' : '0.55'}
        >
          <path
            d="M -120 -60 C 260 65, 620 -20, 960 155 C 1220 290, 1410 190, 1560 95 L 1560 -120 L -120 -120 Z"
            fill="url(#bg-champagne-ribbon)"
            filter="url(#bg-sculptural-shadow)"
          />
          <path
            d="M -120 -42 C 265 82, 625 -4, 965 170 C 1225 304, 1415 204, 1560 112"
            stroke="url(#bg-ribbon-bevel)"
            strokeWidth="1.5"
            opacity="0.7"
          />
        </g>

        {/* Delicate floating curved contour lines across the ivory canvas */}
        <g
          className="clarivio-lines-drift"
          opacity={isWorkspace ? '0.9' : '0.75'}
        >
          <path
            d="M -100 340 C 240 215, 580 410, 940 265 C 1210 155, 1380 240, 1560 175"
            stroke="var(--motif-line)"
            strokeWidth="1.25"
            strokeLinecap="round"
          />
          <path
            d="M -100 378 C 255 250, 595 445, 955 302 C 1225 192, 1395 278, 1560 212"
            stroke="var(--motif-line-soft)"
            strokeWidth="1.15"
            strokeLinecap="round"
          />
          <path
            d="M -80 735 C 240 600, 560 785, 910 640 C 1175 530, 1365 620, 1560 545"
            stroke="var(--motif-line)"
            strokeWidth="1.2"
            strokeLinecap="round"
          />
          <path
            d="M -80 772 C 255 636, 575 822, 925 678 C 1190 568, 1380 658, 1560 584"
            stroke="var(--motif-line-soft)"
            strokeWidth="1"
            strokeLinecap="round"
          />
        </g>
      </svg>

      {/* Bottom-right sculptural layered champagne & wine-burgundy arch */}
      <div
        className={`clarivio-arch-float absolute right-0 bottom-0 h-[42%] w-[60%] sm:h-[58%] sm:w-[46%] lg:h-[70%] lg:w-[40%] ${
          isWorkspace ? 'opacity-[0.42] dark:opacity-[0.55]' : 'opacity-85'
        }`}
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
              id="ws-arch-outer"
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
              id="ws-arch-bevel"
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
              id="ws-arch-burgundy"
              x1="210"
              y1="170"
              x2="580"
              y2="510"
              gradientUnits="userSpaceOnUse"
            >
              <stop offset="0%" stopColor="var(--arch-burgundy-start)" />
              <stop offset="50%" stopColor="var(--arch-burgundy-mid)" />
              <stop offset="100%" stopColor="var(--arch-burgundy-end)" />
            </linearGradient>

            <radialGradient
              id="ws-arch-dome"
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
          </defs>

          <path
            d="M 105 540 C 122 252, 345 48, 680 34 L 680 540 Z"
            fill="url(#ws-arch-outer)"
          />
          <path
            d="M 152 540 C 170 282, 372 95, 680 82 L 680 540 Z"
            fill="url(#ws-arch-bevel)"
          />
          <path
            d="M 178 540 C 196 302, 386 122, 680 108 L 680 540 Z"
            fill="url(#ws-arch-burgundy)"
          />
          <path
            d="M 272 540 C 318 395, 456 266, 680 236 L 680 540 Z"
            fill="url(#ws-arch-dome)"
          />
        </svg>
      </div>
    </div>
  )
}
