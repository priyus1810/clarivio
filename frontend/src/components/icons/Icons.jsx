import { useId } from 'react'

export function ClarivioLogo({ className = 'h-7 w-7' }) {
  const uid = useId().replace(/:/g, '_')
  const gradId = `clarivio-logo-grad-${uid}`
  const clipId = `clarivio-logo-clip-${uid}`

  return (
    <svg
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className={`inline-block shrink-0 select-none ${className}`}
    >
      <defs>
        <linearGradient
          id={gradId}
          x1="12"
          y1="4"
          x2="36"
          y2="44"
          gradientUnits="userSpaceOnUse"
        >
          <stop offset="0%" stopColor="var(--arch-burgundy-end, #A8325B)" />
          <stop offset="100%" stopColor="var(--accent, #6D1F35)" />
        </linearGradient>
        <clipPath id={clipId}>
          <rect
            x="4.6"
            y="7.5"
            width="40"
            height="33"
            rx="10.5"
            transform="rotate(-38 24.6 24.0)"
          />
        </clipPath>
      </defs>
      <rect
        x="4.6"
        y="7.5"
        width="40"
        height="33"
        rx="10.5"
        transform="rotate(-38 24.6 24.0)"
        fill={`url(#${gradId})`}
      />
      <rect
        x="19.25"
        y="23.25"
        width="40"
        height="33"
        rx="10.5"
        transform="rotate(-38 39.25 39.75)"
        fill="#DEC1B1"
        fillOpacity="0.82"
      />
      <g clipPath={`url(#${clipId})`}>
        <rect
          x="19.25"
          y="23.25"
          width="40"
          height="33"
          rx="10.5"
          transform="rotate(-38 39.25 39.75)"
          fill="var(--arch-burgundy-start, #4F1224)"
          fillOpacity="0.9"
        />
      </g>
    </svg>
  )
}

