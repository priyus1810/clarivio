import { useCallback, useEffect, useState } from 'react'
import { ACCENT_PRESETS, DEFAULT_APPEARANCE, ThemeContext } from './useTheme'

const THEME_STORAGE_KEY = 'clarivio-theme'
const APPEARANCE_STORAGE_KEY = 'clarivio-appearance'

function parseHexRgb(hex) {
  const clean = (hex || '').replace('#', '')
  if (clean.length !== 6) return [109, 31, 53]
  return [
    parseInt(clean.slice(0, 2), 16),
    parseInt(clean.slice(2, 4), 16),
    parseInt(clean.slice(4, 6), 16),
  ]
}

function hexToRgba(hex, alpha) {
  const [r, g, b] = parseHexRgb(hex)
  return `rgba(${r}, ${g}, ${b}, ${alpha})`
}

function mixHex(hexA, hexB, weightB) {
  const [r1, g1, b1] = parseHexRgb(hexA)
  const [r2, g2, b2] = parseHexRgb(hexB)
  const w = Math.max(0, Math.min(1, weightB))
  const r = Math.round(r1 + (r2 - r1) * w)
  const g = Math.round(g1 + (g2 - g1) * w)
  const b = Math.round(b1 + (b2 - b1) * w)
  return `#${[r, g, b].map((v) => v.toString(16).padStart(2, '0')).join('')}`
}

function buildDynamicFaviconSvgUrl(topHex, baseHex, overlapHex) {
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">` +
    `<defs>` +
    `<linearGradient id="g" x1="12" y1="4" x2="36" y2="44" gradientUnits="userSpaceOnUse">` +
    `<stop offset="0%" stop-color="${topHex}"/>` +
    `<stop offset="100%" stop-color="${baseHex}"/>` +
    `</linearGradient>` +
    `<clipPath id="c"><rect x="4.6" y="7.5" width="40" height="33" rx="10.5" transform="rotate(-38 24.6 24.0)"/></clipPath>` +
    `</defs>` +
    `<rect x="4.6" y="7.5" width="40" height="33" rx="10.5" transform="rotate(-38 24.6 24.0)" fill="url(#g)"/>` +
    `<rect x="19.25" y="23.25" width="40" height="33" rx="10.5" transform="rotate(-38 39.25 39.75)" fill="#DEC1B1" fill-opacity="0.82"/>` +
    `<g clip-path="url(#c)"><rect x="19.25" y="23.25" width="40" height="33" rx="10.5" transform="rotate(-38 39.25 39.75)" fill="${overlapHex}" fill-opacity="0.9"/></g>` +
    `</svg>`
  return `data:image/svg+xml,${encodeURIComponent(svg)}`
}

function updateDocumentFavicon(isDefaultBurgundy, topHex, baseHex, overlapHex) {
  if (typeof document === 'undefined') return
  const iconLink = document.querySelector('link[rel="icon"]')
  const shortcutLink = document.querySelector('link[rel="shortcut icon"]')
  if (isDefaultBurgundy) {
    if (iconLink) {
      iconLink.type = 'image/png'
      iconLink.href = '/clarivio-logo.png?v=3'
    }
    if (shortcutLink) {
      shortcutLink.href = '/favicon.ico?v=3'
    }
    return
  }
  const svgUrl = buildDynamicFaviconSvgUrl(topHex, baseHex, overlapHex)
  if (iconLink) {
    iconLink.type = 'image/svg+xml'
    iconLink.href = svgUrl
  }
  if (shortcutLink) {
    shortcutLink.type = 'image/svg+xml'
    shortcutLink.href = svgUrl
  }
}

const ACCENT_CSS_PROPS = [
  '--accent',
  '--accent-hover',
  '--accent-soft',
  '--accent-shadow',
  '--muted-burgundy',
  '--muted-burgundy-border',
  '--arch-burgundy-start',
  '--arch-burgundy-mid',
  '--arch-burgundy-end',
  '--motif-line',
  '--hero-grad-mid',
  '--hero-grad-end',
]

