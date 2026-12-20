export default function WorldCardHistory({
  cards = [],
  isHost = false,
  onToggleVisibility,
  updatingCardKey = null,
}) {
  if (cards.length === 0) {
    return null
  }

  return (
    <section className="world-card-history">
      <h2>Открытые события и помещения</h2>

      <div className="world-card-history-list">
        {cards.map((card) => {
          const cardKey = `${card.card_type}-${card.id}`
          const isUpdating = updatingCardKey === cardKey

          return (
            <article
              className={`world-card-history-item ${
                card.is_hidden ? 'is-hidden' : ''
              }`}
              key={cardKey}
            >
              <div className="world-card-history-heading">
                <div className="world-card-history-meta">
                  <strong>
                    {card.card_type === 'event'
                      ? 'Событие'
                      : 'Помещение'}
                  </strong>

                  <span className="card-id">
                    Раунд {card.opened_round}
                  </span>

                  {card.is_hidden && (
                    <span className="world-card-hidden-label">
                      Скрыто от игроков
                    </span>
                  )}
                </div>

                {isHost && (
                  <button
                    type="button"
                    className="button button-secondary button-small world-card-visibility-button"
                    onClick={() => onToggleVisibility(card)}
                    disabled={isUpdating || updatingCardKey !== null}
                  >
                    {isUpdating
                      ? 'Сохраняем...'
                      : card.is_hidden
                        ? 'Показать игрокам'
                        : 'Скрыть от игроков'}
                  </button>
                )}
              </div>

              <h3>{card.title}</h3>
              <p>{card.description}</p>
            </article>
          )
        })}
      </div>
    </section>
  )
}
