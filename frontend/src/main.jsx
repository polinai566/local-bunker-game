import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './styles/common.css'
import './styles/admin.css'
import './styles/game.css'
import App from './App.jsx'
import HomePage from './HomePage.jsx'

const pathname = window.location.pathname.replace(/\/+$/, '') || '/'

const Page = pathname === '/admin' ? App : HomePage

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Page />
  </StrictMode>,
)