export function NavIcon({ id, className = 'h-[18px] w-[18px]' }) {
  const shared = {
    viewBox: '0 0 20 20',
    fill: 'none',
    xmlns: 'http://www.w3.org/2000/svg',
    className,
    'aria-hidden': true,
  }

  switch (id) {
    case 'dashboard':
      return (
        <svg {...shared}>
          <rect
            x="2.75"
            y="2.75"
            width="6"
            height="6.5"
            rx="1.5"
            stroke="currentColor"
            strokeWidth="1.45"
          />
          <rect
            x="11.25"
            y="2.75"
            width="6"
            height="4.5"
            rx="1.5"
            stroke="currentColor"
            strokeWidth="1.45"
          />
          <rect
            x="2.75"
            y="11.5"
            width="6"
            height="5.75"
            rx="1.5"
            stroke="currentColor"
            strokeWidth="1.45"
          />
          <rect
            x="11.25"
            y="9.5"
            width="6"
            height="7.75"
            rx="1.5"
            stroke="currentColor"
            strokeWidth="1.45"
          />
        </svg>
      )
    case 'new-request':
      return (
        <svg {...shared}>
          <path
            d="M10 2.75L11.65 6.95L16 8.5L11.65 10.05L10 14.25L8.35 10.05L4 8.5L8.35 6.95L10 2.75Z"
            stroke="currentColor"
            strokeWidth="1.45"
            strokeLinejoin="round"
          />
          <path
            d="M15.25 13.5V17.25M13.38 15.38H17.12"
            stroke="currentColor"
            strokeWidth="1.45"
            strokeLinecap="round"
          />
        </svg>
      )
    case 'clarity-hub':
      return (
        <svg {...shared}>
          <circle
            cx="10"
            cy="10"
            r="6.75"
            stroke="currentColor"
            strokeWidth="1.45"
          />
          <circle
            cx="10"
            cy="10"
            r="2.6"
            stroke="currentColor"
            strokeWidth="1.45"
          />
          <path
            d="M10 3.25V5.25M10 14.75V16.75M3.25 10H5.25M14.75 10H16.75"
            stroke="currentColor"
            strokeWidth="1.45"
            strokeLinecap="round"
          />
        </svg>
      )
    case 'visual-resource':
      return (
        <svg {...shared}>
          <rect
            x="3"
            y="3.5"
            width="14"
            height="13"
            rx="2"
            stroke="currentColor"
            strokeWidth="1.45"
          />
          <circle cx="7.25" cy="7.75" r="1.25" fill="currentColor" />
          <path
            d="M3.75 14L7.75 10.25L10.75 13L13 11L16.25 14"
            stroke="currentColor"
            strokeWidth="1.45"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      )
    case 'questions-checklist':
      return (
        <svg {...shared}>
          <path
            d="M4.25 6L5.6 7.35L8.25 4.7"
            stroke="currentColor"
            strokeWidth="1.45"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M4.25 11.25L5.6 12.6L8.25 9.95"
            stroke="currentColor"
            strokeWidth="1.45"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M10.25 6.25H16M10.25 11.5H16M4.25 15.75H16"
            stroke="currentColor"
            strokeWidth="1.45"
            strokeLinecap="round"
          />
        </svg>
      )
    case 'project-brief':
      return (
        <svg {...shared}>
          <path
            d="M5.25 2.75H12.25L15.75 6.25V16.25C15.75 16.8 15.3 17.25 14.75 17.25H5.25C4.7 17.25 4.25 16.8 4.25 16.25V3.75C4.25 3.2 4.7 2.75 5.25 2.75Z"
            stroke="currentColor"
            strokeWidth="1.45"
            strokeLinejoin="round"
          />
          <path
            d="M12 2.75V6.5H15.75"
            stroke="currentColor"
            strokeWidth="1.45"
            strokeLinejoin="round"
          />
          <path
            d="M7 10.25H13M7 13.25H11"
            stroke="currentColor"
            strokeWidth="1.45"
            strokeLinecap="round"
          />
        </svg>
      )
    case 'history':
      return (
        <svg {...shared}>
          <path
            d="M3.5 10C3.5 13.59 6.41 16.5 10 16.5C13.59 16.5 16.5 13.59 16.5 10C16.5 6.41 13.59 3.5 10 3.5C7.62 3.5 5.54 4.78 4.41 6.7"
            stroke="currentColor"
            strokeWidth="1.45"
            strokeLinecap="round"
          />
          <path
            d="M3.75 3.75V7H7"
            stroke="currentColor"
            strokeWidth="1.45"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M10 6.75V10.25L12.5 11.75"
            stroke="currentColor"
            strokeWidth="1.45"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      )
    case 'settings':
      return (
        <svg {...shared}>
          <circle
            cx="10"
            cy="10"
            r="2.6"
            stroke="currentColor"
            strokeWidth="1.45"
          />
          <path
            d="M10 2.75V4.4M10 15.6V17.25M4.87 4.87L6.04 6.04M13.96 13.96L15.13 15.13M2.75 10H4.4M15.6 10H17.25M4.87 15.13L6.04 13.96M13.96 6.04L15.13 4.87"
            stroke="currentColor"
            strokeWidth="1.45"
            strokeLinecap="round"
          />
        </svg>
      )
    default:
      return null
  }
}

export function UserProfileIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <circle cx="10" cy="7" r="3" stroke="currentColor" strokeWidth="1.5" />
      <path
        d="M4.5 16.5C5.4 13.9 7.5 12.5 10 12.5C12.5 12.5 14.6 13.9 15.5 16.5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  )
}

export function SunIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <circle cx="10" cy="10" r="3.25" stroke="currentColor" strokeWidth="1.5" />
      <path
        d="M10 2.5V4M10 16V17.5M4.7 4.7L5.76 5.76M14.24 14.24L15.3 15.3M2.5 10H4M16 10H17.5M4.7 15.3L5.76 14.24M14.24 5.76L15.3 4.7"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  )
}

export function MoonIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M16.1 12.2A6.5 6.5 0 0 1 7.8 3.9a6.65 6.65 0 1 0 8.3 8.3Z"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function ChevronSelectorIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M7 8L10 5L13 8M7 12L10 15L13 12"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function MenuIcon({ className = 'h-5 w-5' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M3.5 5.75H16.5M3.5 10H16.5M3.5 14.25H16.5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  )
}

