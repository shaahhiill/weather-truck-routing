import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/overpass/wght.css'
import { App } from './App'
// Before our own styles, which override some of it. Loaded with the map, it would
// come last and win, leaving the map with no height.
import 'maplibre-gl/dist/maplibre-gl.css'
import './styles.css'

const root = document.getElementById('root')
if (!root) throw new Error('index.html has no #root element')

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
