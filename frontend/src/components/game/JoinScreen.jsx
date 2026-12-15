export default function JoinScreen({
  gameCode,
  playerName,
  loading,
  error,
  onGameCodeChange,
  onPlayerNameChange,
  onSubmit,
}) {
  return (
    <main className="login-layout">
      <section className="login-card">
        <p className="eyebrow">ИГРОВАЯ КОМНАТА</p>
        <h1>Вход в игру</h1>

        <p className="muted">
          Введите код игры и своё имя, чтобы подключиться.
        </p>

        <form onSubmit={onSubmit} className="login-form">
          <label htmlFor="game-code">Код игры</label>

          <input
            id="game-code"
            type="text"
            value={gameCode}
            onChange={(event) =>
              onGameCodeChange(event.target.value)
            }
            placeholder="Введите код игры"
            required
            autoComplete="off"
          />

          <label htmlFor="player-name">Имя игрока</label>

          <input
            id="player-name"
            type="text"
            value={playerName}
            onChange={(event) =>
              onPlayerNameChange(event.target.value)
            }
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
  )
}
