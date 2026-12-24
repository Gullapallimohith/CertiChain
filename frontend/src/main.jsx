import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

// Offline self-hosted Noto font packs across all 10 CertiChain languages
import '@fontsource/noto-sans'
import '@fontsource/noto-sans-devanagari'
import '@fontsource/noto-sans-telugu'
import '@fontsource/noto-sans-tamil'
import '@fontsource/noto-sans-kannada'
import '@fontsource/noto-sans-malayalam'
import '@fontsource/noto-sans-bengali'
import '@fontsource/noto-sans-gujarati'
import '@fontsource/noto-sans-arabic'
import '@fontsource/noto-nastaliq-urdu'

import './i18n'
import './index.css'
import App from './App'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
