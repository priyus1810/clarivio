import { createContext, useContext } from 'react'

export const ACCENT_PRESETS = [
  { id: 'burgundy', label: 'Burgundy (Default)', hex: '#6d1f35', hover: '#581729', muted: '#8a4f5e' },
  { id: 'slate', label: 'Slate Navy', hex: '#1f3a5f', hover: '#172c48', muted: '#4f6582' },
  { id: 'emerald', label: 'Forest Emerald', hex: '#1f5c46', hover: '#174635', muted: '#4b7a68' },
  { id: 'bronze', label: 'Warm Bronze', hex: '#8c4a1f', hover: '#703a17', muted: '#9c6b49' },
  { id: 'plum', label: 'Plum Ink', hex: '#4f254b', hover: '#3c1b39', muted: '#755071' },
]

export const DEFAULT_APPEARANCE = {
  themeMode: 'light',
  accentColor: '#6d1f35',
  fontSize: 'medium',
  interfaceDensity: 'comfortable',
  reduceAnimations: false,
}

export const ThemeContext = createContext(null)

export function useTheme() {
  const context = useContext(ThemeContext)
  if (!context) {
    throw new Error('useTheme must be used within a ThemeProvider')
  }
  return context
}
