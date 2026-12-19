export default function WorldCardHistory({ cards = [] }) {
  if (cards.length === 0) {
    return null
  }

  return (
    <section className="world-card-history">
      <h2>Открытые события и помещения</h2>

      <div className="world-card-history-list">
        {cards.map((card) => (
          <article
            className="world-card-history-item"
            key={`${card.card_type}-${card.id}`}
          >
            <div className="world-card-history-heading">
              <strong>
                {card.card_type === 'event'
                  ? 'Событие'
                  : 'Помещение'}
              </strong>

              <span className="card-id">
                Раунд {card.opened_round}
              </span>
            </div>

            <h3>{card.title}</h3>
            <p>{card.description}</p>
          </article>
        ))}
      </div>
    </section>
  )
}
