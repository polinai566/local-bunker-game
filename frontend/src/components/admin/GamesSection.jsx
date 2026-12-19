import { useEffect, useRef, useState } from 'react'
import { downloadJsonFile } from '../../utils/downloadJsonFile.js'
import { getErrorMessage } from '../../utils/getErrorMessage.js'

import {
  ACTION_CARD_CATEGORIES,
  ACTION_CARD_TYPE_OPTIONS,
} from '../../constants/actionCardFields.js'

import EndingConditionEditor from './EndingConditionEditor.jsx'

function WorldCardDeckEditor({
  deckId,
  title,
  description,
  templates,
  selectedCards,
  selectedTemplateId,
  onSelectionChange,
  onAdd,
  onRemove,
  loading,
}) {
  const selectedTemplateIds = new Set(
    selectedCards
      .map((card) => card.source_template_id)
      .filter((id) => id !== null && id !== undefined),
  )

  const availableTemplates = templates.filter(
    (template) => !selectedTemplateIds.has(template.id),
  )

  return (
    <section className="game-world-deck">
      <div className="game-section-label">
        <div>
          <h3>{title}</h3>
          <p className="muted">{description}</p>
        </div>

        <span className="selection-count">
          Выбрано: {selectedCards.length}
        </span>
      </div>

      {loading ? (
        <p className="empty-message">
          Загрузка библиотеки...
        </p>
      ) : templates.length === 0 ? (
        <p className="empty-message">
          Библиотека пуста. Сначала добавьте шаблоны в разделе
          «События и помещения».
        </p>
      ) : (
        <div className="game-field action-template-picker">
          <label htmlFor={`${deckId}-template-picker`}>
            Добавить карту из библиотеки
          </label>

          <select
            id={`${deckId}-template-picker`}
            value={selectedTemplateId}
            onChange={(event) =>
              onSelectionChange(event.target.value)
            }
          >
            <option value="">Выберите шаблон</option>

            {availableTemplates.map((template) => (
              <option key={template.id} value={template.id}>
                {template.title} · ID: {template.id}
              </option>
            ))}
          </select>

          <button
            type="button"
            className="button button-secondary button-small"
            onClick={onAdd}
            disabled={
              !selectedTemplateId ||
              availableTemplates.length === 0
            }
          >
            + Добавить карту
          </button>

          {availableTemplates.length === 0 && (
            <p className="field-hint">
              Все доступные шаблоны уже добавлены.
            </p>
          )}
        </div>
      )}

      {selectedCards.length === 0 ? (
        <p className="empty-message">
          В этой колоде пока нет карт.
        </p>
      ) : (
        <div className="game-world-card-list">
          {selectedCards.map((card, index) => (
            <article
              className="game-world-card-item"
              key={
                card.source_template_id ??
                `custom-${index}`
              }
            >
              <div className="game-world-card-heading">
                <div>
                  <strong>{card.title}</strong>

                  <p className="game-action-card-meta">
                    {card.source_template_id
                      ? `Шаблон ID: ${card.source_template_id}`
                      : 'Карта из импортированной конфигурации'}
                  </p>
                </div>

                <button
                  type="button"
                  className="text-button text-button-danger"
                  onClick={() => onRemove(index)}
                >
                  Удалить из колоды
                </button>
              </div>

              <p className="game-action-card-description">
                {card.description}
              </p>
            </article>
          ))}
        </div>
      )}
    </section>
  )
}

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

  const [actionCards, setActionCards] = useState([])
  const [actionCardTemplates, setActionCardTemplates] = useState([])
  const [actionCardTemplatesLoading, setActionCardTemplatesLoading] = useState(true)
  const [templateToAdd, setTemplateToAdd] = useState('')
  const [editingGameId, setEditingGameId] = useState(null)

  const [eventCardTemplates, setEventCardTemplates] = useState([])
  const [roomCardTemplates, setRoomCardTemplates] = useState([])
  const [worldCardTemplatesLoading, setWorldCardTemplatesLoading] = useState(true)

  const [eventCards, setEventCards] = useState([])
  const [roomCards, setRoomCards] = useState([])

  const [eventTemplateToAdd, setEventTemplateToAdd] = useState('')
  const [roomTemplateToAdd, setRoomTemplateToAdd] = useState('')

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

  useEffect(() => {
    let cancelled = false

    async function loadActionCardTemplates() {
      try {
        const response = await fetch(
          '/api/action-card-templates',
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          },
        )

        if (response.status === 401) {
          if (!cancelled) onSessionExpired()
          return
        }

        if (!response.ok) {
          throw new Error(
            await getErrorMessage(
              response,
              'Не удалось загрузить шаблоны ActionCards.',
            ),
          )
        }

        const data = await response.json()

        if (!cancelled) {
          setActionCardTemplates(data)
        }
      } catch (err) {
        if (!cancelled) setError(err.message)
      } finally {
        if (!cancelled) {
          setActionCardTemplatesLoading(false)
        }
      }
    }

    loadActionCardTemplates()

    return () => {
      cancelled = true
    }
  }, [token, onSessionExpired])

  useEffect(() => {
    let cancelled = false

    async function loadWorldCardTemplates() {
      setWorldCardTemplatesLoading(true)

      try {
        const [eventResponse, roomResponse] = await Promise.all([
          fetch('/api/event-card-templates', {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          }),
          fetch('/api/room-card-templates', {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          }),
        ])

        if (
          eventResponse.status === 401 ||
          roomResponse.status === 401
        ) {
          if (!cancelled) onSessionExpired()
          return
        }

        if (!eventResponse.ok) {
          throw new Error(
            await getErrorMessage(
              eventResponse,
              'Не удалось загрузить шаблоны событий.',
            ),
          )
        }

        if (!roomResponse.ok) {
          throw new Error(
            await getErrorMessage(
              roomResponse,
              'Не удалось загрузить шаблоны помещений.',
            ),
          )
        }

        const [events, rooms] = await Promise.all([
          eventResponse.json(),
          roomResponse.json(),
        ])

        if (!cancelled) {
          setEventCardTemplates(events)
          setRoomCardTemplates(rooms)
        }
      } catch (err) {
        if (!cancelled) setError(err.message)
      } finally {
        if (!cancelled) {
          setWorldCardTemplatesLoading(false)
        }
      }
    }

    loadWorldCardTemplates()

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

    if (checked) {
      setActionCards((previous) =>
        previous.map((card) => ({
          ...card,
          replacement_card_ids: card.replacement_card_ids.filter(
            (id) => id !== cardId,
          ),
        })),
      )
    }
  }

  function isTemplateAlreadySelected(template) {
    return actionCards.some(
      (card) =>
        card.effect_type === template.effect_type &&
        (card.category_key || null) ===
          (template.category_key || null),
    )
  }

  function addActionCardFromTemplate() {
    const template = actionCardTemplates.find(
      (item) => item.id === Number(templateToAdd),
    )

    if (!template) return

    if (isTemplateAlreadySelected(template)) {
      setError(
        'Этот вариант ActionCard уже добавлен в колоду.',
      )
      return
    }

    setActionCards((previous) => [
      ...previous,
      {
        template_id: template.id,

        title: template.title,
        description: template.description,
        effect_type: template.effect_type,
        category_key: template.category_key || '',

        max_copies: 1,
        require_same_visibility: false,
        replacement_card_ids: [],
      },
    ])

    setTemplateToAdd('')
    setError('')
  }

  function addEventCardFromTemplate() {
    const template = eventCardTemplates.find(
      (item) => item.id === Number(eventTemplateToAdd),
    )

    if (!template) return

    if (
      eventCards.some(
        (card) => card.source_template_id === template.id,
      )
    ) {
      setError('Это событие уже добавлено в колоду.')
      return
    }

    setEventCards((previous) => [
      ...previous,
      {
        source_template_id: template.id,
        title: template.title,
        description: template.description,
      },
    ])

    setEventTemplateToAdd('')
    setError('')
  }

  function addRoomCardFromTemplate() {
    const template = roomCardTemplates.find(
      (item) => item.id === Number(roomTemplateToAdd),
    )

    if (!template) return

    if (
      roomCards.some(
        (card) => card.source_template_id === template.id,
      )
    ) {
      setError('Это помещение уже добавлено в колоду.')
      return
    }

    setRoomCards((previous) => [
      ...previous,
      {
        source_template_id: template.id,
        title: template.title,
        description: template.description,
      },
    ])

    setRoomTemplateToAdd('')
    setError('')
  }

  function removeEventCard(index) {
    setEventCards((previous) =>
      previous.filter((_, i) => i !== index),
    )
  }

  function removeRoomCard(index) {
    setRoomCards((previous) =>
      previous.filter((_, i) => i !== index),
    )
  }

  function updateActionCard(index, updates) {
    setActionCards((previous) =>
      previous.map((card, i) =>
        i === index ? { ...card, ...updates } : card,
      ),
    )
  }

  function toggleReplacementCard(index, cardId, checked) {
    setActionCards((previous) =>
      previous.map((card, i) => {
        if (i !== index) return card

        return {
          ...card,
          replacement_card_ids: checked
            ? [...card.replacement_card_ids, cardId]
            : card.replacement_card_ids.filter(
                (id) => id !== cardId,
              ),
        }
      }),
    )
  }

  function addEnding() {
    setEndings((previous) => [
      ...previous,
      {
        text: '',
        must_include_card_ids: [],
        must_exclude_card_ids: [],
        condition: null,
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

  function resetGameForm() {
    setGameForm({
      ...EMPTY_GAME_FORM,
      character_card_ids: [],
    })

    setEndings([])
    setActionCards([])

    // Сбрасываем обе дополнительные колоды.
    setEventCards([])
    setRoomCards([])

    // Сбрасываем выбранные шаблоны.
    setEventTemplateToAdd('')
    setRoomTemplateToAdd('')
    setTemplateToAdd('')

    setEditingGameId(null)
  }

  function cancelEditingGame() {
    resetGameForm()
    setError('')
    setNotice('')
    setEventCards([])
    setRoomCards([])
    setEventTemplateToAdd('')
    setRoomTemplateToAdd('')
  }

  function startEditingGame(game) {
    if (game.status !== 'draft') return

    setEditingGameId(game.id)

    setGameForm({
      code: game.code,
      apocalypse_text: game.apocalypse_text,
      num_players: String(game.num_players),
      end_threshold: String(game.end_threshold),
      character_card_ids: [...game.character_card_ids],
    })

    setEndings(
      (game.endings || []).map((ending) => ({
        text: ending.text,
        must_include_card_ids: [
          ...(ending.must_include_card_ids || []),
        ],
        must_exclude_card_ids: [
          ...(ending.must_exclude_card_ids || []),
        ],
        condition: ending.condition
          ? JSON.parse(JSON.stringify(ending.condition))
          : null,
      })),
    )

    setActionCards(
      (game.action_cards || []).map((card) => ({
        template_id: `existing-${game.id}-${card.id}`,
        title: card.title,
        description: card.description,
        effect_type: card.effect_type,
        category_key: card.category_key || '',
        max_copies: card.max_copies,
        require_same_visibility: card.require_same_visibility,
        replacement_card_ids: [
          ...(card.replacement_card_ids || []),
        ],
      })),
    )

    setEventCards(
      (game.event_cards || []).map((card) => ({
        source_template_id: card.source_template_id ?? null,
        title: card.title,
        description: card.description,
      })),
    )

    setRoomCards(
      (game.room_cards || []).map((card) => ({
        source_template_id: card.source_template_id ?? null,
        title: card.title,
        description: card.description,
      })),
    )

    setEventTemplateToAdd('')
    setRoomTemplateToAdd('')

    setTemplateToAdd('')
    setError('')
    setNotice('')

    window.scrollTo({
      top: 0,
      behavior: 'smooth',
    })
  }

  async function handleCreateGame(event) {
    event.preventDefault()

    setError('')
    setNotice('')

    const numPlayers = Number(gameForm.num_players)
    const endThreshold = Number(gameForm.end_threshold)

    if (!Number.isInteger(numPlayers) || numPlayers < 3) {
      setError('Для создания игры необходимо минимум три игрока.')
      return
    }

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

    const totalActionCopies = actionCards.reduce(
      (sum, card) => sum + Number(card.max_copies || 0),
      0,
    )

    if (
      actionCards.length > 0 &&
      totalActionCopies < numPlayers
    ) {
      setError(
        `В банке ActionCards должно быть минимум ${numPlayers} экземпляров.`,
      )
      return
    }

    if (
      actionCards.length > 0 &&
      new Set(actionCards.map((card) => card.effect_type)).size < 2
    ) {
      setError(
        'Для разнообразной раздачи нужно добавить не менее двух разных типов ActionCards.',
      )
      return
    }

    if (
      actionCards.some(
        (card) =>
          card.effect_type === 'replace_fixed_category' &&
          card.replacement_card_ids.length < Number(card.max_copies),
      )
    ) {
      setError(
        'Для каждой карты замены нужно выбрать не меньше карточек-источников, чем её максимальное количество экземпляров.',
      )
      return
    }

    if (numPlayers >= 6) {
      const configuredTypes = new Set(
        actionCards.map((card) => card.effect_type),
      )

      const missingTypes = ACTION_CARD_TYPE_OPTIONS.filter(
        (type) => !configuredTypes.has(type.value),
      )

      if (missingTypes.length > 0) {
        setError(
          'При шести и более игроках нужно добавить все шесть типов ActionCards.',
        )
        return
      }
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
          condition: ending.condition
            ? JSON.parse(JSON.stringify(ending.condition))
            : null,
        })),
        action_cards: actionCards.map((card) => ({
          title: card.title,
          description: card.description,
          effect_type: card.effect_type,
          category_key: card.category_key || null,
          max_copies: Number(card.max_copies),
          require_same_visibility: card.require_same_visibility,
          replacement_card_ids: [...card.replacement_card_ids],
        })),
        event_cards: eventCards.map((card) => ({
          source_template_id: card.source_template_id ?? null,
          title: card.title,
          description: card.description,
        })),

        room_cards: roomCards.map((card) => ({
          source_template_id: card.source_template_id ?? null,
          title: card.title,
          description: card.description,
        })),
      }

    const isEditing = editingGameId !== null

    const savedGame = await apiRequest(
      isEditing
        ? `/api/games/${editingGameId}`
        : '/api/games',
      {
        method: isEditing ? 'PUT' : 'POST',
        body: JSON.stringify(payload),
      },
    )

    if (!savedGame || savedGame.sessionExpired) return

    if (isEditing) {
      setGames((previous) =>
        previous.map((item) =>
          item.id === editingGameId ? savedGame : item,
        ),
      )
    } else {
      setGames((previous) => [savedGame, ...previous])
    }

    resetGameForm()

    setNotice(
      isEditing
        ? `Игра ${savedGame.code} успешно обновлена.`
        : `Игра ${savedGame.code} успешно создана.`,
    )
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
      version: 3,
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
          condition: ending.condition
            ? JSON.parse(JSON.stringify(ending.condition))
            : null,
        })),
        action_cards: (game.action_cards || []).map((card) => ({
          title: card.title,
          description: card.description,
          effect_type: card.effect_type,
          category_key: card.category_key,
          max_copies: card.max_copies,
          require_same_visibility: card.require_same_visibility,
          replacement_card_ids: [...(card.replacement_card_ids || [])],
        })),
        event_cards: (game.event_cards || []).map((card) => ({
          source_template_id: card.source_template_id ?? null,
          title: card.title,
          description: card.description,
        })),

        room_cards: (game.room_cards || []).map((card) => ({
          source_template_id: card.source_template_id ?? null,
          title: card.title,
          description: card.description,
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
        ![1, 2, 3].includes(importData?.version) ||
        !importData.game ||
        typeof importData.game !== 'object' ||
        Array.isArray(importData.game)
      ) {
        throw new Error('Неверный формат файла игры.')
      }

      const importedGame = importData.game

      if (
        importedGame.action_cards !== undefined &&
        !Array.isArray(importedGame.action_cards)
      ) {
        throw new Error('Некорректная колода ActionCards в JSON.')
      }

      if (
        importedGame.event_cards !== undefined &&
        !Array.isArray(importedGame.event_cards)
      ) {
        throw new Error('Некорректная колода событий в JSON.')
      }

      if (
        importedGame.room_cards !== undefined &&
        !Array.isArray(importedGame.room_cards)
      ) {
        throw new Error('Некорректная колода помещений в JSON.')
      }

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

        action_cards: importedGame.action_cards || [],

        event_cards: (importedGame.event_cards || []).map((card) => ({
          source_template_id: card.source_template_id ?? null,
          title: card.title,
          description: card.description,
        })),

        room_cards: (importedGame.room_cards || []).map((card) => ({
          source_template_id: card.source_template_id ?? null,
          title: card.title,
          description: card.description,
        })),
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
          <h2>
            {editingGameId !== null
              ? `Редактирование игры ${gameForm.code}`
              : 'Создание игры'}
          </h2>
          <p className="muted">
            {editingGameId !== null
              ? 'Измените настройки черновика игры.'
              : 'Задайте настройки новой игры и выберите карточки.'}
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
                min="3"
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
                  <EndingConditionEditor
                    condition={ending.condition || null}
                    eventCards={eventCards}
                    roomCards={roomCards}
                    onChange={(condition) =>
                      updateEnding(index, 'condition', condition)
                    }
                  />
                </div>
              )
            })}
          </div>

          <div className="game-action-cards">
            <div className="game-section-label">
              <div>
                <h3>Колода особого действия (ActionCards)</h3>
                <p className="muted">
                  Выберите шаблоны из библиотеки и настройте их
                  параметры для этой конкретной игры.
                </p>
              </div>
            </div>

            {actionCardTemplatesLoading ? (
              <p className="empty-message">
                Загрузка библиотеки ActionCards...
              </p>
            ) : actionCardTemplates.length === 0 ? (
              <p className="empty-message">
                Библиотека шаблонов пуста. Сначала добавьте шаблоны
                во вкладке «Карточки особого действия».
              </p>
            ) : (
              <div className="game-field action-template-picker">
                <label htmlFor="action-template-picker">
                  Добавить шаблон в колоду
                </label>

                <select
                  id="action-template-picker"
                  value={templateToAdd}
                  onChange={(event) => setTemplateToAdd(event.target.value)}
                >
                  <option value="">
                    Выберите шаблон
                  </option>

                  {actionCardTemplates
                    .filter(
                      (template) =>
                        !isTemplateAlreadySelected(template),
                    )
                    .map((template) => {
                      const typeLabel =
                        ACTION_CARD_TYPE_OPTIONS.find(
                          (item) =>
                            item.value === template.effect_type,
                        )?.label || template.effect_type

                      const categoryLabel =
                        ACTION_CARD_CATEGORIES.find(
                          (item) =>
                            item.value === template.category_key,
                        )?.label

                      return (
                        <option
                          key={template.id}
                          value={template.id}
                        >
                          {template.title} — {typeLabel}
                          {categoryLabel
                            ? ` · ${categoryLabel}`
                            : template.effect_type === 'exchange_any_category'
                              ? ' · категория на выбор игрока'
                              : ''}
                        </option>
                      )
                    })}
                </select>

                <button
                  type="button"
                  className="button button-secondary button-small"
                  onClick={addActionCardFromTemplate}
                  disabled={!templateToAdd}
                >
                  + Добавить выбранный шаблон
                </button>
              </div>
            )}

            <div className="selection-count">
              Всего экземпляров в банке:{' '}
              {actionCards.reduce(
                (sum, card) => sum + Number(card.max_copies || 0),
                0,
              )}
              {' / '}
              {Number(gameForm.num_players) || 0} игроков
            </div>

            <p className="field-hint">
              Карты сверх начальной раздачи сохраняются в резерве.
            </p>

            {actionCards.length === 0 ? (
              <p className="empty-message">
                В колоду пока не добавлено ни одного шаблона.
              </p>
            ) : (
              <div className="game-action-card-list">
                {actionCards.map((card, index) => {
                  const isReplacement =
                    card.effect_type === 'replace_fixed_category'

                  const isFixedExchange =
                    card.effect_type === 'exchange_fixed_category'

                  const typeLabel =
                    ACTION_CARD_TYPE_OPTIONS.find(
                      (item) => item.value === card.effect_type,
                    )?.label || card.effect_type

                  const categoryLabel =
                    ACTION_CARD_CATEGORIES.find(
                      (item) => item.value === card.category_key,
                    )?.label

                  {card.effect_type === 'exchange_any_category'
                    ? ' · категорию выбирает игрок'
                    : ''}

                  return (
                    <div
                      className="game-action-card-editor"
                      key={card.template_id}
                    >
                      <div className="game-action-card-heading">
                        <div className="game-action-card-title">
                          <strong>{card.title}</strong>

                          <p className="game-action-card-meta">
                            {typeLabel}
                            {categoryLabel ? ` · ${categoryLabel}` : ''}
                            {card.effect_type === 'exchange_any_category'
                              ? ' · категорию выбирает игрок'
                              : ''}
                          </p>
                        </div>

                        <button
                          type="button"
                          className="text-button text-button-danger game-action-card-remove"
                          onClick={() =>
                            setActionCards((previous) =>
                              previous.filter((_, i) => i !== index),
                            )
                          }
                        >
                          Удалить из колоды
                        </button>
                      </div>

                      <p className="game-action-card-description">
                        {card.description}
                      </p>

                      {isFixedExchange && (
                        <label className="condition-option game-action-card-option">
                          <input
                            type="checkbox"
                            checked={card.require_same_visibility}
                            onChange={(event) =>
                              updateActionCard(index, {
                                require_same_visibility: event.target.checked,
                              })
                            }
                          />
                          Требовать одинаковую видимость категории у обоих игроков
                        </label>
                      )}

                      <div className="game-field game-action-card-field">
                        <label htmlFor={`action-card-copies-${index}`}>
                          Максимальное количество экземпляров в игре
                        </label>

                        <input
                          id={`action-card-copies-${index}`}
                          type="number"
                          min="1"
                          step="1"
                          value={card.max_copies}
                          onChange={(event) =>
                            updateActionCard(index, {
                              max_copies: event.target.value,
                            })
                          }
                          required
                        />
                      </div>

                      {isReplacement && (
                        <div className="condition-group game-action-card-sources">
                          <strong>Дополнительные карточки-источники</strong>

                          <p className="field-hint">
                            Выбрано: {card.replacement_card_ids.length}.
                            Минимум: {Number(card.max_copies) || 1}.
                            Карточки не должны назначаться игрокам.
                          </p>

                          {cards.map((sourceCard) => {
                            const assignedToPlayer =
                              gameForm.character_card_ids.includes(sourceCard.id)

                            return (
                              <label
                                className="condition-option"
                                key={sourceCard.id}
                              >
                                <input
                                  type="checkbox"
                                  checked={card.replacement_card_ids.includes(
                                    sourceCard.id,
                                  )}
                                  disabled={assignedToPlayer}
                                  onChange={(event) =>
                                    toggleReplacementCard(
                                      index,
                                      sourceCard.id,
                                      event.target.checked,
                                    )
                                  }
                                />

                                {sourceCard.label}

                                {assignedToPlayer && (
                                  <span className="field-hint">
                                    {' '}— выбрана игроку
                                  </span>
                                )}
                              </label>
                            )
                          })}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            )}
          </div>

          <div className="game-world-decks">
            <WorldCardDeckEditor
              deckId="event-cards"
              title="Колода событий"
              description="События и обстоятельства, которые могут открываться по ходу партии."
              templates={eventCardTemplates}
              selectedCards={eventCards}
              selectedTemplateId={eventTemplateToAdd}
              onSelectionChange={setEventTemplateToAdd}
              onAdd={addEventCardFromTemplate}
              onRemove={removeEventCard}
              loading={worldCardTemplatesLoading}
            />

            <WorldCardDeckEditor
              deckId="room-cards"
              title="Колода помещений"
              description="Помещения бункера, которые могут быть обнаружены во время игры."
              templates={roomCardTemplates}
              selectedCards={roomCards}
              selectedTemplateId={roomTemplateToAdd}
              onSelectionChange={setRoomTemplateToAdd}
              onAdd={addRoomCardFromTemplate}
              onRemove={removeRoomCard}
              loading={worldCardTemplatesLoading}
            />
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
            {saving
              ? 'Сохранение...'
              : editingGameId !== null
                ? 'Сохранить изменения'
                : 'Создать игру'}
          </button>

          {editingGameId !== null && (
            <button
              type="button"
              className="button button-secondary button-full"
              onClick={cancelEditingGame}
              disabled={saving}
            >
              Отменить редактирование
            </button>
          )}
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
                  <span>Событий: {(game.event_cards || []).length}</span>
                  <span>Помещений: {(game.room_cards || []).length}</span>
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

                    <strong>Колода событий</strong>
                    {(game.event_cards || []).length === 0 ? (
                      <p>Не настроена</p>
                    ) : (
                      game.event_cards.map((card, index) => (
                        <div
                          className="game-ending-preview"
                          key={card.id ?? index}
                        >
                          <p>{card.title}</p>
                          <span>{card.description}</span>
                        </div>
                      ))
                    )}

                    <strong>Колода помещений</strong>
                    {(game.room_cards || []).length === 0 ? (
                      <p>Не настроена</p>
                    ) : (
                      game.room_cards.map((card, index) => (
                        <div
                          className="game-ending-preview"
                          key={card.id ?? index}
                        >
                          <p>{card.title}</p>
                          <span>{card.description}</span>
                        </div>
                      ))
                    )}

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
                      className="button button-secondary button-small"
                      disabled={processingId === game.id}
                      onClick={() => startEditingGame(game)}
                    >
                      Редактировать
                    </button>
                  )}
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
