import { useState } from 'react'

async function getErrorMessage(response, fallback) {
  try {
    const data = await response.json()

    if (typeof data.detail === 'string') {
      return data.detail
    }

    if (Array.isArray(data.detail)) {
      return data.detail.map((item) => item.msg).join('; ')
    }

    return fallback
  } catch {
    return fallback
  }
}

function HomePage() {
  const [gameCode, setGameCode] = useState('')
  const [playerName, setPlayerName] = useState('')

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const [lobby, setLobby] = useState(null)

  async function handleSubmit(event) {
    event.preventDefault()

    setError('')
    setLoading(true)

    try {
      // Подключаем игрока к игре
      const joinResponse = await fetch('/api/games/join', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          code: gameCode.trim(),
          name: playerName.trim(),
        }),
      })

      if (!joinResponse.ok) {
        throw new Error(
          await getErrorMessage(
            joinResponse,
            'Не удалось подключиться к игре',
          ),
        )
      }

      const player = await joinResponse.json()

      // Получаем безопасное состояние Lobby
      const params = new URLSearchParams({
        code: player.game_code,
        player_name: player.name,
      })

      const lobbyResponse = await fetch(
        `/api/games/lobby?${params.toString()}`,
      )

      if (!lobbyResponse.ok) {
        throw new Error(
          await getErrorMessage(
            lobbyResponse,
            'Не удалось загрузить комнату ожидания',
          ),
        )
      }

      const lobbyData = await lobbyResponse.json()

      setLobby(lobbyData)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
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

      {lobby ? (
        <main className="lobby-layout">
          <section className="panel lobby-panel">
            <div className="lobby-heading">
              <div>
                <p className="eyebrow">ИГРОВАЯ КОМНАТА</p>
                <h1>
                  {lobby.current_player_is_host
                    ? 'Комната ведущего'
                    : 'Комната ожидания'}
                </h1>
                <p className="muted">
                  {lobby.current_player_is_host
                    ? 'Вы вошли как ведущий.'
                    : `Вы вошли как ${lobby.current_player_name}.`}
                </p>
              </div>

              <div className="lobby-code">
                <span>Код игры</span>
                <strong>{lobby.code}</strong>
              </div>
            </div>

            <section className="lobby-apocalypse">
              <p className="eyebrow">АПОКАЛИПСИС</p>
              <p className="lobby-apocalypse-text">
                {lobby.apocalypse_text}
              </p>
            </section>

            <section>
              <div className="lobby-section-heading">
                <h2>Участники</h2>
                <span className="lobby-counter">
                  {lobby.joined_players_count} / {lobby.num_players}
                </span>
              </div>

              {lobby.players.length === 0 ? (
                <p className="muted">
                  Пока никто из игроков не подключился.
                </p>
              ) : (
                <ul className="lobby-player-list">
                  {lobby.players.map((player) => (
                    <li
                      className="lobby-player"
                      key={player.name}
                    >
                      <span>{player.name}</span>

                      {player.name === lobby.current_player_name && (
                        <span className="lobby-you">Вы</span>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <div className="lobby-waiting">
              {lobby.current_player_is_host
                ? 'Ожидание подключения игроков.'
                : 'Ожидайте начала игры.'}
            </div>
          </section>
        </main>
      ) : (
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
                  setError('')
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
                  setError('')
                }}
                placeholder="Введите своё имя"
                required
                autoComplete="name"
              />

              {error && (
                <div className="alert alert-error" role="alert">
                  {error}
                </div>
              )}

              <button
                type="submit"
                className="button button-primary button-full"
                disabled={loading}
              >
                {loading ? 'Подключение...' : 'Войти в игру'}
              </button>
            </form>
          </section>
        </main>
      )}
    </div>
  )
}

export default HomePage
