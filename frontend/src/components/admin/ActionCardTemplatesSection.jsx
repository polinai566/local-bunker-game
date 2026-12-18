import { useEffect, useRef, useState } from 'react'

import { downloadJsonFile } from '../../utils/downloadJsonFile.js'
import { getErrorMessage } from '../../utils/getErrorMessage.js'

import {
  ACTION_CARD_CATEGORIES,
  ACTION_CARD_CATEGORY_REQUIRED,
  ACTION_CARD_TYPE_OPTIONS,
} from '../../constants/actionCardFields.js'

const EMPTY_TEMPLATE = {
  title: '',
  description: '',
  effect_type: 'exchange_any_category',
  category_key: '',
}

function getTypeLabel(effectType) {
  return (
    ACTION_CARD_TYPE_OPTIONS.find(
      (item) => item.value === effectType,
    )?.label || effectType
  )
}

function getCategoryLabel(categoryKey) {
  return (
    ACTION_CARD_CATEGORIES.find(
      (item) => item.value === categoryKey,
    )?.label || categoryKey
  )
}

export default function ActionCardTemplatesSection({
  token,
  onSessionExpired,
}) {
  const [templates, setTemplates] = useState([])
  const [loading, setLoading] = useState(true)

  const [formData, setFormData] = useState({
    ...EMPTY_TEMPLATE,
  })

  const [editingId, setEditingId] = useState(null)
  const [saving, setSaving] = useState(false)
  const [importing, setImporting] = useState(false)
  const [deletingId, setDeletingId] = useState(null)

  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const importInputRef = useRef(null)

  useEffect(() => {
    let cancelled = false

    async function loadTemplates() {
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
          setTemplates(data)
        }
      } catch (err) {
        if (!cancelled) setError(err.message)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    loadTemplates()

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

  function handleFormChange(event) {
    const { name, value } = event.target

    setFormData((previous) => ({
      ...previous,
      [name]: value,
    }))
  }

  function handleEffectTypeChange(effectType) {
    setFormData((previous) => ({
      ...previous,
      effect_type: effectType,
      category_key: '',
    }))
  }

  function resetForm() {
    setFormData({ ...EMPTY_TEMPLATE })
    setEditingId(null)
  }

  function startEditing(template) {
    setFormData({
      title: template.title,
      description: template.description,
      effect_type: template.effect_type,
      category_key: template.category_key || '',
    })

    setEditingId(template.id)
    setError('')
    setNotice('')
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  async function handleSave(event) {
    event.preventDefault()

    setSaving(true)
    setError('')
    setNotice('')

    const categoryRequired =
      ACTION_CARD_CATEGORY_REQUIRED.has(formData.effect_type)

    const payload = {
      title: formData.title.trim(),
      description: formData.description.trim(),
      effect_type: formData.effect_type,
      category_key: categoryRequired
        ? formData.category_key
        : null,
    }

    try {
      const result = await apiRequest(
        editingId
          ? `/api/action-card-templates/${editingId}`
          : '/api/action-card-templates',
        {
          method: editingId ? 'PUT' : 'POST',
          body: JSON.stringify(payload),
        },
      )

      if (!result || result.sessionExpired) return

      setTemplates((previous) => {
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
          ? 'Шаблон ActionCard обновлён.'
          : 'Шаблон ActionCard создан.',
      )
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  function handleExport() {
    downloadJsonFile(
      'bunker-action-card-templates.json',
      {
        format: 'local-bunker-game.action-card-templates',
        version: 1,
        templates,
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
        importData?.format !==
          'local-bunker-game.action-card-templates' ||
        importData?.version !== 1 ||
        !Array.isArray(importData.templates)
      ) {
        throw new Error(
          'Неверный формат файла библиотеки ActionCards.',
        )
      }

      const result = await apiRequest(
        '/api/action-card-templates/import',
        {
          method: 'POST',
          body: JSON.stringify(importData),
        },
      )

      if (!result || result.sessionExpired) return

      const updatedTemplates = await apiRequest(
        '/api/action-card-templates',
      )

      if (!updatedTemplates || updatedTemplates.sessionExpired) {
        return
      }

      setTemplates(updatedTemplates)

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
        `/api/action-card-templates/${template.id}`,
        { method: 'DELETE' },
      )

      if (result?.sessionExpired) return

      setTemplates((previous) =>
        previous.filter((item) => item.id !== template.id),
      )

      if (editingId === template.id) {
        resetForm()
      }

      setNotice('Шаблон удалён. Существующие игры не изменены.')
    } catch (err) {
      setError(err.message)
    } finally {
      setDeletingId(null)
    }
  }

  const categoryRequired =
    ACTION_CARD_CATEGORY_REQUIRED.has(formData.effect_type)

  return (
    <div className="workspace-grid">
      <section className="panel create-panel">
        <div className="panel-heading">
          <div>
            <h2>
              {editingId
                ? 'Редактирование шаблона'
                : 'Новый шаблон ActionCard'}
            </h2>
            <p className="muted">
              Создайте описание и эффект карты для повторного
              использования в разных играх.
            </p>
          </div>
        </div>

        <form onSubmit={handleSave} className="card-form">
          <div className="form-field form-field-wide">
            <label htmlFor="action-template-title">
              Название
            </label>
            <input
              id="action-template-title"
              name="title"
              value={formData.title}
              onChange={handleFormChange}
              maxLength={100}
              required
            />
          </div>

          <div className="form-field form-field-wide">
            <label htmlFor="action-template-description">
              Описание эффекта
            </label>
            <textarea
              id="action-template-description"
              name="description"
              value={formData.description}
              onChange={handleFormChange}
              rows={4}
              required
            />
          </div>

          <div className="form-field form-field-wide">
            <label htmlFor="action-template-type">
              Тип эффекта
            </label>
            <select
              id="action-template-type"
              value={formData.effect_type}
              onChange={(event) =>
                handleEffectTypeChange(event.target.value)
              }
            >
              {ACTION_CARD_TYPE_OPTIONS.map((option) => (
                <option
                  key={option.value}
                  value={option.value}
                >
                  {option.label}
                </option>
              ))}
            </select>
            {categoryRequired && (
              <p className="field-hint">
                Категория будет закреплена за этим шаблоном и использована
                при применении карты.
              </p>
            )}

            {formData.effect_type === 'exchange_any_category' && (
              <p className="field-hint">
                Категорию для обмена выберет игрок непосредственно при
                использовании карты. Биология для этого эффекта недоступна.
              </p>
            )}
          </div>

          {categoryRequired && (
            <div className="form-field form-field-wide">
              <label htmlFor="action-template-category">
                Категория
              </label>
              <select
                id="action-template-category"
                name="category_key"
                value={formData.category_key}
                onChange={handleFormChange}
                required
              >
                <option value="" disabled>
                  Выберите категорию
                </option>

                {ACTION_CARD_CATEGORIES.map((category) => (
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
          <div>
            <h2>Библиотека ActionCards</h2>
            <p className="muted">
              Шаблоны используются при создании новых игр.
            </p>
          </div>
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

        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        {notice && (
          <div className="alert alert-success" role="status">
            {notice}
          </div>
        )}

        {loading ? (
          <p className="empty-message">
            Загрузка шаблонов...
          </p>
        ) : templates.length === 0 ? (
          <div className="empty-state">
            <div className="empty-icon">▤</div>
            <h3>Библиотека пока пуста</h3>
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

                <p className="action-card-template-meta">
                  {getTypeLabel(template.effect_type)}

                  {template.category_key
                    ? ` · ${getCategoryLabel(template.category_key)}`
                    : ''}

                  {template.effect_type === 'exchange_any_category'
                    ? ' · категорию выбирает игрок'
                    : ''}
                </p>

                <p className="action-card-template-description">
                  {template.description}
                </p>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}
