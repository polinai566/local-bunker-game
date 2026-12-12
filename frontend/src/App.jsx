import { useEffect, useState } from 'react'
import './App.css'

function App() {
  const [backendStatus, setBackendStatus] = useState('Проверка...')

  useEffect(() => {
    fetch('/api/health')
      .then((response) => {
        if (!response.ok) {
          throw new Error('API error')
        }
        return response.json()
      })
      .then((data) => {
        setBackendStatus(data.status === 'ok' ? 'Подключён' : 'Неизвестный ответ')
      })
      .catch(() => {
        setBackendStatus('Недоступен')
      })
  }, [])

  return (
    <main>
      <h1>Local Bunker Game</h1>
      <p>Backend: {backendStatus}</p>
    </main>
  )
}

export default App
