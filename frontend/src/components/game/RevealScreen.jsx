import {
  GamePanel,
  GamePhaseHeader,
  ApocalypseDetails,
  CharacterCardFields,
  ConnectionWarning,
  ActionError,
} from './GameShared.jsx'

import { CHARACTER_FIELDS } from '../../constants/characterFields.js'

export default function RevealScreen({
  lobby,
  currentPlayerIsEliminated,
  connectionError,
  gameActionError,
  currentPlayerRevealedFields,
  hasRevealedThisRound,
  revealingCategory,
  startingVoting,
  onRevealCategory,
  onStartVoting,
}) {
  return (
    <GamePanel>
      <GamePhaseHeader
        lobby={lobby}
        title="Раскрытие карточек"
        subtitle={`Раунд ${lobby.current_round}`}
      />

      <ApocalypseDetails text={lobby.apocalypse_text} />

      {lobby.last_eliminated_player_name && (
        <div className="lobby-waiting">
          В прошлом раунде из бункера выбыл(а):{' '}
          {lobby.last_eliminated_player_name}.
        </div>
      )}

      <ConnectionWarning message={connectionError} />
      <ActionError message={gameActionError} />

      {lobby.current_player_is_host ? (
        <>
          <section>
            <h2>Карточки персонажей</h2>

            <div className="card-list">
              {(lobby.character_assignments || []).map(
                (assignment) => {
                  const player = lobby.players.find(
                    (item) => item.name === assignment.player_name,
                  )

                  return (
                    <details
                      className="character-card"
                      key={assignment.player_name}
                    >
                      <summary>
                        <span className="card-summary-title">
                          {assignment.player_name}
                          {' — '}
                          {assignment.character_card.label}
                        </span>
                      </summary>

                      <div className="card-details">
                        <CharacterCardFields
                          card={assignment.character_card}
                        />

                        <p className="muted">
                          Раскрыто характеристик:{' '}
                          {player?.revealed_fields.length || 0}
                        </p>
                      </div>
                    </details>
                  )
                },
              )}
            </div>
          </section>

      {lobby.all_players_revealed ? (
        <>
          <div className="lobby-waiting">
            Все живые игроки готовы. Можно начинать голосование.
          </div>
      
          <button
            type="button"
            className="button button-primary button-full"
            onClick={() => onStartVoting(false)}
            disabled={startingVoting}
          >
            Перейти к голосованию
          </button>
        </>
      ) : (
        <>
          <div className="lobby-waiting">
            Ещё не раскрыли характеристику:
      
            {lobby.players
              .filter(
                (player) =>
                  !player.is_eliminated &&
                  player.revealed_fields.length <
                    Math.min(lobby.current_round, CHARACTER_FIELDS.length),
              )
              .map((player) => player.name)
              .join(', ')}
          </div>
            
          <button
            type="button"
            className="button button-secondary button-full"
            onClick={() => onStartVoting(true)}
            disabled={startingVoting}
          >
            Продолжить без всех раскрытий
          </button>
        </>
      )}

          <button
            type="button"
            className="button button-primary button-full"
            onClick={onStartVoting}
            disabled={!lobby.all_players_revealed || startingVoting}
          >
            {startingVoting
              ? 'Переходим к голосованию...'
              : 'Перейти к голосованию'}
          </button>
        </>
      ) : currentPlayerIsEliminated ? (
        <div className="lobby-waiting">
          Вы выбыли из игры. Вы можете наблюдать за действиями оставшимихся участников.
        </div>
      ) : (
        <>
          <section>
            <h2>Ваш персонаж</h2>

            {lobby.character_card ? (
              <>
                <h3>{lobby.character_card.label}</h3>
                <CharacterCardFields card={lobby.character_card} />
              </>
            ) : (
              <p className="muted">
                Карточка персонажа недоступна.
              </p>
            )}
          </section>

          <section>
            <h2>Выберите характеристику для раскрытия</h2>

            <p className="muted">
              В этом раунде можно раскрыть одну новую характеристику.
            </p>

            <dl className="card-values">
              {CHARACTER_FIELDS.map((field) => {
                const alreadyRevealed =
                  currentPlayerRevealedFields.some(
                    (item) => item.key === field.key,
                  )

                return (
                  <div className="card-value" key={field.key}>
                    <dt>{field.label}</dt>
                    <dd>
                      {alreadyRevealed ? (
                        'Раскрыто'
                      ) : (
                        <button
                          type="button"
                          className="button button-secondary button-small"
                          onClick={() => onRevealCategory(field.key)}
                          disabled={
                            hasRevealedThisRound ||
                            revealingCategory !== null
                          }
                        >
                          {revealingCategory === field.key
                            ? 'Раскрываем...'
                            : 'Раскрыть'}
                        </button>
                      )}
                    </dd>
                  </div>
                )
              })}
            </dl>

            {hasRevealedThisRound && (
              <p className="lobby-waiting">
                Вы уже раскрыли характеристику в этом раунде.
                Ожидайте остальных участников.
              </p>
            )}
          </section>
        </>
      )}

      <section>
        <h2>Открытые характеристики участников</h2>

        <div className="card-list">
          {lobby.players.map((player) => (
            <details className="character-card" key={player.name}>
              <summary>
                <span className="card-summary-title">
                  {player.name}
                </span>

                <span className="card-id">
                  {player.revealed_fields.length} раскрыто
                </span>
              </summary>

              <div className="card-details">
                {player.revealed_fields.length === 0 ? (
                  <p className="muted">
                    Пока ничего не раскрыто.
                  </p>
                ) : (
                  <dl className="card-values">
                    {player.revealed_fields.map((field) => (
                      <div className="card-value" key={field.key}>
                        <dt>{field.label}</dt>
                        <dd>{field.value}</dd>
                      </div>
                    ))}
                  </dl>
                )}
              </div>
            </details>
          ))}
        </div>
      </section>
    </GamePanel>
  )
}