function getSystemColorScheme() {
  if (typeof window === 'undefined' || !window.matchMedia) return 'light'
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

function getInitialAppearance() {
  if (typeof window === 'undefined') return DEFAULT_APPEARANCE
  try {
    const raw = window.localStorage.getItem(APPEARANCE_STORAGE_KEY)
    if (raw) {
      const parsed = JSON.parse(raw)
      return {
        ...DEFAULT_APPEARANCE,
        ...parsed,
        themeMode: ['light', 'dark', 'system'].includes(parsed?.themeMode)
          ? parsed.themeMode
          : DEFAULT_APPEARANCE.themeMode,
      }
    }
    const legacy = window.localStorage.getItem(THEME_STORAGE_KEY)
    if (legacy === 'light' || legacy === 'dark' || legacy === 'system') {
      return { ...DEFAULT_APPEARANCE, themeMode: legacy }
    }
  } catch {
    // Ignore storage errors
  }
  return DEFAULT_APPEARANCE
}

export function ThemeProvider({ children }) {
  const [appearance, setAppearanceState] = useState(getInitialAppearance)
  const [systemScheme, setSystemScheme] = useState(getSystemColorScheme)

  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return undefined
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    const onChange = (e) => setSystemScheme(e.matches ? 'dark' : 'light')
    media.addEventListener?.('change', onChange)
    return () => media.removeEventListener?.('change', onChange)
  }, [])

  const theme =
    appearance.themeMode === 'system' ? systemScheme : appearance.themeMode

  useEffect(() => {
    const root = document.documentElement
    root.dataset.theme = theme
    root.removeAttribute('data-palette')
    root.dataset.density = appearance.interfaceDensity || 'comfortable'
    root.dataset.motion = appearance.reduceAnimations ? 'reduced' : 'full'

    const fontMap = { small: '14.5px', medium: '16px', large: '17px' }
    root.style.fontSize = fontMap[appearance.fontSize] || '16px'

    const chosenHex = appearance.accentColor || '#6d1f35'
    if (chosenHex.toLowerCase() === '#6d1f35') {
      ACCENT_CSS_PROPS.forEach((prop) => root.style.removeProperty(prop))
      updateDocumentFavicon(true, '#9c2b52', '#6d1f35', '#4f1224')
    } else {
      const preset = ACCENT_PRESETS.find(
        (p) => p.hex.toLowerCase() === chosenHex.toLowerCase()
      )
      const archStart =
        theme === 'dark'
          ? mixHex(chosenHex, '#000000', 0.42)
          : mixHex(chosenHex, '#000000', 0.28)
      const archEnd =
        theme === 'dark' ? chosenHex : mixHex(chosenHex, '#ffffff', 0.14)
      const accentBase =
        theme === 'dark' ? mixHex(chosenHex, '#ffffff', 0.28) : chosenHex

      if (theme === 'dark') {
        root.style.setProperty('--accent', accentBase)
        root.style.setProperty('--accent-hover', mixHex(chosenHex, '#ffffff', 0.38))
        root.style.setProperty('--accent-soft', hexToRgba(accentBase, 0.18))
        root.style.setProperty('--accent-shadow', `0 2px 8px ${hexToRgba(accentBase, 0.24)}`)
        root.style.setProperty('--muted-burgundy', mixHex(chosenHex, '#ffffff', 0.44))
        root.style.setProperty('--muted-burgundy-border', hexToRgba(accentBase, 0.32))
        root.style.setProperty('--arch-burgundy-start', archStart)
        root.style.setProperty('--arch-burgundy-mid', mixHex(chosenHex, '#000000', 0.18))
        root.style.setProperty('--arch-burgundy-end', archEnd)
        root.style.setProperty('--motif-line', hexToRgba(accentBase, 0.16))
        root.style.setProperty('--hero-grad-mid', mixHex('#f4ede3', accentBase, 0.45))
        root.style.setProperty('--hero-grad-end', accentBase)
      } else {
        root.style.setProperty('--accent', chosenHex)
        root.style.setProperty('--accent-hover', preset?.hover || mixHex(chosenHex, '#000000', 0.2))
        root.style.setProperty('--accent-soft', hexToRgba(chosenHex, 0.1))
        root.style.setProperty('--accent-shadow', `0 2px 8px ${hexToRgba(chosenHex, 0.2)}`)
        root.style.setProperty('--muted-burgundy', preset?.muted || mixHex(chosenHex, '#ffffff', 0.26))
        root.style.setProperty('--muted-burgundy-border', hexToRgba(chosenHex, 0.24))
        root.style.setProperty('--arch-burgundy-start', archStart)
        root.style.setProperty('--arch-burgundy-mid', chosenHex)
        root.style.setProperty('--arch-burgundy-end', archEnd)
        root.style.setProperty('--motif-line', hexToRgba(chosenHex, 0.14))
        root.style.setProperty('--hero-grad-mid', mixHex('#1a1615', chosenHex, 0.58))
        root.style.setProperty('--hero-grad-end', chosenHex)
      }
      updateDocumentFavicon(false, archEnd, accentBase, archStart)
    }

    try {
      window.localStorage.setItem(APPEARANCE_STORAGE_KEY, JSON.stringify(appearance))
      window.localStorage.setItem(THEME_STORAGE_KEY, appearance.themeMode)
    } catch {
      // Ignore storage access errors
    }
  }, [appearance, theme])

  const setAppearance = useCallback((patch) => {
    setAppearanceState((prev) => ({
      ...prev,
      ...(typeof patch === 'function' ? patch(prev) : patch),
    }))
  }, [])

  const resetAppearance = useCallback(() => {
    setAppearanceState(DEFAULT_APPEARANCE)
  }, [])

  const setTheme = useCallback((nextMode) => {
    if (!['light', 'dark', 'system'].includes(nextMode)) return
    setAppearanceState((prev) => ({ ...prev, themeMode: nextMode }))
  }, [])

  const toggleTheme = useCallback(() => {
    setAppearanceState((prev) => {
      const currentEffective =
        prev.themeMode === 'system' ? systemScheme : prev.themeMode
      return {
        ...prev,
        themeMode: currentEffective === 'light' ? 'dark' : 'light',
      }
    })
  }, [systemScheme])

  return (
    <ThemeContext.Provider
      value={{
        theme,
        themeMode: appearance.themeMode,
        systemScheme,
        appearance,
        setTheme,
        setAppearance,
        resetAppearance,
        toggleTheme,
      }}
    >
      {children}
    </ThemeContext.Provider>
  )
}
