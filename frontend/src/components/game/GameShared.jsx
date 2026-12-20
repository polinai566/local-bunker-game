import { CHARACTER_FIELDS } from '../../constants/characterFields.js'

export function GamePanel({ children }) {
  return (
    <main className="lobby-layout">
      <section className="panel lobby-panel">
        {children}
      </section>
    </main>
  )
}

export function BunkerStatus({ lobby }) {
  const eliminatedCount = lobby.players.filter(
    (player) => player.is_eliminated,
  ).length

  const bunkerCapacity = Math.max(
    1,
    Number(lobby.bunker_capacity ?? 1),
  )

  return (
    <div className="bunker-status">
      <div className="bunker-status-item">
        <span>Выбыло</span>
        <strong>{eliminatedCount}</strong>
      </div>

      <div className="bunker-status-item">
        <span>Мест в бункере</span>
        <strong>{bunkerCapacity}</strong>
      </div>
    </div>
  )
}

export function GamePhaseHeader({ lobby, title, subtitle }) {
  return (
    <div className="lobby-heading">
      <div>
        <p className="eyebrow">ИГРОВАЯ КОМНАТА</p>
        <h1>{title}</h1>
        <p className="muted">{subtitle}</p>

        <BunkerStatus lobby={lobby} />
      </div>

      <div className="lobby-code">
        <span>Код игры</span>
        <strong>{lobby.code}</strong>
      </div>
    </div>
  )
}

export function CharacterCardFields({ card }) {
  return (
    <dl className="card-values">
      {CHARACTER_FIELDS.map((field) => (
        <div className="card-value" key={field.key}>
          <dt>{field.label}</dt>
          <dd>{card[field.key]}</dd>
        </div>
      ))}
    </dl>
  )
}

export function CharacterCardDetails({ card }) {
  if (!card) return null

  return (
    <details className="game-details">
      <summary>
        Карточка персонажа — {card.label}
      </summary>

      <div className="game-description">
        <CharacterCardFields card={card} />
      </div>
    </details>
  )
}

export function ApocalypseDetails({ text }) {
  if (!text) return null

  return (
    <details className="game-details">
      <summary>Описание апокалипсиса</summary>

      <div className="game-description">
        <p>{text}</p>
      </div>
    </details>
  )
}

export function ConnectionWarning({ message }) {
  if (!message) return null

  return (
    <p className="lobby-connection-warning" role="status">
      {message}
    </p>
  )
}

export function ActionError({ message }) {
  if (!message) return null

  return (
    <div className="alert alert-error" role="alert">
      {message}
    </div>
  )
}

export function EliminatedPlayers({ players }) {
  const eliminatedPlayers = players.filter(
    (player) => player.is_eliminated,
  )

  if (eliminatedPlayers.length === 0) return null

  return (
    <section>
      <h2>Уже выбыли</h2>

      <ul className="lobby-player-list">
        {eliminatedPlayers.map((player) => (
          <li
            className="lobby-player is-eliminated"
            key={player.id}
          >
            <span>{player.name}</span>
            <span className="card-id">
              Раунд {player.eliminated_round}
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}

export function SessionRestoringScreen() {
  return (
    <main className="login-layout">
      <p className="loading-message">
        Восстановление подключения...
      </p>
    </main>
  )
}
