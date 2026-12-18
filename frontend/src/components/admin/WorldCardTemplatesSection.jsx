import { useEffect, useRef, useState } from 'react'

import { downloadJsonFile } from '../../utils/downloadJsonFile.js'
import { getErrorMessage } from '../../utils/getErrorMessage.js'

const LIBRARIES = {
  events: {
    label: 'События',
    endpoint: '/api/event-card-templates',
    format: 'local-bunker-game.event-card-templates',
    fileName: 'bunker-event-card-templates.json',
    emptyTitle: 'Библиотека событий пока пуста',
  },
  rooms: {
    label: 'Помещения',
    endpoint: '/api/room-card-templates',
    format: 'local-bunker-game.room-card-templates',
    fileName: 'bunker-room-card-templates.json',
    emptyTitle: 'Библиотека помещений пока пуста',
  },
}

const EMPTY_FORM = {
  title: '',
  description: '',
}

export default function WorldCardTemplatesSection({
  token,
  onSessionExpired,
}) {
  const [activeLibrary, setActiveLibrary] = useState('events')

  const [eventTemplates, setEventTemplates] = useState([])
  const [roomTemplates, setRoomTemplates] = useState([])

  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [importing, setImporting] = useState(false)
  const [deletingId, setDeletingId] = useState(null)

  const [formData, setFormData] = useState({ ...EMPTY_FORM })
  const [editingId, setEditingId] = useState(null)

  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const importInputRef = useRef(null)

  const config = LIBRARIES[activeLibrary]

  const templates =
    activeLibrary === 'events'
      ? eventTemplates
      : roomTemplates

  function setCurrentTemplates(updater) {
    if (activeLibrary === 'events') {
      setEventTemplates(updater)
    } else {
      setRoomTemplates(updater)
    }
  }

  useEffect(() => {
    let cancelled = false

    async function loadLibraries() {
      setLoading(true)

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
              'Не удалось загрузить библиотеку событий.',
            ),
          )
        }

        if (!roomResponse.ok) {
          throw new Error(
            await getErrorMessage(
              roomResponse,
              'Не удалось загрузить библиотеку помещений.',
            ),
          )
        }

        const [events, rooms] = await Promise.all([
          eventResponse.json(),
          roomResponse.json(),
        ])

        if (!cancelled) {
          setEventTemplates(events)
          setRoomTemplates(rooms)
        }
      } catch (err) {
        if (!cancelled) setError(err.message)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    loadLibraries()

    return () => {
      cancelled = true
    }
  }, [token, onSessionExpired])

  async function apiRequest(path, options = {}) {
    const response = await fetch(path, {
      ...options,
      headers: {
        ...(options.body
          ? { 'Content-Type': 'application/json' }
          : {}),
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
        await getErrorMessage(
          response,
          'Не удалось выполнить операцию.',
        ),
      )
    }

    if (response.status === 204) {
      return null
    }

    return response.json()
  }

  function resetForm() {
    setFormData({ ...EMPTY_FORM })
    setEditingId(null)
  }

  function changeLibrary(library) {
    setActiveLibrary(library)
    resetForm()
    setError('')
    setNotice('')
  }

  function handleFormChange(event) {
    const { name, value } = event.target

    setFormData((previous) => ({
      ...previous,
      [name]: value,
    }))
  }

  function startEditing(template) {
    setFormData({
      title: template.title,
      description: template.description,
    })

    setEditingId(template.id)
    setError('')
    setNotice('')

    window.scrollTo({
      top: 0,
      behavior: 'smooth',
    })
  }

  async function handleSave(event) {
    event.preventDefault()

    setSaving(true)
    setError('')
    setNotice('')

    const payload = {
      title: formData.title.trim(),
      description: formData.description.trim(),
    }

    try {
      const result = await apiRequest(
        editingId
          ? `${config.endpoint}/${editingId}`
          : config.endpoint,
        {
          method: editingId ? 'PUT' : 'POST',
          body: JSON.stringify(payload),
        },
      )

      if (!result || result.sessionExpired) return

      setCurrentTemplates((previous) => {
        const updated = editingId
          ? previous.map((item) =>
              item.id === editingId ? result : item,
            )
          : [...previous, result]

        return updated.sort((a, b) => a.id - b.id)
      })

      resetForm()

      setNotice(
        editingId
          ? 'Шаблон обновлён.'
          : 'Шаблон создан.',
      )
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  function handleExport() {
    downloadJsonFile(
      config.fileName,
      {
        format: config.format,
        version: 1,
        cards: templates,
      },
    )
  }

  async function handleImport(event) {
    const input = event.target
    const file = input.files?.[0]

    if (!file) return

    setImporting(true)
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
        importData?.format !== config.format ||
        importData?.version !== 1 ||
        !Array.isArray(importData.cards)
      ) {
        throw new Error(
          'Формат файла не соответствует выбранной библиотеке.',
        )
      }

      const result = await apiRequest(
        `${config.endpoint}/import`,
        {
          method: 'POST',
          body: JSON.stringify(importData),
        },
      )

      if (!result || result.sessionExpired) return

      const updatedTemplates = await apiRequest(config.endpoint)

      if (!updatedTemplates || updatedTemplates.sessionExpired) {
        return
      }

      setCurrentTemplates(updatedTemplates)

      setNotice(
        `Импорт завершён. Добавлено: ${result.created}. ` +
        `Уже существовало: ${result.skipped}.`,
      )
    } catch (err) {
      setError(err.message)
    } finally {
      input.value = ''
      setImporting(false)
    }
  }

  async function handleDelete(template) {
    const confirmed = window.confirm(
      `Удалить шаблон «${template.title}»?\n\n` +
      'Настройки уже созданных игр сохранятся.',
    )

    if (!confirmed) return

    setDeletingId(template.id)
    setError('')
    setNotice('')

    try {
      const result = await apiRequest(
        `${config.endpoint}/${template.id}`,
        { method: 'DELETE' },
      )

      if (result?.sessionExpired) return

      setCurrentTemplates((previous) =>
        previous.filter((item) => item.id !== template.id),
      )

      if (editingId === template.id) {
        resetForm()
      }

      setNotice(
        'Шаблон удалён. Карты в уже созданных играх сохранены.',
      )
    } catch (err) {
      setError(err.message)
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <>
      {(error || notice) && (
        <div
          className={`alert ${error ? 'alert-error' : 'alert-success'}`}
          role={error ? 'alert' : 'status'}
        >
          {error || notice}
        </div>
      )}

      <div className="workspace-grid">
        <section className="panel create-panel">
          <div className="panel-heading">
            <h2>
              {editingId
                ? 'Редактирование шаблона'
                : `Новый шаблон: ${config.label.toLowerCase()}`}
            </h2>
            <p className="muted">
              Шаблоны используются при настройке конкретной игры.
              Уже созданные игры хранят собственные копии карт.
            </p>
          </div>

          <form onSubmit={handleSave} className="card-form">
            <div className="form-field form-field-wide">
              <label htmlFor="world-card-title">
                Название
              </label>
              <input
                id="world-card-title"
                name="title"
                value={formData.title}
                onChange={handleFormChange}
                maxLength={100}
                required
              />
            </div>

            <div className="form-field form-field-wide">
              <label htmlFor="world-card-description">
                Описание
              </label>
              <textarea
                id="world-card-description"
                name="description"
                value={formData.description}
                onChange={handleFormChange}
                rows={5}
                required
              />
            </div>

            <button
              type="submit"
              className="button button-primary button-full"
              disabled={saving}
            >
              {saving
                ? 'Сохранение...'
                : editingId
                  ? 'Сохранить изменения'
                  : 'Создать шаблон'}
            </button>

            {editingId && (
              <button
                type="button"
                className="button button-secondary button-full"
                onClick={resetForm}
                disabled={saving}
              >
                Отменить редактирование
              </button>
            )}
          </form>
        </section>

        <section className="panel library-panel">
          <div className="panel-heading">
            <h2>Библиотеки карт</h2>
            <p className="muted">
              Управляйте отдельными наборами событий и помещений.
            </p>
          </div>

          <div className="world-library-tabs">
            <button
              type="button"
              className={
                activeLibrary === 'events' ? 'active' : ''
              }
              onClick={() => changeLibrary('events')}
            >
              События ({eventTemplates.length})
            </button>

            <button
              type="button"
              className={
                activeLibrary === 'rooms' ? 'active' : ''
              }
              onClick={() => changeLibrary('rooms')}
            >
              Помещения ({roomTemplates.length})
            </button>
          </div>

          <div className="card-transfer-actions">
            <button
              type="button"
              className="button button-secondary button-small"
              onClick={handleExport}
              disabled={loading}
            >
              Скачать JSON
            </button>

            <button
              type="button"
              className="button button-secondary button-small"
              onClick={() => importInputRef.current?.click()}
              disabled={loading || importing}
            >
              {importing ? 'Импортирование...' : 'Загрузить JSON'}
            </button>

            <input
              ref={importInputRef}
              type="file"
              accept=".json,application/json"
              hidden
              onChange={handleImport}
            />
          </div>

          {loading ? (
            <p className="empty-message">
              Загрузка библиотек...
            </p>
          ) : templates.length === 0 ? (
            <div className="empty-state">
              <div className="empty-icon">▤</div>
              <h3>{config.emptyTitle}</h3>
              <p className="muted">
                Создайте первый шаблон с помощью формы слева.
              </p>
            </div>
          ) : (
            <div className="action-card-template-list">
              {templates.map((template) => (
                <article
                  className="action-card-template-item"
                  key={template.id}
                >
                  <div className="action-card-template-heading">
                    <div className="action-card-template-title">
                      <strong>{template.title}</strong>
                      <span className="card-id">
                        ID: {template.id}
                      </span>
                    </div>

                    <div className="action-card-template-actions">
                      <button
                        type="button"
                        className="button button-secondary button-small"
                        onClick={() => startEditing(template)}
                      >
                        Изменить
                      </button>

                      <button
                        type="button"
                        className="button button-danger button-small"
                        onClick={() => handleDelete(template)}
                        disabled={deletingId === template.id}
                      >
                        {deletingId === template.id
                          ? 'Удаление...'
                          : 'Удалить'}
                      </button>
                    </div>
                  </div>

                  <p className="action-card-template-description">
                    {template.description}
                  </p>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>
    </>
  )
}
