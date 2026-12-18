const ACTION_CARD_LABELS = {
  exchange_any_category: 'Обмен категории на выбор',
  exchange_fixed_category: 'Обмен конкретной категории',
  protect_from_vote: 'Защита от голосования',
  block_vote_against_owner: 'Запрет голосовать против владельца',
  force_reveal_category: 'Принудительное раскрытие',
  replace_fixed_category: 'Замена конкретной категории',
}

export default function ActionCardSummary({
  cards = [],
  isHost = false,
  reserveCount = 0,
}) {
  if (isHost) {
    if (reserveCount <= 0) return null

    return (
      <section className="panel">
        <h2>Резерв ActionCards</h2>
        <p>
          В банке осталось неразданных экземпляров: {reserveCount}.
        </p>
      </section>
    )
  }

  if (cards.length === 0) return null

  return (
    <section className="panel">
      <h2>Ваши карты особого действия</h2>

      {cards.map((card) => (
        <article className="character-card" key={card.id}>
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
        </article>
      ))}
    </section>
  )
}
