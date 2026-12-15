
import { useEffect, useState } from 'react'

const PLAYER_SESSION_KEY = 'bunkerPlayerSession'

const CHARACTER_FIELDS = [
  { key: 'biology', label: 'Биология' },
  { key: 'profession', label: 'Профессия' },
  { key: 'physical_health', label: 'Физическое здоровье' },
  { key: 'mental_health', label: 'Психологическое здоровье' },
  { key: 'character', label: 'Характер' },
  { key: 'baggage', label: 'Багаж' },
  { key: 'hobby', label: 'Хобби' },
  { key: 'extra', label: 'Дополнительная информация' },
]

function CharacterCardFields({ card }) {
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

function ApocalypseDetails({ text }) {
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
  const [restoringSession, setRestoringSession] = useState(true)
  const [error, setError] = useState('')

  const [lobby, setLobby] = useState(null)
  const [connectionError, setConnectionError] = useState('')

  const [currentPlayerOnline, setCurrentPlayerOnline] = useState(false)
  const [startingGame, setStartingGame] = useState(false)
  const [gameActionError, setGameActionError] = useState('')

  const [assigningCharacters, setAssigningCharacters] = useState(false)
  const [startingReveal, setStartingReveal] = useState(false)

  const [revealingCategory, setRevealingCategory] = useState(null)
  const [startingVoting, setStartingVoting] = useState(false)

  const [selectedVoteTargetId, setSelectedVoteTargetId] = useState('')
  const [submittingVote, setSubmittingVote] = useState(false)
  const [resolvingVoting, setResolvingVoting] = useState(false)
  const [tieBreakPlayerId, setTieBreakPlayerId] = useState('')

  const onlinePlayersCount = lobby
    ? lobby.players.filter((player) => player.is_online).length
    : 0

  const allPlayersOnline = Boolean(
    lobby &&
    lobby.joined_players_count === lobby.num_players &&
    lobby.players.length === lobby.num_players &&
    onlinePlayersCount === lobby.num_players
  )

  const canStartGame = Boolean(
    lobby?.current_player_is_host &&
    allPlayersOnline &&
    currentPlayerOnline &&
    !connectionError &&
    !startingGame
  )

  const currentPlayerRevealedFields = lobby
    ? (
        lobby.players.find(
          (player) => player.name === lobby.current_player_name,
        )?.revealed_fields ?? []
      )
    : []

  const hasRevealedThisRound = Boolean(
    lobby &&
    currentPlayerRevealedFields.length >= lobby.current_round
  )

  const activeVotingPlayers = lobby
    ? lobby.players.filter((player) => !player.is_eliminated)
    : []

  const currentPlayerIsEliminated = Boolean(
    lobby?.players.find(
      (player) => player.name === lobby.current_player_name,
    )?.is_eliminated
  )

  const voteResults = lobby?.voting_results ?? []

  const highestVoteCount = voteResults.length
    ? Math.max(...voteResults.map((item) => item.vote_count))
    : 0

  const leadingVoteCandidates = voteResults.filter(
    (item) => item.vote_count === highestVoteCount,
  )

  const hasVoteTie = Boolean(
    lobby?.voting_complete &&
    leadingVoteCandidates.length > 1
  )

  // Восстанавливаем Lobby после перезагрузки страницы.
  useEffect(() => {
    let cancelled = false

    async function restoreSession() {
      const savedData = sessionStorage.getItem(PLAYER_SESSION_KEY)

      if (!savedData) {
        setRestoringSession(false)
        return
      }

      let savedSession

      try {
        savedSession = JSON.parse(savedData)
      } catch {
        sessionStorage.removeItem(PLAYER_SESSION_KEY)
        setRestoringSession(false)
        return
      }

      if (!savedSession?.gameCode || !savedSession?.playerName) {
        sessionStorage.removeItem(PLAYER_SESSION_KEY)
        setRestoringSession(false)
        return
      }

      setGameCode(savedSession.gameCode)
      setPlayerName(savedSession.playerName)

      try {
        const params = new URLSearchParams({
          code: savedSession.gameCode,
          player_name: savedSession.playerName,
        })

        const response = await fetch(
          `/api/games/state?${params.toString()}`,
        )

        if (!response.ok) {
          const message = await getErrorMessage(
            response,
            'Не удалось восстановить подключение',
          )

          if (response.status === 404 || response.status === 409) {
            sessionStorage.removeItem(PLAYER_SESSION_KEY)
          }

          throw new Error(message)
        }

        const gameStateData = await response.json()

        if (!cancelled) {
          setLobby(gameStateData)
        }
      } catch (err) {
        if (!cancelled) {
          setError(`Не удалось восстановить подключение:\n ${err.message}`)
        }
      } finally {
        if (!cancelled) {
          setRestoringSession(false)
        }
      }
    }

    restoreSession()

    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (!lobby?.code || !lobby?.current_player_name) {
      return
    }

    const currentGameCode = lobby.code
    const currentPlayerName = lobby.current_player_name

    const gameIsFinished =
      lobby.status === 'finished' ||
      lobby.current_phase === 'finished'

    let cancelled = false
    let requestInProgress = false


    async function syncGameState() {
      if (requestInProgress) {
        return
      }

      requestInProgress = true

      try {
        if (!gameIsFinished) {
          const heartbeatResponse = await fetch('/api/games/heartbeat', {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
            },
            body: JSON.stringify({
              code: currentGameCode,
              name: currentPlayerName,
            }),
          })

          if (
            !heartbeatResponse.ok &&
            heartbeatResponse.status !== 409
          ) {
            throw new Error(
              await getErrorMessage(
                heartbeatResponse,
                'Не удалось отправить heartbeat',
              ),
            )
          }

          if (!cancelled) {
            setCurrentPlayerOnline(heartbeatResponse.ok)
          }
        }

        const params = new URLSearchParams({
          code: currentGameCode,
          player_name: currentPlayerName,
        })

        const stateResponse = await fetch(
          `/api/games/state?${params.toString()}`,
        )

        if (!stateResponse.ok) {
          throw new Error(
            await getErrorMessage(
              stateResponse,
              'Не удалось обновить состояние игры',
            ),
          )
        }

        const gameStateData = await stateResponse.json()

        if (!cancelled) {
          setLobby(gameStateData)
          setConnectionError('')
        }
      } catch {
        if (!cancelled) {
          setCurrentPlayerOnline(false)
          setConnectionError(
            'Нет связи с сервером. Повторяем попытку подключения...',
          )
        }
      } finally {
        requestInProgress = false
      }
    }

    syncGameState()

    const intervalId = window.setInterval(syncGameState, 3000)

    return () => {
      cancelled = true
      window.clearInterval(intervalId)
    }
  }, [
    lobby?.code,
    lobby?.current_player_name,
    lobby?.status,
    lobby?.current_phase,
  ])


  async function handleStartGame() {
    if (!lobby?.current_player_is_host || startingGame) {
      return
    }

    setStartingGame(true)
    setGameActionError('')

    try {
      const startResponse = await fetch('/api/games/start', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          code: lobby.code,
          name: lobby.current_player_name,
        }),
      })

      if (!startResponse.ok) {
        throw new Error(
          await getErrorMessage(
            startResponse,
            'Не удалось начать игру',
          ),
        )
      }

      // Сразу получаем новое состояние после начала игры.
      const params = new URLSearchParams({
        code: lobby.code,
        player_name: lobby.current_player_name,
      })

      const stateResponse = await fetch(
        `/api/games/state?${params.toString()}`,
      )

      if (!stateResponse.ok) {
        throw new Error(
          await getErrorMessage(
            stateResponse,
            'Не удалось обновить состояние игры',
          ),
        )
      }

      const gameStateData = await stateResponse.json()

      setLobby(gameStateData)
      setConnectionError('')
    } catch (err) {
      setGameActionError(err.message)
    } finally {
      setStartingGame(false)
    }
  }


  async function handleHostPhaseAction(
    endpoint,
    fallback,
    setLoading,
  ) {
    if (!lobby?.current_player_is_host) {
      return
    }

    setLoading(true)
    setGameActionError('')

    try {
      const response = await fetch(endpoint, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          code: lobby.code,
          name: lobby.current_player_name,
        }),
      })

      if (!response.ok) {
        throw new Error(
          await getErrorMessage(response, fallback),
        )
      }

      const params = new URLSearchParams({
        code: lobby.code,
        player_name: lobby.current_player_name,
      })

      const stateResponse = await fetch(
        `/api/games/state?${params.toString()}`,
      )

      if (!stateResponse.ok) {
        throw new Error(
          await getErrorMessage(
            stateResponse,
            'Не удалось обновить состояние игры',
          ),
        )
      }

      const gameStateData = await stateResponse.json()

      setLobby(gameStateData)
      setConnectionError('')
    } catch (err) {
      setGameActionError(err.message)
    } finally {
      setLoading(false)
    }
  }


  function handleAssignCharacters() {
    return handleHostPhaseAction(
      '/api/games/assign-characters',
      'Не удалось распределить карточки',
      setAssigningCharacters,
    )
  }


  function handleStartReveal() {
    return handleHostPhaseAction(
      '/api/games/start-reveal',
      'Не удалось начать раскрытие карточек',
      setStartingReveal,
    )
  }

  async function handleRevealCategory(categoryKey) {
    if (
      !lobby ||
      lobby.current_player_is_host ||
      revealingCategory
    ) {
      return
    }

    setRevealingCategory(categoryKey)
    setGameActionError('')

    try {
      const response = await fetch('/api/games/reveal-category', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          code: lobby.code,
          name: lobby.current_player_name,
          category_key: categoryKey,
        }),
      })

      if (!response.ok) {
        throw new Error(
          await getErrorMessage(
            response,
            'Не удалось раскрыть характеристику',
          ),
        )
      }

      const params = new URLSearchParams({
        code: lobby.code,
        player_name: lobby.current_player_name,
      })

      const stateResponse = await fetch(
        `/api/games/state?${params.toString()}`,
      )

      if (!stateResponse.ok) {
        throw new Error(
          await getErrorMessage(
            stateResponse,
            'Не удалось обновить состояние игры',
          ),
        )
      }

      setLobby(await stateResponse.json())
    } catch (err) {
      setGameActionError(err.message)
    } finally {
      setRevealingCategory(null)
    }
  }

  function handleStartVoting() {
    return handleHostPhaseAction(
      '/api/games/start-voting',
      'Не удалось начать голосование',
      setStartingVoting,
    )
  }

  async function handleCastVote() {
    if (
      !lobby ||
      !selectedVoteTargetId ||
      submittingVote ||
      lobby.current_player_is_host ||
      lobby.current_player_has_voted
    ) {
      return
    }

    setSubmittingVote(true)
    setGameActionError('')

    try {
      const response = await fetch('/api/games/vote', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          code: lobby.code,
          name: lobby.current_player_name,
          target_player_id: Number(selectedVoteTargetId),
        }),
      })

      if (!response.ok) {
        throw new Error(
          await getErrorMessage(
            response,
            'Не удалось отправить голос',
          ),
        )
      }

      const params = new URLSearchParams({
        code: lobby.code,
        player_name: lobby.current_player_name,
      })

      const stateResponse = await fetch(
        `/api/games/state?${params.toString()}`,
      )

      if (!stateResponse.ok) {
        throw new Error(
          await getErrorMessage(
            stateResponse,
            'Голос принят, но не удалось обновить состояние игры',
          ),
        )
      }

      setLobby(await stateResponse.json())
      setSelectedVoteTargetId('')
    } catch (err) {
      setGameActionError(err.message)
    } finally {
      setSubmittingVote(false)
    }
  }

  async function handleResolveVoting() {
    if (
      !lobby?.current_player_is_host ||
      !lobby.voting_complete ||
      resolvingVoting
    ) {
      return
    }

    if (hasVoteTie && !tieBreakPlayerId) {
      setGameActionError(
        'При ничьей выберите одного из лидирующих игроков.',
      )
      return
    }

    setResolvingVoting(true)
    setGameActionError('')

    try {
      const response = await fetch('/api/games/resolve-voting', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          code: lobby.code,
          name: lobby.current_player_name,
          tie_break_player_id: hasVoteTie
            ? Number(tieBreakPlayerId)
            : null,
        }),
      })

      if (!response.ok) {
        throw new Error(
          await getErrorMessage(
            response,
            'Не удалось объявить результат голосования',
          ),
        )
      }

      const params = new URLSearchParams({
        code: lobby.code,
        player_name: lobby.current_player_name,
      })

      const stateResponse = await fetch(
        `/api/games/state?${params.toString()}`,
      )

      if (!stateResponse.ok) {
        throw new Error(
          await getErrorMessage(
            stateResponse,
            'Не удалось обновить состояние игры',
          ),
        )
      }

      setLobby(await stateResponse.json())
      setTieBreakPlayerId('')
      setSelectedVoteTargetId('')
    } catch (err) {
      setGameActionError(err.message)
    } finally {
      setResolvingVoting(false)
    }
  }

  async function handleSubmit(event) {
    event.preventDefault()

    setError('')
    setLoading(true)

    // Начинаем новое подключение.
    sessionStorage.removeItem(PLAYER_SESSION_KEY)

    try {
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

      // Сохраняем подключение сразу после успешного входа.
      sessionStorage.setItem(
        PLAYER_SESSION_KEY,
        JSON.stringify({
          gameCode: player.game_code,
          playerName: player.name,
        }),
      )

      const params = new URLSearchParams({
        code: player.game_code,
        player_name: player.name,
      })

      const stateResponse = await fetch(
        `/api/games/state?${params.toString()}`,
      )

      if (!stateResponse.ok) {
        const message = await getErrorMessage(
          stateResponse,
          'Не удалось загрузить состояние игры',
        )

        if (
          stateResponse.status === 404 ||
          stateResponse.status === 409
        ) {
          sessionStorage.removeItem(PLAYER_SESSION_KEY)
        }

        throw new Error(message)
      }

      const gameStateData = await stateResponse.json()

      setLobby(gameStateData)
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

      {restoringSession ? (
        <main className="login-layout">
          <p className="loading-message">
            Восстановление подключения...
          </p>
        </main>
      ) : lobby?.current_phase === 'lobby' ? (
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
                    <li
                      className="lobby-player"
                      key={player.name}
                    >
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

            {connectionError && (
              <p className="lobby-connection-warning" role="status">
                {connectionError}
              </p>
            )}

            {lobby.current_player_is_host ? (
              <>
                <div className="lobby-waiting">
                  Игроки подключились: {lobby.joined_players_count} / {lobby.num_players}
                  <br />
                  Игроки в сети: {onlinePlayersCount} / {lobby.num_players}
                  <br />
                  Ведущий: {currentPlayerOnline ? 'В сети' : 'Не в сети'}
                </div>

                {gameActionError && (
                  <div className="alert alert-error" role="alert">
                    {gameActionError}
                  </div>
                )}

                <button
                  type="button"
                  className="button button-primary button-full"
                  onClick={handleStartGame}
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
                        : !allPlayersOnline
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
          </section>
        </main>
      ) : lobby?.current_phase === 'apocalypse' ? (
        <main className="lobby-layout">
          <section className="panel lobby-panel">
            <div className="lobby-heading">
              <div>
                <p className="eyebrow">ИГРОВАЯ КОМНАТА</p>

                <h1>Апокалипсис</h1>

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

            <section>
              <h2>Описание апокалипсиса</h2>

              <div className="game-description">
                <p>
                  {lobby.apocalypse_text ||
                    'Описание апокалипсиса пока недоступно.'}
                </p>
              </div>
            </section>

            {connectionError && (
              <p className="lobby-connection-warning" role="status">
                {connectionError}
              </p>
            )}

            {lobby.current_player_is_host ? (
              <>
                <div className="lobby-waiting">
                  Когда участники ознакомятся с апокалипсисом,
                  распределите карточки персонажей.
                </div>

                {gameActionError && (
                  <div className="alert alert-error" role="alert">
                    {gameActionError}
                  </div>
                )}

                <button
                  type="button"
                  className="button button-primary button-full"
                  onClick={handleAssignCharacters}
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
          </section>
        </main>
      ) : lobby?.current_phase === 'character_intro' ? (
        <main className="lobby-layout">
          <section className="panel lobby-panel">
            <div className="lobby-heading">
              <div>
                <p className="eyebrow">ИГРОВАЯ КОМНАТА</p>

                <h1>Знакомство с персонажем</h1>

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

            <ApocalypseDetails text={lobby.apocalypse_text} />

            {lobby.current_player_is_host ? (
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
            ) : (
              <section>
                <h2>Ваш персонаж</h2>

                {lobby.character_card ? (
                  <>
                    <h3>
                      {lobby.character_card.label}
                    </h3>

                    <CharacterCardFields
                      card={lobby.character_card}
                    />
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
                  <li
                    className="lobby-player"
                    key={player.name}
                  >
                    <div className="lobby-player-name">
                      <span>{player.name}</span>

                      {player.name === lobby.current_player_name && (
                        <span className="lobby-you">
                          Вы
                        </span>
                      )}
                    </div>

                    <strong>
                      {player.character_card_label || 'Не назначен'}
                    </strong>
                  </li>
                ))}
              </ul>
            </section>

            {connectionError && (
              <p
                className="lobby-connection-warning"
                role="status"
              >
                {connectionError}
              </p>
            )}

            {lobby.current_player_is_host ? (
              <>
                <div className="lobby-waiting">
                  Участники могут ознакомиться со своими персонажами.
                  Когда все будут готовы, начните первый раунд.
                </div>

                {gameActionError && (
                  <div className="alert alert-error" role="alert">
                    {gameActionError}
                  </div>
                )}

                <button
                  type="button"
                  className="button button-primary button-full"
                  onClick={handleStartReveal}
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
          </section>
        </main>
      ) : lobby?.current_phase === 'reveal' ? (
        <main className="lobby-layout">
          <section className="panel lobby-panel">
            <div className="lobby-heading">
              <div>
                <p className="eyebrow">ИГРОВАЯ КОМНАТА</p>
                <h1>Раскрытие карточек</h1>
                <p className="muted">
                  Раунд {lobby.current_round}
                </p>
              </div>

              <div className="lobby-code">
                <span>Код игры</span>
                <strong>{lobby.code}</strong>
              </div>
            </div>

            <ApocalypseDetails text={lobby.apocalypse_text} />

            {lobby.last_eliminated_player_name && (
              <div className="lobby-waiting">
                В прошлом раунде из бункера выбыл(а):{' '}
                {lobby.last_eliminated_player_name}.
              </div>
            )}

            {connectionError && (
              <p className="lobby-connection-warning" role="status">
                {connectionError}
              </p>
            )}

            {gameActionError && (
              <div className="alert alert-error" role="alert">
                {gameActionError}
              </div>
            )}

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
                  
                <div className="lobby-waiting">
                  {lobby.all_players_revealed
                    ? 'Все игроки раскрыли характеристику. Можно начинать голосование.'
                    : `Ожидаем: ${lobby.players
                        .filter(
                          (player) =>
                            player.revealed_fields.length < lobby.current_round,
                        )
                        .map((player) => player.name)
                        .join(', ')}`}
                </div>
                      
                <button
                  type="button"
                  className="button button-primary button-full"
                  onClick={handleStartVoting}
                  disabled={!lobby.all_players_revealed || startingVoting}
                >
                  {startingVoting
                    ? 'Переходим к голосованию...'
                    : 'Перейти к голосованию'}
                </button>
              </>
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
                              'Уже раскрыто'
                            ) : (
                              <button
                                type="button"
                                className="button button-secondary button-small"
                                onClick={() =>
                                  handleRevealCategory(field.key)
                                }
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
                  <details
                    className="character-card"
                    key={player.name}
                  >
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
          </section>
        </main>
      ) : lobby?.current_phase === 'voting' ? (
        <main className="lobby-layout">
          <section className="panel lobby-panel">
            <div className="lobby-heading">
              <div>
                <p className="eyebrow">ИГРОВАЯ КОМНАТА</p>
                <h1>Голосование</h1>
                <p className="muted">
                  Раунд {lobby.current_round}
                </p>
              </div>

              <div className="lobby-code">
                <span>Код игры</span>
                <strong>{lobby.code}</strong>
              </div>
            </div>

            <ApocalypseDetails text={lobby.apocalypse_text} />

            {connectionError && (
              <p className="lobby-connection-warning" role="status">
                {connectionError}
              </p>
            )}

            {gameActionError && (
              <div className="alert alert-error" role="alert">
                {gameActionError}
              </div>
            )}

            <div className="voting-progress">
              <span>Получено голосов</span>
              <strong>
                {lobby.votes_submitted} из {lobby.votes_required}
              </strong>
            </div>
          
            {lobby.current_player_is_host ? (
              <>
                <section>
                  <h2>Участники голосования</h2>
                  <p className="muted">
                    Ведущий не голосует. Голоса участников скрыты до
                    завершения голосования.
                  </p>
                </section>
            
                {!lobby.voting_complete ? (
                  <div className="lobby-waiting">
                    Ожидаем голоса всех активных игроков.
                    Промежуточные результаты не показываются.
                  </div>
                ) : (
                  <section>
                    <h2>Результаты голосования</h2>
                
                    <ul className="vote-results-list">
                      {voteResults.map((result) => (
                        <li
                          className={`vote-result-row ${
                            result.vote_count === highestVoteCount
                              ? 'is-leading'
                              : ''
                          }`}
                          key={result.player_id}
                        >
                          <span>{result.player_name}</span>
                          <strong>
                            {result.vote_count}{' '}
                            {result.vote_count === 1 ? 'голос' : 'голосов'}
                          </strong>
                        </li>
                      ))}
                    </ul>
                    
                    {hasVoteTie && (
                      <div className="vote-select-group">
                        <label htmlFor="tie-break-player">
                          Ничья. Кого исключить?
                        </label>
                    
                        <select
                          id="tie-break-player"
                          className="voting-select"
                          value={tieBreakPlayerId}
                          onChange={(event) =>
                            setTieBreakPlayerId(event.target.value)
                          }
                        >
                          <option value="">
                            Выберите игрока
                          </option>
                        
                          {leadingVoteCandidates.map((candidate) => (
                            <option
                              key={candidate.player_id}
                              value={candidate.player_id}
                            >
                              {candidate.player_name}
                            </option>
                          ))}
                        </select>
                        
                        <p className="field-hint">
                          Выберите одного из участников с наибольшим
                          количеством голосов.
                        </p>
                      </div>
                    )}

                    <button
                      type="button"
                      className="button button-primary button-full"
                      onClick={handleResolveVoting}
                      disabled={
                        resolvingVoting ||
                        (hasVoteTie && !tieBreakPlayerId)
                      }
                    >
                      {resolvingVoting
                        ? 'Объявляем результат...'
                        : 'Объявить результат'}
                    </button>
                  </section>
                )}
              </>
            ) : (
              <>
                {currentPlayerIsEliminated ? (
                  <div className="lobby-waiting">
                    Вы уже выбыли и больше не участвуете в голосовании.
                  </div>
                ) : lobby.current_player_has_voted ? (
                  <div className="lobby-waiting">
                    Ваш голос принят. Изменить его нельзя.
                    Ожидайте остальных участников.
                  </div>
                ) : (
                  <section>
                    <h2>Кого исключить из бункера?</h2>
                
                    <p className="muted">
                      Выберите одного участника. После отправки
                      изменить голос будет нельзя.
                    </p>
                
                    <div className="voting-target-grid">
                      {activeVotingPlayers
                        .filter(
                          (player) =>
                            player.name !== lobby.current_player_name,
                        )
                        .map((player) => (
                          <label
                            className={`voting-target-option ${
                              selectedVoteTargetId === String(player.id)
                                ? 'is-selected'
                                : ''
                            }`}
                            key={player.id}
                          >
                            <input
                              type="radio"
                              name="vote-target"
                              value={player.id}
                              checked={
                                selectedVoteTargetId === String(player.id)
                              }
                              onChange={(event) =>
                                setSelectedVoteTargetId(event.target.value)
                              }
                            />

                            <div className="voting-target-content">
                              <strong className="voting-target-name">
                                {player.name}
                              </strong>
                            
                              {player.character_card_label && (
                                <p className="muted">
                                  {player.character_card_label}
                                </p>
                              )}

                              {player.revealed_fields.length > 0 ? (
                                <div className="voting-target-details">
                                  {player.revealed_fields.map((field) => (
                                    <p key={field.key}>
                                      <strong>{field.label}:</strong>{' '}
                                      {field.value}
                                    </p>
                                  ))}
                                </div>
                              ) : (
                                <p className="muted">
                                  Пока нет раскрытых характеристик.
                                </p>
                              )}
                            </div>
                          </label>
                        ))}
                    </div>
                      
                    <button
                      type="button"
                      className="button button-primary button-full"
                      onClick={handleCastVote}
                      disabled={!selectedVoteTargetId || submittingVote}
                    >
                      {submittingVote
                        ? 'Отправляем голос...'
                        : 'Подтвердить голос'}
                    </button>
                  </section>
                )}

                {lobby.voting_complete && (
                  <section>
                    <h2>Результаты голосования</h2>
                
                    <ul className="vote-results-list">
                      {voteResults.map((result) => (
                        <li
                          className={`vote-result-row ${
                            result.vote_count === highestVoteCount
                              ? 'is-leading'
                              : ''
                          }`}
                          key={result.player_id}
                        >
                          <span>{result.player_name}</span>
                          <strong>
                            {result.vote_count}{' '}
                            {result.vote_count === 1 ? 'голос' : 'голосов'}
                          </strong>
                        </li>
                      ))}
                    </ul>
                    
                    <p className="field-hint">
                      Все голоса приняты. Ведущий объявит итог голосования.
                    </p>
                  </section>
                )}
              </>
            )}

            {lobby.players.some((player) => player.is_eliminated) && (
              <section>
                <h2>Уже выбыли</h2>
            
                <ul className="lobby-player-list">
                  {lobby.players
                    .filter((player) => player.is_eliminated)
                    .map((player) => (
                      <li className="lobby-player is-eliminated" key={player.id}>
                        <span>{player.name}</span>
                        <span className="card-id">
                          Раунд {player.eliminated_round}
                        </span>
                      </li>
                    ))}
                </ul>
              </section>
            )}
          </section>
        </main>
      ) : (
        lobby?.current_phase === 'finished' ||
        lobby?.status === 'finished'
      ) ? (
        <main className="lobby-layout">
          <section className="panel lobby-panel">
            <div>
              <p className="eyebrow">ИГРОВАЯ КОМНАТА</p>
              <h1>Игра завершена</h1>
              <p className="muted">
                Код игры: {lobby.code}
              </p>
            </div>
      
            <ApocalypseDetails text={lobby.apocalypse_text} />
      
            <section>
              <h2>Итог игры</h2>
      
              <div className="game-ending-text">
                {lobby.ending_text ||
                  'Игра была завершена без заданного текста концовки.'}
              </div>
            </section>
                
            <section>
              <h2>Остались в бункере</h2>
                
              <ul className="lobby-player-list">
                {lobby.players
                  .filter((player) => !player.is_eliminated)
                  .map((player) => (
                    <li className="lobby-player" key={player.id}>
                      <span>{player.name}</span>
                      <strong>
                        {player.character_card_label || 'Персонаж'}
                      </strong>
                    </li>
                  ))}
              </ul>
            </section>
                
            <section>
              <h2>Выбыли</h2>
                
              {lobby.players.some((player) => player.is_eliminated) ? (
                <ul className="lobby-player-list">
                  {lobby.players
                    .filter((player) => player.is_eliminated)
                    .map((player) => (
                      <li className="lobby-player is-eliminated" key={player.id}>
                        <span>{player.name}</span>
                        <span className="card-id">
                          Раунд {player.eliminated_round}
                        </span>
                      </li>
                    ))}
                </ul>
              ) : (
                <p className="muted">Никто не выбыл.</p>
              )}
            </section>
          </section>
        </main>
      ) : lobby ? (
        <main className="lobby-layout">
          <section className="panel lobby-panel">
            <p className="eyebrow">ИГРОВАЯ КОМНАТА</p>

            <h1>
              {lobby.current_phase === 'finished'
                ? 'Игра завершена'
                : 'Игра продолжается'}
            </h1>

            <p className="muted">
              Код игры: {lobby.code}
            </p>

            <p className="muted">
              Текущий раунд: {lobby.current_round}
            </p>

            <ApocalypseDetails text={lobby.apocalypse_text} />

            <p className="lobby-waiting">
              Экран этой фазы пока не реализован.
            </p>

            {connectionError && (
              <p className="lobby-connection-warning" role="status">
                {connectionError}
              </p>
            )}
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
