import {
  GamePanel,
  ApocalypseDetails,
  ActionError,
  BunkerStatus,
} from './GameShared.jsx'
import WorldCardHistory from './WorldCardHistory.jsx'

function FinalCharacterCard({ player }) {
  return (
    <details
      className={`character-card ${
        player.is_eliminated ? 'is-eliminated' : ''
      }`}
    >
      <summary>
        <span className="card-summary-title">
          {player.name}
        </span>

        <span className="card-id">
          {player.character_card_label || 'Персонаж'}
        </span>
      </summary>

      <div className="card-details">
        <p className="muted">
          {player.is_eliminated
            ? `Выбыл в раунде ${player.eliminated_round}`
            : 'Выжил'}
        </p>

        {player.revealed_fields.length > 0 ? (
          <dl className="card-values">
            {player.revealed_fields.map((field) => (
              <div className="card-value" key={field.key}>
                <dt>{field.label}</dt>
                <dd>{field.value}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <p className="muted">
            Карточка персонажа не была распределена.
          </p>
        )}
      </div>
    </details>
  )
}

export default function FinishedScreen({
  lobby,
  onLeaveGame,
  gameActionError,
  onToggleWorldCardVisibility,
  updatingWorldCardKey,
}) {
  const survivors = lobby.players.filter(
    (player) => !player.is_eliminated,
  )

  const eliminated = lobby.players.filter(
    (player) => player.is_eliminated,
  )

  return (
    <GamePanel>
      <div>
        <p className="eyebrow">ИГРОВАЯ КОМНАТА</p>
        <h1>Игра завершена</h1>
        <p className="muted">
          Код игры: {lobby.code}
        </p>

        <BunkerStatus lobby={lobby} />
      </div>

      <ApocalypseDetails text={lobby.apocalypse_text} />

      <WorldCardHistory
        cards={lobby.opened_world_cards || []}
        isHost={lobby.current_player_is_host}
        onToggleVisibility={onToggleWorldCardVisibility}
        updatingCardKey={updatingWorldCardKey}
      />
      <ActionError message={gameActionError} />

      <section>
        <h2>Итог игры</h2>

        <div className="game-ending-text">
          {lobby.ending_text ||
            'Игра была завершена без заданного текста концовки.'}
        </div>
      </section>

      <section>
        <h2>Выжившие</h2>

        <div className="card-list">
          {survivors.map((player) => (
            <FinalCharacterCard
              player={player}
              key={player.id}
            />
          ))}
        </div>
      </section>

      <section>
        <h2>Выбывшие</h2>

        {eliminated.length > 0 ? (
          <div className="card-list">
            {eliminated.map((player) => (
              <FinalCharacterCard
                player={player}
                key={player.id}
              />
            ))}
          </div>
        ) : (
          <p className="muted">Никто не выбыл.</p>
        )}
      </section>

      {lobby.current_player_is_host && (
        <section>
          <button
            type="button"
            className="button button-secondary button-full"
            onClick={onLeaveGame}
          >
            Выйти из игры
          </button>
        </section>
      )}
    </GamePanel>
  )
}
