import { useEffect, useRef, useState } from 'react'

const EMPTY_GAME_FORM = {
  code: '',
  apocalypse_text: '',
  num_players: '',
  end_threshold: '',
  character_card_ids: [],
}

const STATUS_LABELS = {
  draft: 'Черновик',
  active: 'Активна',
  finished: 'Завершена',
}

const PHASE_LABELS = {
  lobby: 'Комната ожидания',
  apocalypse: 'Апокалипсис',
  character_intro: 'Ознакомление с персонажем',
  reveal: 'Раскрытие карточек',
  voting: 'Голосование',
  finished: 'Завершена',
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

function downloadJsonFile(filename, data) {
  const blob = new Blob(
    [JSON.stringify(data, null, 2)],
    { type: 'application/json;charset=utf-8' },
  )

  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')

  link.href = url
  link.download = filename

  document.body.appendChild(link)
  link.click()
  link.remove()

  window.setTimeout(() => URL.revokeObjectURL(url), 0)
}

function GamesSection({ token, cards, onSessionExpired }) {
  const [games, setGames] = useState([])
  const [loading, setLoading] = useState(true)

  const [gameForm, setGameForm] = useState(EMPTY_GAME_FORM)
  const [endings, setEndings] = useState([])
  const [saving, setSaving] = useState(false)

  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [processingId, setProcessingId] = useState(null)
  const [importingGame, setImportingGame] = useState(false)
  const gameImportInputRef = useRef(null)

  useEffect(() => {
    let cancelled = false

    async function loadGames() {
      try {
        const response = await fetch('/api/games', {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        })

        if (response.status === 401) {
          if (!cancelled) onSessionExpired()
          return
        }

        if (!response.ok) {
          throw new Error(
            await getErrorMessage(response, 'Не удалось загрузить игры'),
          )
        }

        const data = await response.json()

        if (!cancelled) {
          setGames(data)
        }
      } catch (err) {
        if (!cancelled) setError(err.message)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    loadGames()

    return () => {
      cancelled = true
    }
  }, [token, onSessionExpired])

  async function apiRequest(path, options = {}) {
    const response = await fetch(path, {
      ...options,
      headers: {
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...options.headers,
        Authorization: `Bearer ${token}`,
      },
    })

    if (response.status === 401) {
      onSessionExpired()
      return { sessionExpired: true }
    }

    if (!response.ok) {
      throw new Error(
        await getErrorMessage(response, 'Произошла ошибка'),
      )
    }

    if (response.status === 204) {
      return null
    }

    return response.json()
  }

  function handleGameFormChange(event) {
    const { name, value } = event.target

    setGameForm((previous) => ({
      ...previous,
      [name]: value,
    }))
  }

  function toggleGameCard(cardId, checked) {
    setGameForm((previous) => ({
      ...previous,
      character_card_ids: checked
        ? [...previous.character_card_ids, cardId]
        : previous.character_card_ids.filter((id) => id !== cardId),
    }))
  }

  function addEnding() {
    setEndings((previous) => [
      ...previous,
      {
        text: '',
        must_include_card_ids: [],
        must_exclude_card_ids: [],
      },
    ])
  }

  function updateEnding(index, field, value) {
    setEndings((previous) =>
      previous.map((ending, i) =>
        i === index ? { ...ending, [field]: value } : ending,
      ),
    )
  }

  function toggleEndingCard(index, field, cardId, checked) {
    const oppositeField =
      field === 'must_include_card_ids'
        ? 'must_exclude_card_ids'
        : 'must_include_card_ids'

    setEndings((previous) =>
      previous.map((ending, i) => {
        if (i !== index) return ending

        const currentIds = ending[field]

        return {
          ...ending,
          [field]: checked
            ? [...currentIds, cardId]
            : currentIds.filter((id) => id !== cardId),
          [oppositeField]: ending[oppositeField].filter(
            (id) => id !== cardId,
          ),
        }
      }),
    )
  }

  function removeEnding(index) {
    setEndings((previous) => previous.filter((_, i) => i !== index))
  }

  async function handleCreateGame(event) {
    event.preventDefault()

    setError('')
    setNotice('')

    const numPlayers = Number(gameForm.num_players)
    const endThreshold = Number(gameForm.end_threshold)

    if (gameForm.character_card_ids.length !== numPlayers) {
      setError(
        `Для ${numPlayers} игроков нужно выбрать ровно ${numPlayers} карточек.`,
      )
      return
    }

    if (endThreshold >= numPlayers) {
      setError('Порог завершения должен быть меньше количества игроков.')
      return
    }

    if (endings.length === 0) {
      setError('Добавьте хотя бы одну концовку.')
      return
    }

    setSaving(true)

    try {
      const payload = {
        code: gameForm.code.trim(),
        apocalypse_text: gameForm.apocalypse_text.trim(),
        num_players: numPlayers,
        end_threshold: endThreshold,
        character_card_ids: gameForm.character_card_ids,
        endings: endings.map((ending) => ({
          text: ending.text.trim(),
          must_include_card_ids: ending.must_include_card_ids,
          must_exclude_card_ids: ending.must_exclude_card_ids,
        })),
      }

      const createdGame = await apiRequest('/api/games', {
        method: 'POST',
        body: JSON.stringify(payload),
      })

      if (!createdGame || createdGame.sessionExpired) return

      setGames((previous) => [createdGame, ...previous])
      setGameForm({ ...EMPTY_GAME_FORM })
      setEndings([])
      setNotice(`Игра ${createdGame.code} успешно создана.`)
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  async function handleActivate(game) {
    setError('')
    setNotice('')
    setProcessingId(game.id)

    try {
      const updatedGame = await apiRequest(
        `/api/games/${game.id}/activate`,
        { method: 'POST' },
      )

      if (!updatedGame || updatedGame.sessionExpired) return

      setGames((previous) =>
        previous.map((item) =>
          item.id === game.id ? updatedGame : item,
        ),
      )
      setNotice(`Игра ${game.code} активирована.`)
    } catch (err) {
      setError(err.message)
    } finally {
      setProcessingId(null)
    }
  }

  async function handleFinish(game) {
    const confirmed = window.confirm(
      `Завершить игру ${game.code}?`,
    )

    if (!confirmed) return

    setError('')
    setNotice('')
    setProcessingId(game.id)

    try {
      const updatedGame = await apiRequest(
        `/api/games/${game.id}/finish`,
        { method: 'POST' },
      )

      if (!updatedGame || updatedGame.sessionExpired) return

      setGames((previous) =>
        previous.map((item) =>
          item.id === game.id ? updatedGame : item,
        ),
      )
      setNotice(`Игра ${game.code} завершена.`)
    } catch (err) {
      setError(err.message)
    } finally {
      setProcessingId(null)
    }
  }

  async function handleDuplicate(game) {
    const newCode = window.prompt(
      'Введите новый уникальный код для копии игры:',
      `${game.code}-COPY`,
    )

    if (newCode === null || !newCode.trim()) return

    setError('')
    setNotice('')
    setProcessingId(game.id)

    try {
      const newGame = await apiRequest(
        `/api/games/${game.id}/duplicate`,
        {
          method: 'POST',
          body: JSON.stringify({ code: newCode.trim() }),
        },
      )

      if (!newGame || newGame.sessionExpired) return

      setGames((previous) => [newGame, ...previous])
      setNotice(`Создана копия игры ${newGame.code}.`)
    } catch (err) {
      setError(err.message)
    } finally {
      setProcessingId(null)
    }
  }

  async function handleDelete(game) {
    const confirmed = window.confirm(
      `Удалить игру ${game.code} и все связанные с ней данные? Это действие нельзя отменить.`,
    )

    if (!confirmed) return

    setError('')
    setNotice('')
    setProcessingId(game.id)

    try {
      const result = await apiRequest(
        `/api/games/${game.id}`,
        { method: 'DELETE' },
      )

      if (result?.sessionExpired) return

      setGames((previous) =>
        previous.filter((item) => item.id !== game.id),
      )
      setNotice(`Игра ${game.code} удалена.`)
    } catch (err) {
      setError(err.message)
    } finally {
      setProcessingId(null)
    }
  }

  function handleExportGame(game) {
    const exportData = {
      format: 'local-bunker-game.game',
      version: 1,
      game: {
        source_code: game.code,
        apocalypse_text: game.apocalypse_text,
        num_players: game.num_players,
        end_threshold: game.end_threshold,
        character_card_ids: [...game.character_card_ids],
        endings: game.endings.map((ending) => ({
          text: ending.text,
          must_include_card_ids: [
            ...ending.must_include_card_ids,
          ],
          must_exclude_card_ids: [
            ...ending.must_exclude_card_ids,
          ],
        })),
      },
    }

    const safeCode = game.code.replace(/[^a-zA-Z0-9_-]/g, '_')

    downloadJsonFile(
      `bunker-game-${safeCode}.json`,
      exportData,
    )
  }

  async function handleImportGame(event) {
    const input = event.target
    const file = input.files?.[0]

    if (!file) return

    setImportingGame(true)
    setError('')
    setNotice('')

    try {
      let importData

      try {
        importData = JSON.parse(await file.text())
      } catch {
        throw new Error('Файл содержит некорректный JSON.')
      }

      if (
        importData?.format !== 'local-bunker-game.game' ||
        importData?.version !== 1 ||
        !importData.game ||
        typeof importData.game !== 'object' ||
        Array.isArray(importData.game)
      ) {
        throw new Error('Неверный формат файла игры.')
      }

      const importedGame = importData.game

      if (
        typeof importedGame.apocalypse_text !== 'string' ||
        !Number.isInteger(importedGame.num_players) ||
        importedGame.num_players <= 2 ||
        !Number.isInteger(importedGame.end_threshold) ||
        importedGame.end_threshold < 0 ||
        importedGame.end_threshold >= importedGame.num_players ||
        !Array.isArray(importedGame.character_card_ids) ||
        importedGame.character_card_ids.length !== importedGame.num_players ||
        !Array.isArray(importedGame.endings) ||
        importedGame.endings.length === 0
      ) {
        throw new Error('В файле некорректно заполнены настройки игры.')
      }

      const suggestedCode = (
        `${importedGame.source_code || 'GAME'}-COPY`
      ).slice(0, 20).toUpperCase()

      const newCode = window.prompt(
        'Введите новый уникальный код игры:',
        suggestedCode,
      )

      if (newCode === null) return

      if (!newCode.trim()) {
        throw new Error('Необходимо указать новый код игры.')
      }

      const payload = {
        code: newCode.trim().toUpperCase(),
        apocalypse_text: importedGame.apocalypse_text,
        num_players: importedGame.num_players,
        end_threshold: importedGame.end_threshold,
        character_card_ids: importedGame.character_card_ids,
        endings: importedGame.endings,
      }

      const createdGame = await apiRequest('/api/games', {
        method: 'POST',
        body: JSON.stringify(payload),
      })

      if (!createdGame || createdGame.sessionExpired) return

      setGames((previous) => [createdGame, ...previous])

      setNotice(
        `Игра ${createdGame.code} успешно импортирована.`,
      )
    } catch (err) {
      setError(err.message)
    } finally {
      input.value = ''
      setImportingGame(false)
    }
  }

  function getCardLabel(cardId) {
    const card = cards.find((item) => item.id === cardId)
    return card ? card.label : `Карточка ${cardId}`
  }

  return (
    <div className="games-layout">
      {(error || notice) && (
        <div
          className={`alert ${error ? 'alert-error' : 'alert-success'}`}
          role={error ? 'alert' : 'status'}
        >
          {error || notice}
        </div>
      )}

      <section className="panel game-create-panel">
        <div className="panel-heading">
          <h2>Создание игры</h2>
          <p className="muted">
            Задайте настройки новой игры и выберите карточки.
          </p>
        </div>

        <form onSubmit={handleCreateGame} className="game-form">
          <div className="game-form-grid">
            <div className="game-field">
              <label htmlFor="game-code">Код игры</label>
              <input
                id="game-code"
                name="code"
                value={gameForm.code}
                onChange={(event) =>
                  setGameForm((previous) => ({
                    ...previous,
                    code: event.target.value.toUpperCase(),
                  }))
                }
                maxLength={20}
                placeholder="Например, GAME-01"
                required
              />
            </div>

            <div className="game-field">
              <label htmlFor="num-players">Количество игроков</label>
              <input
                id="num-players"
                name="num_players"
                type="number"
                min="2"
                step="1"
                value={gameForm.num_players}
                onChange={handleGameFormChange}
                required
              />
            </div>

            <div className="game-field">
              <label htmlFor="end-threshold">
                Порог завершения
              </label>
              <input
                id="end-threshold"
                name="end_threshold"
                type="number"
                min="0"
                step="1"
                value={gameForm.end_threshold}
                onChange={handleGameFormChange}
                required
              />
            </div>
          </div>

          <div className="game-field">
            <label htmlFor="apocalypse-text">Сценарий апокалипсиса</label>
            <textarea
              id="apocalypse-text"
              name="apocalypse_text"
              value={gameForm.apocalypse_text}
              onChange={handleGameFormChange}
              rows={4}
              placeholder="Опишите обстоятельства апокалипсиса..."
              required
            />
          </div>

          <div className="game-field">
            <div className="game-section-label">
              <label>Карточки для игры</label>
              <span className="selection-count">
                Выбрано: {gameForm.character_card_ids.length}
                {gameForm.num_players
                  ? ` / ${gameForm.num_players}`
                  : ''}
              </span>
            </div>

            {cards.length === 0 ? (
              <p className="empty-message">
                Сначала добавьте карточки в библиотеку.
              </p>
            ) : (
              <div className="game-card-picker">
                {cards.map((card) => (
                  <label className="game-card-option" key={card.id}>
                    <input
                      type="checkbox"
                      checked={gameForm.character_card_ids.includes(card.id)}
                      disabled={
                        !gameForm.character_card_ids.includes(card.id) &&
                        Number(gameForm.num_players) > 0 &&
                        gameForm.character_card_ids.length >= Number(gameForm.num_players)
                      }
                      onChange={(event) =>
                        toggleGameCard(card.id, event.target.checked)
                      }
                    />
                    <span>{card.label}</span>
                    <span className="card-id">ID: {card.id}</span>
                  </label>
                ))}
              </div>
            )}

            <p className="field-hint">
              Необходимо выбрать ровно столько карточек, сколько игроков.
            </p>
          </div>

          <div className="game-endings">
            <div className="game-section-label">
              <div>
                <h3>Концовки</h3>
                <p className="muted">
                  Необязательные условия завершения игры.
                </p>
              </div>

              <button
                type="button"
                className="button button-secondary button-small"
                onClick={addEnding}
              >
                + Добавить концовку
              </button>
            </div>

            {endings.map((ending, index) => {
              const selectedCards = cards.filter((card) =>
                gameForm.character_card_ids.includes(card.id),
              )

              return (
                <div className="ending-editor" key={index}>
                  <div className="ending-heading">
                    <strong>Концовка {index + 1}</strong>
                    <button
                      type="button"
                      className="text-button text-button-danger"
                      onClick={() => removeEnding(index)}
                    >
                      Удалить
                    </button>
                  </div>

                  <div className="game-field">
                    <label htmlFor={`ending-text-${index}`}>
                      Текст концовки
                    </label>
                    <textarea
                      id={`ending-text-${index}`}
                      value={ending.text}
                      onChange={(event) =>
                        updateEnding(index, 'text', event.target.value)
                      }
                      rows={3}
                      placeholder="Текст, который увидят игроки..."
                      required
                    />
                  </div>

                  <div className="ending-conditions">
                    <div className="condition-group">
                      <strong>Должны выжить</strong>
                      {selectedCards.length === 0 ? (
                        <p className="field-hint">
                          Сначала выберите карточки игры.
                        </p>
                      ) : (
                        selectedCards.map((card) => (
                          <label className="condition-option" key={card.id}>
                            <input
                              type="checkbox"
                              checked={ending.must_include_card_ids.includes(
                                card.id,
                              )}
                              onChange={(event) =>
                                toggleEndingCard(
                                  index,
                                  'must_include_card_ids',
                                  card.id,
                                  event.target.checked,
                                )
                              }
                            />
                            {card.label}
                          </label>
                        ))
                      )}
                    </div>

                    <div className="condition-group">
                      <strong>Не должны выжить</strong>
                      {selectedCards.map((card) => (
                        <label className="condition-option" key={card.id}>
                          <input
                            type="checkbox"
                            checked={ending.must_exclude_card_ids.includes(
                              card.id,
                            )}
                            onChange={(event) =>
                              toggleEndingCard(
                                index,
                                'must_exclude_card_ids',
                                card.id,
                                event.target.checked,
                              )
                            }
                          />
                          {card.label}
                        </label>
                      ))}
                    </div>
                  </div>
                </div>
              )
            })}
          </div>

          <button
            type="submit"
            className="button button-primary button-full"
            disabled={
              saving ||
              cards.length === 0 ||
              gameForm.character_card_ids.length === 0
            }
          >
            {saving ? 'Создание...' : 'Создать игру'}
          </button>
        </form>
      </section>

      <section className="panel game-list-panel">
        <div className="panel-heading">
          <h2>Созданные игры</h2>
          <p className="muted">
            Управляйте играми и создавайте их копии для повторного проведения.
          </p>
        </div>

        <div className="game-transfer-actions">
          <button
            type="button"
            className="button button-secondary button-small"
            onClick={() => gameImportInputRef.current?.click()}
            disabled={importingGame}
          >
            {importingGame ? 'Импортирование...' : 'Загрузить JSON игры'}
          </button>

          <input
            ref={gameImportInputRef}
            type="file"
            accept=".json,application/json"
            hidden
            onChange={handleImportGame}
          />
        </div>

        {loading ? (
          <p className="empty-message">Загрузка игр...</p>
        ) : games.length === 0 ? (
          <div className="empty-state">
            <div className="empty-icon">▤</div>
            <h3>Пока нет созданных игр</h3>
          </div>
        ) : (
          <div className="game-list">
            {games.map((game) => (
              <article className="game-item" key={game.id}>
                <div className="game-item-heading">
                  <div>
                    <h3>{game.code}</h3>
                    <p className="game-meta">
                      {game.num_players} игроков ·{' '}
                      {game.character_card_ids.length} карточек
                    </p>
                  </div>

                  <span className={`status-badge status-${game.status}`}>
                    {STATUS_LABELS[game.status] || game.status}
                  </span>
                </div>

                <div className="game-item-info">
                  <span>Раунд: {game.current_round}</span>
                  <span>
                    Фаза: {PHASE_LABELS[game.current_phase] || game.current_phase}
                  </span>
                  <span>Концовок: {game.endings.length}</span>
                </div>

                <details className="game-details">
                  <summary>Настройки игры</summary>

                  <div className="game-description">
                    <strong>Апокалипсис</strong>
                    <p>{game.apocalypse_text}</p>

                    <strong>Выбранные карточки</strong>
                    <p>
                      {game.character_card_ids
                        .map(getCardLabel)
                        .join(', ')}
                    </p>

                    <strong>Порог завершения</strong>
                    <p>{game.end_threshold}</p>
                    <p className="field-hint">
                      Игра завершится, когда число оставшихся игроков станет не больше
                      этого значения. При значении 0 — когда останется один игрок.
                    </p>

                    {game.endings.length > 0 && (
                      <>
                        <strong>Концовки</strong>
                        {game.endings.map((ending, index) => (
                          <div className="game-ending-preview" key={index}>
                            <p>{index + 1}. {ending.text}</p>
                            <span>
                              Должны выжить:{' '}
                              {ending.must_include_card_ids.length
                                ? ending.must_include_card_ids.map(getCardLabel).join(', ')
                                : 'не задано'}
                            </span>
                            <span>
                              Не должны выжить:{' '}
                              {ending.must_exclude_card_ids.length
                                ? ending.must_exclude_card_ids.map(getCardLabel).join(', ')
                                : 'не задано'}
                            </span>
                          </div>
                        ))}
                      </>
                    )}
                  </div>
                </details>

                <div className="game-actions">
                  {game.status === 'draft' && (
                    <button
                      type="button"
                      className="button button-primary button-small"
                      disabled={processingId === game.id}
                      onClick={() => handleActivate(game)}
                    >
                      Активировать
                    </button>
                  )}

                  {game.status === 'active' && (
                    <button
                      type="button"
                      className="button button-secondary button-small"
                      disabled={processingId === game.id}
                      onClick={() => handleFinish(game)}
                    >
                      Завершить
                    </button>
                  )}

                  <button
                    type="button"
                    className="button button-secondary button-small"
                    onClick={() => handleExportGame(game)}
                    disabled={processingId === game.id}
                  >
                    Скачать JSON
                  </button>

                  <button
                    type="button"
                    className="button button-secondary button-small"
                    disabled={processingId === game.id}
                    onClick={() => handleDuplicate(game)}
                  >
                    Копировать
                  </button>

                  <button
                    type="button"
                    className="button button-danger button-small"
                    disabled={processingId === game.id}
                    onClick={() => handleDelete(game)}
                  >
                    Удалить
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}

export default GamesSection