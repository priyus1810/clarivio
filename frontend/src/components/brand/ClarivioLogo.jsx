import { useId } from 'react'

const SIZE_MAP = {
  xs: {
    symbol: 'h-6 w-6',
    text: 'text-[18px]',
    gap: 'gap-2',
  },
  sm: {
    symbol: 'h-7 w-7',
    text: 'text-[21px]',
    gap: 'gap-2',
  },
  md: {
    symbol: 'h-8 w-8',
    text: 'text-[24px]',
    gap: 'gap-2.5',
  },
  lg: {
    symbol: 'h-10 w-10',
    text: 'text-[30px]',
    gap: 'gap-3',
  },
}

export function ClarivioSymbol({ className = 'h-8 w-8', animate = true }) {
  const gradId = useId()

  return (
    <svg
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={`${className} shrink-0 overflow-visible`}
      style={{ isolation: 'isolate' }}
      aria-hidden="true"
    >
      <defs>
        <linearGradient
          id={gradId}
          x1="10"
          y1="6"
          x2="38"
          y2="42"
          gradientUnits="userSpaceOnUse"
        >
          <stop offset="0%" stopColor="#A42C54" />
          <stop offset="100%" stopColor="#620C28" />
        </linearGradient>
      </defs>

      <g className={animate ? 'clarivio-symbol-burgundy' : undefined}>
        <rect
          x="6"
          y="10"
          width="36.4"
          height="28.4"
          rx="8"
          transform="rotate(-42 24.2 24.2)"
          fill={`url(#${gradId})`}
        />
      </g>

      <g className={animate ? 'clarivio-symbol-beige' : undefined}>
        <rect
          x="21.6"
          y="25.6"
          width="36.4"
          height="28.4"
          rx="8"
          transform="rotate(-42 39.8 39.8)"
          fill="#CEB29F"
          fillOpacity="0.82"
          stroke="#EADACF"
          strokeOpacity="0.32"
          strokeWidth="0.65"
          style={{ mixBlendMode: 'multiply' }}
        />
      </g>
    </svg>
  )
}

export function ClarivioLogo({
  size = 'md',
  showWordmark = true,
  animate = true,
  className = '',
  wordmarkClassName = '',
}) {
  const tokens = SIZE_MAP[size] ?? SIZE_MAP.md

  return (
    <span
      className={`inline-flex items-center ${tokens.gap} select-none ${className}`}
    >
      <ClarivioSymbol className={tokens.symbol} animate={animate} />
      {showWordmark && (
        <span
          className={`font-serif ${tokens.text} leading-none font-semibold tracking-[-0.02em] text-burgundy ${
            animate ? 'clarivio-wordmark-enter' : ''
          } ${wordmarkClassName}`}
        >
          Clarivio.
        </span>
      )}
    </span>
  )
}
