import { useEffect, useState } from 'react'
import { CHARACTER_FIELDS } from './constants/characterFields.js'
import { getErrorMessage } from './utils/getErrorMessage.js'

import {
  SessionRestoringScreen,
} from './components/game/GameShared.jsx'

import {
  LobbyScreen,
  ApocalypseScreen,
  CharacterIntroScreen,
} from './components/game/LobbyScreens.jsx'

import RevealScreen from './components/game/RevealScreen.jsx'
import VotingScreen from './components/game/VotingScreen.jsx'
import FinishedScreen from './components/game/FinishedScreen.jsx'
import JoinScreen from './components/game/JoinScreen.jsx'
import UnknownPhaseScreen from './components/game/UnknownPhaseScreen.jsx'
import ActionCardSummary from './components/game/ActionCardSummary.jsx'
import WorldCardVoteScreen from './components/game/WorldCardVoteScreen.jsx'

const PLAYER_SESSION_KEY = 'bunkerPlayerSession'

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
  const [submittingWorldCardVote, setSubmittingWorldCardVote] = useState(false)
  const [resolvingVoting, setResolvingVoting] = useState(false)
  const [revealingVotingResults, setRevealingVotingResults] = useState(false)
  const [startingRunoffVoting, setStartingRunoffVoting] = useState(false)
  const [tieBreakPlayerId, setTieBreakPlayerId] = useState('')

  const [skippingWorldCardVote, setSkippingWorldCardVote] = useState(false)
    const [updatingWorldCardKey, setUpdatingWorldCardKey] = useState(null)

  function returnToJoinScreen() {
    sessionStorage.removeItem(PLAYER_SESSION_KEY)

    setLobby(null)
    setGameCode('')
    setPlayerName('')
    setError('')
    setConnectionError('')
    setGameActionError('')
    setCurrentPlayerOnline(false)
  }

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

  const currentPlayerData = lobby?.players.find(
    (player) => player.name === lobby.current_player_name,
  )

  const currentPlayerRevealedFields =
    currentPlayerData?.revealed_fields ?? []

  const hasRevealedThisRound = Boolean(
    lobby && (
      lobby.current_round > CHARACTER_FIELDS.length ||
      currentPlayerData?.has_revealed_this_round
    )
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
    lobby?.voting_results_revealed &&
    highestVoteCount > 0 &&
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

        if (gameStateData.room_closed) {
          if (!cancelled) {
            returnToJoinScreen()
          }

          return
        }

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

    const isLobbyPhase = lobby.current_phase === 'lobby'
    let cancelled = false
    let requestInProgress = false


    async function syncGameState() {
      if (requestInProgress) {
        return
      }

      requestInProgress = true

      try {
        if (!gameIsFinished && isLobbyPhase) {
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

        if (gameStateData.room_closed) {
          if (!cancelled) {
            returnToJoinScreen()
          }

          return
        }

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
    payload = {},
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
          ...payload,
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

  function handleStartVoting(force = false) {
    return handleHostPhaseAction(
      '/api/games/start-voting',
      'Не удалось начать голосование',
      setStartingVoting,
      { force },
    )
  }

  function handleRevealVotingResults(force = false) {
    if (
      !lobby?.current_player_is_host ||
      revealingVotingResults
    ) {
      return
    }

    if (
      force &&
      !window.confirm(
        'Завершить голосование без голосов всех участников? Неотправленные голоса будут считаться воздержанием.',
      )
    ) {
      return
    }

    return handleHostPhaseAction(
      '/api/games/reveal-voting-results',
      'Не удалось объявить результаты голосования',
      setRevealingVotingResults,
      { force },
    )
  }

  async function handleStartRunoffVoting() {
    if (
      !lobby?.current_player_is_host ||
      !lobby.runoff_available ||
      startingRunoffVoting
    ) {
      return
    }

    setTieBreakPlayerId('')
    setSelectedVoteTargetId('')

    return handleHostPhaseAction(
      '/api/games/start-runoff-voting',
      'Не удалось запустить повторное голосование',
      setStartingRunoffVoting,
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

  async function handleResolveVoting(decision) {
    if (
      !lobby?.current_player_is_host ||
      !lobby.voting_results_revealed ||
      resolvingVoting
    ) {
      return
    }

    if (
      decision === 'eliminate' &&
      hasVoteTie &&
      !tieBreakPlayerId
    ) {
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
          decision,
          tie_break_player_id:
            decision === 'eliminate' && hasVoteTie
              ? Number(tieBreakPlayerId)
              : null,
        }),
      })

      if (!response.ok) {
        throw new Error(
          await getErrorMessage(
            response,
            'Не удалось обработать результат голосования',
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

  async function handleWorldCardVote(cardId) {
    if (
      !lobby?.world_card_proposal?.current_player_can_vote ||
      submittingWorldCardVote
    ) {
      return
    }

    setSubmittingWorldCardVote(true)
    setGameActionError('')

    try {
      const response = await fetch('/api/games/world-card-vote', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          code: lobby.code,
          name: lobby.current_player_name,
          card_id: cardId,
        }),
      })

      if (!response.ok) {
        throw new Error(
          await getErrorMessage(
            response,
            'Не удалось отправить голос за карту',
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
      setConnectionError('')
    } catch (err) {
      setGameActionError(err.message)
    } finally {
      setSubmittingWorldCard(false)
    }
  }

  async function handleSkipWorldCardVoting() {
    if (
      !lobby?.current_player_is_host ||
      !lobby.world_card_proposal ||
      skippingWorldCardVote
    ) {
      return
    }

    const confirmed = window.confirm(
      'Пропустить голосование выбывших? Ни событие, ни помещение из предложенных вариантов не будут открыты.',
    )

    if (!confirmed) {
      return
    }

    setSkippingWorldCardVote(true)
    setGameActionError('')

    try {
      const response = await fetch(
        '/api/games/skip-world-card-vote',
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            code: lobby.code,
            name: lobby.current_player_name,
          }),
        },
      )

      if (!response.ok) {
        throw new Error(
          await getErrorMessage(
            response,
            'Не удалось пропустить голосование за карту',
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
            'Голосование пропущено, но не удалось обновить состояние игры',
          ),
        )
      }

      setLobby(await stateResponse.json())
      setConnectionError('')
    } catch (err) {
      setGameActionError(err.message)
    } finally {
      setSkippingWorldCardVote(false)
    }
  }

  async function handleToggleWorldCardVisibility(card) {
    if (
      !lobby?.current_player_is_host ||
      !card ||
      updatingWorldCardKey !== null
    ) {
      return
    }

    const cardKey = `${card.card_type}-${card.id}`

    setUpdatingWorldCardKey(cardKey)
    setGameActionError('')

    try {
      const response = await fetch('/api/games/world-card-visibility', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          code: lobby.code,
          name: lobby.current_player_name,
          card_type: card.card_type,
          card_id: card.id,
          is_hidden: !card.is_hidden,
        }),
      })

      if (!response.ok) {
        throw new Error(
          await getErrorMessage(
            response,
            'Не удалось изменить видимость карты',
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
      setConnectionError('')
    } catch (err) {
      setGameActionError(err.message)
    } finally {
      setUpdatingWorldCardKey(null)
    }
  }

  async function handleActivateActionCard(payload) {
    if (!lobby || lobby.current_player_is_host) {
      return false
    }

    setGameActionError('')

    try {
      const response = await fetch('/api/action-cards/activate', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          code: lobby.code,
          name: lobby.current_player_name,
          ...payload,
        }),
      })

      if (!response.ok) {
        throw new Error(
          await getErrorMessage(
            response,
            'Не удалось использовать ActionCard',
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
            'Карта использована, но не удалось обновить состояние игры',
          ),
        )
      }

      setLobby(await stateResponse.json())
      setConnectionError('')

      return true
    } catch (err) {
      setGameActionError(err.message)
      return false
    }
  }

  async function handleLeaveFinishedGame() {
    if (
      !lobby?.current_player_is_host ||
      lobby.current_phase !== 'finished'
    ) {
      return
    }

    if (
      !window.confirm(
        'Закрыть комнату и выйти? Все участники будут возвращены на стартовый экран. Результаты партии сохранятся.',
      )
    ) {
      return
    }

    setGameActionError('')

    try {
      const response = await fetch('/api/games/close-room', {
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
          await getErrorMessage(
            response,
            'Не удалось закрыть игровую комнату',
          ),
        )
      }

      returnToJoinScreen()
    } catch (err) {
      setGameActionError(err.message)
    }
  }

  async function handleSubmit(event) {
    event.preventDefault()

    setError('')
    setLoading(true)

    // Новое подключение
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

      // Сохранение подключения сразу после успешного входа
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

  const actionCardSummary =
    lobby &&
    !lobby.world_card_proposal &&
    (lobby.current_player_is_host || !currentPlayerIsEliminated)
      ? (
        <ActionCardSummary
          cards={lobby.current_player_action_cards || []}
          isHost={lobby.current_player_is_host}
          reserveCount={lobby.action_card_reserve_count || 0}
          players={lobby.players}
          currentPlayerId={currentPlayerData?.id}
          currentPhase={lobby.current_phase}
          currentRound={lobby.current_round ?? 0}
          onActivate={handleActivateActionCard}
        />
      )
      : null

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
        <SessionRestoringScreen />
      ) : lobby?.world_card_proposal ? (
        <WorldCardVoteScreen
          lobby={lobby}
          currentPlayerIsEliminated={currentPlayerIsEliminated}
          connectionError={connectionError}
          gameActionError={gameActionError}
          submitting={submittingWorldCardVote}
          skipping={skippingWorldCardVote}
          onVote={handleWorldCardVote}
          onSkip={handleSkipWorldCardVoting}
          onToggleWorldCardVisibility={handleToggleWorldCardVisibility}
          updatingWorldCardKey={updatingWorldCardKey}
        />
      ) : lobby?.current_phase === 'lobby' ? (
        <LobbyScreen
          lobby={lobby}
          onlinePlayersCount={onlinePlayersCount}
          currentPlayerOnline={currentPlayerOnline}
          canStartGame={canStartGame}
          startingGame={startingGame}
          onStartGame={handleStartGame}
          connectionError={connectionError}
          gameActionError={gameActionError}
        />
      ) : lobby?.current_phase === 'apocalypse' ? (
        <ApocalypseScreen
          lobby={lobby}
          connectionError={connectionError}
          gameActionError={gameActionError}
          assigningCharacters={assigningCharacters}
          onAssignCharacters={handleAssignCharacters}
        />
      ) : lobby?.current_phase === 'character_intro' ? (
        <CharacterIntroScreen
          lobby={lobby}
          connectionError={connectionError}
          gameActionError={gameActionError}
          startingReveal={startingReveal}
          onStartReveal={handleStartReveal}
          actionCardSummary={actionCardSummary}
        />
      ) : lobby?.current_phase === 'reveal' ? (
        <RevealScreen
          lobby={lobby}
          currentPlayerIsEliminated={currentPlayerIsEliminated}
          connectionError={connectionError}
          gameActionError={gameActionError}
          currentPlayerRevealedFields={currentPlayerRevealedFields}
          hasRevealedThisRound={hasRevealedThisRound}
          revealingCategory={revealingCategory}
          startingVoting={startingVoting}
          onRevealCategory={handleRevealCategory}
          onStartVoting={handleStartVoting}
          actionCardSummary={actionCardSummary}
          onToggleWorldCardVisibility={handleToggleWorldCardVisibility}
          updatingWorldCardKey={updatingWorldCardKey}
        />
      ) : lobby?.current_phase === 'voting' ? (
        <VotingScreen
          lobby={lobby}
          connectionError={connectionError}
          gameActionError={gameActionError}
          activeVotingPlayers={activeVotingPlayers}
          currentPlayerIsEliminated={currentPlayerIsEliminated}
          voteResults={voteResults}
          highestVoteCount={highestVoteCount}
          hasVoteTie={hasVoteTie}
          leadingVoteCandidates={leadingVoteCandidates}
          startingRunoffVoting={startingRunoffVoting}
          onStartRunoffVoting={handleStartRunoffVoting}
          tieBreakPlayerId={tieBreakPlayerId}
          onTieBreakPlayerIdChange={setTieBreakPlayerId}
          resolvingVoting={resolvingVoting}
          revealingVotingResults={revealingVotingResults}
          onRevealVotingResults={handleRevealVotingResults}
          selectedVoteTargetId={selectedVoteTargetId}
          onSelectedVoteTargetIdChange={setSelectedVoteTargetId}
          submittingVote={submittingVote}
          onCastVote={handleCastVote}
          onResolveVoting={handleResolveVoting}
          actionCardSummary={actionCardSummary}
          onToggleWorldCardVisibility={handleToggleWorldCardVisibility}
          updatingWorldCardKey={updatingWorldCardKey}
        />
      ) : lobby?.current_phase === 'finished' || lobby?.status === 'finished' ? (
        <FinishedScreen
          lobby={lobby}
          onLeaveGame={handleLeaveFinishedGame}
          gameActionError={gameActionError}
          onToggleWorldCardVisibility={handleToggleWorldCardVisibility}
          updatingWorldCardKey={updatingWorldCardKey}
        />
      ) : lobby ? (
        <UnknownPhaseScreen
          lobby={lobby}
          connectionError={connectionError}
        />
      ) : (
        <JoinScreen
          gameCode={gameCode}
          playerName={playerName}
          loading={loading}
          error={error}
          onGameCodeChange={(value) => {
            setGameCode(value)
            setError('')
          }}
          onPlayerNameChange={(value) => {
            setPlayerName(value)
            setError('')
          }}
          onSubmit={handleSubmit}
        />
      )}
    </div>
  )
}

export default HomePage
