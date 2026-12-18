import { useState } from 'react'
import { CARD_FIELDS } from '../../constants/characterFields.js'

export default function CharacterCardsSection({
  cards,
  cardsLoading,
  importingCards,
  cardImportInputRef,
  formData,
  onFormChange,
  saving,
  onCreateCard,
  onExportCards,
  onImportCards,
  deletingId,
  onDeleteCard,
  updatingCardId,
  onUpdateCard,
}) {

  const [editingCardId, setEditingCardId] = useState(null)
  const [editFormData, setEditFormData] = useState(null)

  function startEditing(card) {
    const values = Object.fromEntries(
      CARD_FIELDS.map((field) => [
        field.name,
        card[field.name],
      ]),
    )

    setEditingCardId(card.id)
    setEditFormData(values)
  }

  function cancelEditing() {
    setEditingCardId(null)
    setEditFormData(null)
  }

  function handleEditChange(event) {
    const { name, value } = event.target

    setEditFormData((previous) => ({
      ...previous,
      [name]: value,
    }))
  }

  async function handleEditSubmit(event) {
    event.preventDefault()

    if (editingCardId === null || !editFormData) {
      return
    }

    const success = await onUpdateCard(
      editingCardId,
      editFormData,
    )

    if (success) {
      cancelEditing()
    }
  }

  return (
    <div className="workspace-grid">
      <section className="panel create-panel">
        <div className="panel-heading">
          <div>
            <h2>Новая карточка</h2>
            <p className="muted">
              Название и восемь категорий персонажа.
            </p>
          </div>
        </div>

        <form onSubmit={onCreateCard} className="card-form">
          {CARD_FIELDS.map((field, index) => (
            <div
              className={`form-field ${index === 0 ? 'form-field-wide' : ''}`}
              key={field.name}
            >
              <label htmlFor={field.name}>
                {field.label}
                {index === 0 && <span className="required-mark"></span>}
              </label>

              <input
                id={field.name}
                name={field.name}
                type="text"
                value={formData[field.name]}
                onChange={onFormChange}
                placeholder={
                  index === 0
                    ? 'Например, Персонаж 01'
                    : 'Введите значение'
                }
                required
              />
            </div>
          ))}

          <button
            type="submit"
            className="button button-primary button-full"
            disabled={saving}
          >
            {saving ? 'Сохранение...' : 'Создать карточку'}
          </button>
        </form>
      </section>

      <section className="panel library-panel">
        <div className="panel-heading">
          <div>
            <h2>Все карточки</h2>
            <p className="muted">
              Нажмите на карточку, чтобы посмотреть её содержимое.
            </p>
          </div>
        </div>

        <div className="card-transfer-actions">
          <button
            type="button"
            className="button button-secondary button-small"
            onClick={onExportCards}
            disabled={cardsLoading}
          >
            Скачать JSON
          </button>

          <button
            type="button"
            className="button button-secondary button-small"
            onClick={() => cardImportInputRef.current?.click()}
            disabled={cardsLoading || importingCards}
          >
            {importingCards ? 'Загрузка...' : 'Загрузить JSON'}
          </button>

          <input
            ref={cardImportInputRef}
            type="file"
            accept=".json,application/json"
            hidden
            onChange={onImportCards}
          />
        </div>

        {cardsLoading ? (
          <p className="empty-message">Загрузка карточек...</p>
        ) : cards.length === 0 ? (
          <div className="empty-state">
            <div className="empty-icon">▤</div>
            <h3>Библиотека пока пуста</h3>
            <p className="muted">
              Создайте первую карточку с помощью формы слева.
            </p>
          </div>
        ) : (
          <div className="card-list">
            {cards.map((card) => (
              <details className="character-card" key={card.id}>
                <summary>
                  <span className="card-summary-title">
                    {card.label}
                  </span>
                  <span className="card-id">ID: {card.id}</span>
                </summary>

                <div className="card-details">
                  {editingCardId === card.id ? (
                    <form
                      className="card-form card-edit-form"
                      onSubmit={handleEditSubmit}
                    >
                      {CARD_FIELDS.map((field, index) => (
                        <div
                          className={`form-field ${
                            index === 0 ? 'form-field-wide' : ''
                          }`}
                          key={field.name}
                        >
                          <label htmlFor={`edit-${card.id}-${field.name}`}>
                            {field.label}
                          </label>

                          <input
                            id={`edit-${card.id}-${field.name}`}
                            name={field.name}
                            type="text"
                            value={editFormData[field.name]}
                            onChange={handleEditChange}
                            required
                          />
                        </div>
                      ))}

                      <div className="card-edit-actions">
                        <button
                          type="submit"
                          className="button button-primary button-small"
                          disabled={updatingCardId === card.id}
                        >
                          {updatingCardId === card.id
                            ? 'Сохранение...'
                            : 'Сохранить изменения'}
                        </button>

                        <button
                          type="button"
                          className="button button-secondary button-small"
                          onClick={cancelEditing}
                          disabled={updatingCardId === card.id}
                        >
                          Отмена
                        </button>
                      </div>
                    </form>
                  ) : (
                    <>
                      <dl className="card-values">
                        {CARD_FIELDS.slice(1).map((field) => (
                          <div className="card-value" key={field.name}>
                            <dt>{field.label}</dt>
                            <dd>{card[field.name]}</dd>
                          </div>
                        ))}
                      </dl>

                      <div className="card-edit-actions">
                        <button
                          type="button"
                          className="button button-secondary button-small"
                          onClick={() => startEditing(card)}
                        >
                          Редактировать
                        </button>

                        <button
                          type="button"
                          className="button button-danger button-small"
                          onClick={() => onDeleteCard(card.id)}
                          disabled={deletingId === card.id}
                        >
                          {deletingId === card.id
                            ? 'Удаление...'
                            : 'Удалить карточку'}
                        </button>
                      </div>
                    </>
                  )}
                </div>

              </details>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}
