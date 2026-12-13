import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'
import { clarivioBackendAdapters } from './services/backendAdapter'
import { configureClarivioAdapters } from './services/clarivioService'

configureClarivioAdapters(clarivioBackendAdapters)

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
