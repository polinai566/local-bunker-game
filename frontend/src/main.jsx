import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'
import HomePage from './HomePage.jsx'

const pathname = window.location.pathname.replace(/\/+$/, '') || '/'

const Page = pathname === '/admin' ? App : HomePage

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Page />
  </StrictMode>,
)
