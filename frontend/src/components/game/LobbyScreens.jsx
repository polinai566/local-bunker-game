import {
  GamePanel,
  GamePhaseHeader,
  CharacterCardFields,
  ConnectionWarning,
  ActionError,
} from './GameShared.jsx'

export function LobbyScreen({
  lobby,
  onlinePlayersCount,
  currentPlayerOnline,
  canStartGame,
  startingGame,
  onStartGame,
  connectionError,
  gameActionError,
}) {
  return (
    <GamePanel>
      <GamePhaseHeader
        lobby={lobby}
        title={
          lobby.current_player_is_host
            ? 'Комната ведущего'
            : 'Комната ожидания'
        }
        subtitle={
          lobby.current_player_is_host
            ? 'Вы вошли как ведущий.'
            : `Вы вошли как ${lobby.current_player_name}.`
        }
      />

      {lobby.current_player_is_host && (
        <section>
          <h2>Описание апокалипсиса</h2>

          <div className="game-description">
            <p>{lobby.apocalypse_text}</p>
          </div>
        </section>
      )}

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
              <li className="lobby-player" key={player.name}>
                <div className="lobby-player-name">
                  <span>{player.name}</span>

                  {player.name === lobby.current_player_name && (
                    <span className="lobby-you">Вы</span>
                  )}
                </div>

                <span
                  className={`lobby-presence ${
                    player.is_online ? 'is-online' : ''
                  }`}
                >
                  {player.is_online ? 'В сети' : 'Не в сети'}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <ConnectionWarning message={connectionError} />

      {lobby.current_player_is_host ? (
        <>
          <div className="lobby-waiting">
            Игроки подключились: {lobby.joined_players_count} / {lobby.num_players}
            <br />
            Игроки в сети: {onlinePlayersCount} / {lobby.num_players}
            <br />
            Ведущий: {currentPlayerOnline ? 'В сети' : 'Не в сети'}
          </div>

          <ActionError message={gameActionError} />

          <button
            type="button"
            className="button button-primary button-full"
            onClick={onStartGame}
            disabled={!canStartGame}
          >
            {startingGame ? 'Начинаем игру...' : 'Начать игру'}
          </button>

          {!canStartGame && !startingGame && (
            <p className="field-hint">
              {connectionError
                ? 'Нет связи с сервером. Начало игры временно недоступно.'
                : lobby.joined_players_count !== lobby.num_players
                  ? 'Дождитесь подключения всех игроков.'
                  : onlinePlayersCount !== lobby.num_players
                    ? 'Все игроки должны находиться в сети.'
                    : !currentPlayerOnline
                      ? 'Ожидаем подтверждения присутствия ведущего.'
                      : 'Начать игру пока невозможно.'}
            </p>
          )}
        </>
      ) : (
        <div className="lobby-waiting">
          Ожидайте начала игры.
        </div>
      )}
    </GamePanel>
  )
}

export function ApocalypseScreen({
  lobby,
  connectionError,
  gameActionError,
  assigningCharacters,
  onAssignCharacters,
}) {
  return (
    <GamePanel>
      <GamePhaseHeader
        lobby={lobby}
        title="Апокалипсис"
        subtitle={
          lobby.current_player_is_host
            ? 'Вы вошли как ведущий.'
            : `Вы вошли как ${lobby.current_player_name}.`
        }
      />

      <section>
        <h2>Описание апокалипсиса</h2>

        <div className="game-description">
          <p>
            {lobby.apocalypse_text ||
              'Описание апокалипсиса пока недоступно.'}
          </p>
        </div>
      </section>

      <ConnectionWarning message={connectionError} />

      {lobby.current_player_is_host ? (
        <>
          <div className="lobby-waiting">
            Когда участники ознакомятся с апокалипсисом,
            распределите карточки персонажей.
          </div>

          <ActionError message={gameActionError} />

          <button
            type="button"
            className="button button-primary button-full"
            onClick={onAssignCharacters}
            disabled={assigningCharacters}
          >
            {assigningCharacters
              ? 'Распределяем карточки...'
              : 'Раздать карточки'}
          </button>
        </>
      ) : (
        <div className="lobby-waiting">
          Ознакомьтесь с описанием апокалипсиса.
          Ожидайте, пока ведущий распределит персонажей.
        </div>
      )}
    </GamePanel>
  )
}

export function CharacterIntroScreen({
  lobby,
  connectionError,
  gameActionError,
  startingReveal,
  onStartReveal,
}) {
  return (
    <GamePanel>
      <GamePhaseHeader
        lobby={lobby}
        title="Знакомство с персонажем"
        subtitle={
          lobby.current_player_is_host
            ? 'Вы вошли как ведущий.'
            : `Вы вошли как ${lobby.current_player_name}.`
        }
      />

      {lobby.current_player_is_host ? (
        <>
          <section>
            <h2>Карточки персонажей</h2>

            <div className="card-list">
              {(lobby.character_assignments || []).map(
                (assignment) => (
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
                    </div>
                  </details>
                ),
              )}
            </div>
          </section>
        </>
      ) : (
        <section>
          <h2>Ваш персонаж</h2>

          {lobby.character_card ? (
            <>
              <h3>{lobby.character_card.label}</h3>
              <CharacterCardFields card={lobby.character_card} />
            </>
          ) : (
            <p className="muted">
              Ваша карточка пока недоступна.
            </p>
          )}
        </section>
      )}

      <section>
        <h2>Персонажи участников</h2>

        <ul className="lobby-player-list">
          {lobby.players.map((player) => (
            <li className="lobby-player" key={player.name}>
              <div className="lobby-player-name">
                <span>{player.name}</span>

                {player.name === lobby.current_player_name && (
                  <span className="lobby-you">Вы</span>
                )}
              </div>

              <strong>
                {player.character_card_label || 'Не назначен'}
              </strong>
            </li>
          ))}
        </ul>
      </section>

      <ConnectionWarning message={connectionError} />

      {lobby.current_player_is_host ? (
        <>
          <div className="lobby-waiting">
            Участники могут ознакомиться со своими персонажами.
            Когда все будут готовы, начните первый раунд.
          </div>

          <ActionError message={gameActionError} />

          <button
            type="button"
            className="button button-primary button-full"
            onClick={onStartReveal}
            disabled={startingReveal}
          >
            {startingReveal
              ? 'Начинаем раскрытие...'
              : 'Начать раскрытие'}
          </button>
        </>
      ) : (
        <div className="lobby-waiting">
          Изучите свою карточку.
        </div>
      )}
    </GamePanel>
  )
}