export function CloseIcon({ className = 'h-5 w-5' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M5 5L15 15M15 5L5 15"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  )
}

export function PaperclipIcon({ className = 'h-[18px] w-[18px]' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M13.85 6.85L8.2 12.5C7.42 13.28 6.15 13.28 5.37 12.5C4.59 11.72 4.59 10.45 5.37 9.67L11.4 3.64C12.77 2.27 14.99 2.27 16.36 3.64C17.73 5.01 17.73 7.23 16.36 8.6L10.15 14.81C8.19 16.77 5.02 16.77 3.06 14.81C1.1 12.85 1.1 9.68 3.06 7.72L8.7 2.08"
        stroke="currentColor"
        strokeWidth="1.45"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function ArrowRightIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M4.5 10H15.5M11.25 5.75L15.5 10L11.25 14.25"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function LogOutIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M7.5 16.25H4.75C4.2 16.25 3.75 15.8 3.75 15.25V4.75C3.75 4.2 4.2 3.75 4.75 3.75H7.5M12.75 13.5L16.25 10L12.75 6.5M16 10H7.5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function ArrowLeftIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M15.5 10H4.5M8.75 5.75L4.5 10L8.75 14.25"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function CopyIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <rect
        x="7"
        y="7"
        width="9.5"
        height="9.5"
        rx="1.75"
        stroke="currentColor"
        strokeWidth="1.45"
      />
      <path
        d="M13 7V4.75C13 3.92 12.33 3.25 11.5 3.25H4.75C3.92 3.25 3.25 3.92 3.25 4.75V11.5C3.25 12.33 3.92 13 4.75 13H7"
        stroke="currentColor"
        strokeWidth="1.45"
        strokeLinecap="round"
      />
    </svg>
  )
}

export function CheckIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M4.5 10.5L8.25 14.25L15.75 6.25"
        stroke="currentColor"
        strokeWidth="1.65"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function PlusIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M10 4.25V15.75M4.25 10H15.75"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </svg>
  )
}

export function EyeIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M2.5 10C3.9 6.85 6.7 5 10 5C13.3 5 16.1 6.85 17.5 10C16.1 13.15 13.3 15 10 15C6.7 15 3.9 13.15 2.5 10Z"
        stroke="currentColor"
        strokeWidth="1.45"
        strokeLinejoin="round"
      />
      <circle cx="10" cy="10" r="2.25" stroke="currentColor" strokeWidth="1.45" />
    </svg>
  )
}

export function EyeOffIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M3.25 3.25L16.75 16.75"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <path
        d="M8.35 5.25C8.88 5.08 9.43 5 10 5C13.3 5 16.1 6.85 17.5 10C16.95 11.24 16.18 12.29 15.24 13.12M5.25 6.45C4.1 7.36 3.16 8.56 2.5 10C3.9 13.15 6.7 15 10 15C11.18 15 12.29 14.76 13.28 14.32"
        stroke="currentColor"
        strokeWidth="1.45"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M8.45 8.45C8.05 8.85 7.8 9.4 7.8 10C7.8 11.21 8.79 12.2 10 12.2C10.6 12.2 11.15 11.95 11.55 11.55"
        stroke="currentColor"
        strokeWidth="1.45"
        strokeLinecap="round"
      />
    </svg>
  )
}

export function DocumentCheckIcon({ className = 'h-5 w-5' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M5.25 2.75H11.75L15.25 6.25V15.75C15.25 16.3 14.8 16.75 14.25 16.75H5.25C4.7 16.75 4.25 16.3 4.25 15.75V3.75C4.25 3.2 4.7 2.75 5.25 2.75Z"
        stroke="currentColor"
        strokeWidth="1.45"
        strokeLinejoin="round"
      />
      <path
        d="M7.25 11.25L9.1 13.1L12.75 9.25"
        stroke="currentColor"
        strokeWidth="1.45"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function RefreshIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M16.25 10A6.25 6.25 0 1 1 14.42 5.58"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <path
        d="M14.75 2.75V6.1H11.4"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function TrashIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M4.25 5.5H15.75"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <path
        d="M7.5 5.5V4C7.5 3.45 7.95 3 8.5 3H11.5C12.05 3 12.5 3.45 12.5 4V5.5"
        stroke="currentColor"
        strokeWidth="1.45"
        strokeLinejoin="round"
      />
      <path
        d="M5.75 5.5L6.4 15.6C6.45 16.25 6.98 16.75 7.64 16.75H12.36C13.02 16.75 13.55 16.25 13.6 15.6L14.25 5.5"
        stroke="currentColor"
        strokeWidth="1.45"
        strokeLinejoin="round"
      />
      <path
        d="M8.5 8.5V13.75M11.5 8.5V13.75"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
    </svg>
  )
}
