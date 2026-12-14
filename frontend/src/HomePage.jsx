import { useState } from 'react'

function HomePage() {
  const [gameCode, setGameCode] = useState('')
  const [playerName, setPlayerName] = useState('')
  const [message, setMessage] = useState('')

  function handleSubmit(event) {
    event.preventDefault()

    setMessage(
      'Подключение игроков будет добавлено чуть позже.',
    )
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">Б</span>
          <span>Бункер</span>
        </div>

        <a href="/admin" className="topbar-link">
          Администрирование
        </a>
      </header>

      <main className="login-layout">
        <section className="login-card">
          <p className="eyebrow">ИГРОВАЯ КОМНАТА</p>
          <h1>Вход в игру</h1>
          <p className="muted">
            Введите код игры и своё имя, чтобы подключиться.
          </p>

          <form onSubmit={handleSubmit} className="login-form">
            <label htmlFor="game-code">Код игры</label>
            <input
              id="game-code"
              type="text"
              value={gameCode}
              onChange={(event) => {
                setGameCode(event.target.value)
                setMessage('')
              }}
              placeholder="Введите код игры"
              required
              autoComplete="off"
            />

            <label htmlFor="player-name">Имя игрока</label>
            <input
              id="player-name"
              type="text"
              value={playerName}
              onChange={(event) => {
                setPlayerName(event.target.value)
                setMessage('')
              }}
              placeholder="Введите своё имя"
              required
              autoComplete="name"
            />

            <button
              type="submit"
              className="button button-primary button-full"
            >
              Войти в игру
            </button>

            {message && (
              <p className="muted" role="status">
                {message}
              </p>
            )}
          </form>
        </section>
      </main>
    </div>
  )
}

export default HomePage
