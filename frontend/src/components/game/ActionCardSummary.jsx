import { useState } from 'react'

const ACTION_CARD_LABELS = {
  exchange_any_category: 'Обмен категории на выбор',
  exchange_fixed_category: 'Обмен конкретной категории',
  protect_from_vote: 'Защита от голосования',
  block_vote_against_owner: 'Запрет голосовать против владельца',
  force_reveal_category: 'Принудительное раскрытие',
  replace_fixed_category: 'Замена конкретной категории',
}

const CATEGORY_OPTIONS = [
  { value: 'profession', label: 'Профессия' },
  { value: 'physical_health', label: 'Физическое здоровье' },
  { value: 'mental_health', label: 'Психологическое здоровье' },
  { value: 'character', label: 'Характер' },
  { value: 'baggage', label: 'Багаж' },
  { value: 'hobby', label: 'Хобби' },
  { value: 'extra', label: 'Дополнительная информация' },
]

const CATEGORY_LABELS = {
  biology: 'Биология',
  ...Object.fromEntries(
    CATEGORY_OPTIONS.map(({ value, label }) => [value, label]),
  ),
}

const TARGET_REQUIRED_TYPES = new Set([
  'exchange_any_category',
  'exchange_fixed_category',
  'block_vote_against_owner',
  'force_reveal_category',
])

function ActionCardItem({
  card,
  players,
  currentPlayerId,
  currentPhase,
  currentRound,
  onActivate,
}) {
  const [targetId, setTargetId] = useState('')
  const [categoryKey, setCategoryKey] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const targetRequired = TARGET_REQUIRED_TYPES.has(card.effect_type)
  const categoryRequired =
    card.effect_type === 'exchange_any_category'

  const targetMayBeSelf =
    card.effect_type === 'force_reveal_category'

  const targetOptions = players.filter(
    (player) =>
      !player.is_eliminated &&
      (targetMayBeSelf || player.id !== currentPlayerId),
  )

  const canUseInPhase =
    currentRound >= 2 &&
    ['character_intro', 'reveal', 'voting'].includes(currentPhase) &&
    (
      card.effect_type !== 'protect_from_vote' ||
      ['character_intro', 'reveal'].includes(currentPhase)
    )

  async function handleSubmit() {
    if (
      submitting ||
      card.is_used ||
      !canUseInPhase ||
      (targetRequired && !targetId) ||
      (categoryRequired && !categoryKey)
    ) {
      return
    }

    const payload = {
      action_card_instance_id: card.id,
    }

    if (targetRequired) {
      payload.target_player_id = Number(targetId)
    }

    if (categoryRequired) {
      payload.category_key = categoryKey
    }

    setSubmitting(true)

    try {
      const success = await onActivate(payload)

      if (success) {
        setTargetId('')
        setCategoryKey('')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <article className="action-card-item">
      <div className="ending-heading">
        <strong>{card.title}</strong>

        <span className="status-badge">
          {card.is_used ? 'Использована' : 'Не использована'}
        </span>
      </div>

      <p className="muted">
        {ACTION_CARD_LABELS[card.effect_type] || card.effect_type}
      </p>

      <p>{card.description}</p>

      {card.category_key && (
        <p className="field-hint">
          Категория: {CATEGORY_LABELS[card.category_key] || card.category_key}
        </p>
      )}

      {card.effect_type === 'exchange_fixed_category' &&
        card.require_same_visibility && (
          <p className="field-hint">
            У обоих игроков категория должна иметь одинаковую видимость.
          </p>
        )}

      {!card.is_used && canUseInPhase && (
        <>
          {targetRequired && (
            <div className="game-field">
              <label>Игрок-цель</label>

              <select
                value={targetId}
                onChange={(event) => setTargetId(event.target.value)}
              >
                <option value="">Выберите игрока</option>

                {targetOptions.map((player) => (
                  <option key={player.id} value={player.id}>
                    {player.name}
                  </option>
                ))}
              </select>
            </div>
          )}

          {categoryRequired && (
            <div className="game-field">
              <label>Категория для обмена</label>

              <select
                value={categoryKey}
                onChange={(event) => setCategoryKey(event.target.value)}
              >
                <option value="">Выберите категорию</option>

                {CATEGORY_OPTIONS.map((category) => (
                  <option
                    key={category.value}
                    value={category.value}
                  >
                    {category.label}
                  </option>
                ))}
              </select>
            </div>
          )}

          <button
            type="button"
            className="button button-primary button-full"
            onClick={handleSubmit}
            disabled={
              submitting ||
              (targetRequired && !targetId) ||
              (categoryRequired && !categoryKey) ||
              (targetRequired && targetOptions.length === 0)
            }
          >
            {submitting ? 'Применяем...' : 'Использовать карту'}
          </button>
        </>
      )}

      {!card.is_used && !canUseInPhase && (
        <p className="field-hint">
          {currentRound < 2
            ? 'Карты особого действия станут доступны после завершения первого раунда.'
            : card.effect_type === 'protect_from_vote'
              ? 'Эту карту можно использовать только до начала голосования.'
              : 'Карта пока недоступна на этой фазе игры.'}
        </p>
      )}
    </article>
  )
}

export default function ActionCardSummary({
  cards = [],
  isHost = false,
  reserveCount = 0,
  players = [],
  currentPlayerId,
  currentPhase,
  onActivate,
  currentRound = 0,
}) {
  if (isHost) {
    if (reserveCount <= 0) return null

    return (
      <section className="action-card-summary">
        <h2>Резерв ActionCards</h2>
        <p>
          В банке осталось неразданных экземпляров: {reserveCount}.
        </p>
      </section>
    )
  }

  if (cards.length === 0) return null

  return (
    <section className="action-card-summary">
      <h2>Карта особого действия</h2>

      <div className="card-list">
        {cards.map((card) => (
          <ActionCardItem
            key={card.id}
            card={card}
            players={players}
            currentPlayerId={currentPlayerId}
            currentPhase={currentPhase}
            onActivate={onActivate}
            currentRound={currentRound}
          />
        ))}
      </div>
    </section>
  )
}
