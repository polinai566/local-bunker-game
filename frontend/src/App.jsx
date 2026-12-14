import { useCallback, useEffect, useRef, useState } from 'react'
import GamesSection from './GamesSection.jsx'
import './App.css'

const TOKEN_KEY = 'adminToken'

const CARD_FIELDS = [
  { name: 'label', label: 'Название карточки' },
  { name: 'gender', label: 'Пол' },
  { name: 'age', label: 'Возраст' },
  { name: 'profession', label: 'Профессия' },
  { name: 'physical_health', label: 'Физическое здоровье' },
  { name: 'mental_health', label: 'Психологическое здоровье' },
  { name: 'character', label: 'Характер' },
  { name: 'baggage', label: 'Багаж' },
  { name: 'extra', label: 'Дополнительная информация' },
]

const EMPTY_FORM = Object.fromEntries(
  CARD_FIELDS.map((field) => [field.name, '']),
)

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

async function getErrorMessage(response, fallback) {
  try {
    const data = await response.json()

    if (typeof data.detail === 'string') {
      return data.detail
    }

    if (Array.isArray(data.detail)) {
      return data.detail
        .map((item) => item.msg)
        .join('; ')
    }

    return fallback
  } catch {
    return fallback
  }
}

function App() {
  const [authStatus, setAuthStatus] = useState('checking')
  const [token, setToken] = useState(null)

  const [password, setPassword] = useState('')
  const [loginLoading, setLoginLoading] = useState(false)
  const [loginError, setLoginError] = useState('')

  const [cards, setCards] = useState([])
  const [cardsLoading, setCardsLoading] = useState(false)
  const [importingCards, setImportingCards] = useState(false)
  const cardImportInputRef = useRef(null)
  const [formData, setFormData] = useState(EMPTY_FORM)
  const [saving, setSaving] = useState(false)
  const [deletingId, setDeletingId] = useState(null)

  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const [activeSection, setActiveSection] = useState('cards')

  // Проверяем сохранённую сессию при открытии страницы.
  useEffect(() => {
    let cancelled = false
    const savedToken = sessionStorage.getItem(TOKEN_KEY)

    if (!savedToken) {
      setAuthStatus('loggedOut')
      return () => {
        cancelled = true
      }
    }

    fetch('/api/admin/session', {
      headers: {
        Authorization: `Bearer ${savedToken}`,
      },
    })
      .then((response) => {
        if (!response.ok) {
          throw new Error('Сессия недействительна')
        }

        if (!cancelled) {
          setToken(savedToken)
          setAuthStatus('loggedIn')
        }
      })
      .catch(() => {
        sessionStorage.removeItem(TOKEN_KEY)

        if (!cancelled) {
          setAuthStatus('loggedOut')
        }
      })

    return () => {
      cancelled = true
    }
  }, [])

  // Загружаем библиотеку после авторизации.
  useEffect(() => {
    if (authStatus !== 'loggedIn' || !token) {
      return
    }

    let cancelled = false

    async function loadCards() {
      setCardsLoading(true)
      setError('')

      try {
        const response = await fetch('/api/character-cards', {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        })

        if (response.status === 401) {
          sessionStorage.removeItem(TOKEN_KEY)

          if (!cancelled) {
            setToken(null)
            setAuthStatus('loggedOut')
            setLoginError('Сессия истекла. Войдите снова.')
          }

          return
        }

        if (!response.ok) {
          throw new Error(
            await getErrorMessage(response, 'Не удалось загрузить карточки'),
          )
        }

        const data = await response.json()

        if (!cancelled) {
          setCards(data)
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message)
        }
      } finally {
        if (!cancelled) {
          setCardsLoading(false)
        }
      }
    }

    loadCards()

    return () => {
      cancelled = true
    }
  }, [authStatus, token])

  async function handleLogin(event) {
    event.preventDefault()

    setLoginError('')
    setLoginLoading(true)

    try {
      const response = await fetch('/api/admin/login', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ password }),
      })

      if (!response.ok) {
        throw new Error(
          await getErrorMessage(response, 'Не удалось войти'),
        )
      }

      const data = await response.json()

      sessionStorage.setItem(TOKEN_KEY, data.access_token)
      setToken(data.access_token)
      setPassword('')
      setAuthStatus('loggedIn')
    } catch (err) {
      setLoginError(err.message)
    } finally {
      setLoginLoading(false)
    }
  }

  const expireSession = useCallback(() => {
    sessionStorage.removeItem(TOKEN_KEY)
    setToken(null)
    setAuthStatus('loggedOut')
    setLoginError('Сессия истекла. Войдите снова.')
  }, [])

  async function handleLogout() {
    try {
      await fetch('/api/admin/logout', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
        },
      })
    } finally {
      sessionStorage.removeItem(TOKEN_KEY)
      setToken(null)
      setAuthStatus('loggedOut')
      setCards([])
      setError('')
      setNotice('')
      setLoginError('')
    }
  }

  function handleFormChange(event) {
    const { name, value } = event.target

    setFormData((previous) => ({
      ...previous,
      [name]: value,
    }))
  }

  async function handleCreateCard(event) {
    event.preventDefault()

    setSaving(true)
    setError('')
    setNotice('')

    try {
      const response = await fetch('/api/character-cards', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(formData),
      })

      if (response.status === 401) {
        expireSession()
        return
      }

      if (!response.ok) {
        throw new Error(
          await getErrorMessage(response, 'Не удалось создать карточку'),
        )
      }

      const createdCard = await response.json()

      setCards((previous) =>
        [...previous, createdCard].sort((a, b) => a.id - b.id),
      )
      setFormData({ ...EMPTY_FORM })
      setNotice('Карточка успешно создана.')
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

function handleExportCards() {
  downloadJsonFile(
    'bunker-character-cards.json',
    {
      format: 'local-bunker-game.character-cards',
      version: 1,
      cards,
    },
  )
}


async function handleImportCards(event) {
  const input = event.target
  const file = input.files?.[0]

  if (!file) return

  setImportingCards(true)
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
      importData?.format !== 'local-bunker-game.character-cards' ||
      importData?.version !== 1 ||
      !Array.isArray(importData.cards)
    ) {
      throw new Error(
        'Неверный формат файла библиотеки карточек.',
      )
    }

    const response = await fetch('/api/character-cards/import', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify(importData),
    })

    if (response.status === 401) {
      expireSession()
      return
    }

    if (!response.ok) {
      throw new Error(
        await getErrorMessage(
          response,
          'Не удалось импортировать карточки.',
        ),
      )
    }

    const result = await response.json()

    // Обновляем библиотеку после успешного импорта.
    const cardsResponse = await fetch('/api/character-cards', {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    })

    if (cardsResponse.status === 401) {
      expireSession()
      return
    }

    if (!cardsResponse.ok) {
      throw new Error(
        await getErrorMessage(
          cardsResponse,
          'Карточки импортированы, но список не удалось обновить.',
        ),
      )
    }

    const updatedCards = await cardsResponse.json()

    setCards(updatedCards)

    setNotice(
      `Импорт завершён. Добавлено: ${result.created}. ` +
      `Уже существовало: ${result.skipped}.`,
    )
  } catch (err) {
    setError(err.message)
  } finally {
    input.value = ''
    setImportingCards(false)
  }
}

  async function handleDeleteCard(cardId) {
    const confirmed = window.confirm(
      'Удалить эту карточку? Это действие нельзя отменить.',
    )

    if (!confirmed) {
      return
    }

    setDeletingId(cardId)
    setError('')
    setNotice('')

    try {
      const response = await fetch(`/api/character-cards/${cardId}`, {
        method: 'DELETE',
        headers: {
          Authorization: `Bearer ${token}`,
        },
      })

      if (response.status === 401) {
        expireSession()
        return
      }

      if (!response.ok) {
        throw new Error(
          await getErrorMessage(response, 'Не удалось удалить карточку'),
        )
      }

      setCards((previous) => previous.filter((card) => card.id !== cardId))
      setNotice('Карточка удалена.')
    } catch (err) {
      setError(err.message)
    } finally {
      setDeletingId(null)
    }
  }

  if (authStatus === 'checking') {
    return (
      <div className="app-shell">
        <p className="loading-message">Проверка авторизации...</p>
      </div>
    )
  }

  if (authStatus === 'loggedOut') {
    return (
      <div className="app-shell">
        <header className="topbar">
          <div className="brand">
            <span className="brand-mark">Б</span>
            <span>Бункер</span>
          </div>
          <div className="topbar-actions">
            <span className="topbar-caption">Администрирование</span>
            <a href="/" className="topbar-link">
              На главную
            </a>
          </div>
        </header>

        <main className="login-layout">
          <section className="login-card">
            <p className="eyebrow">ПАНЕЛЬ УПРАВЛЕНИЯ</p>
            <h1>Вход администратора</h1>
            <p className="muted">
              Введите пароль для доступа к управлению библиотекой карточек.
            </p>

            <form onSubmit={handleLogin} className="login-form">
              <label htmlFor="admin-password">Пароль</label>
              <input
                id="admin-password"
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="Введите пароль"
                autoComplete="current-password"
                required
                autoFocus
              />

              {loginError && (
                <div className="alert alert-error" role="alert">
                  {loginError}
                </div>
              )}

              <button
                type="submit"
                className="button button-primary button-full"
                disabled={loginLoading}
              >
                {loginLoading ? 'Вход...' : 'Войти'}
              </button>
            </form>
          </section>
        </main>
      </div>
    )
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">Б</span>
          <span>Бункер</span>
        </div>

        <nav className="admin-nav">
          <button
            type="button"
            className={activeSection === 'cards' ? 'active' : ''}
            onClick={() => setActiveSection('cards')}
          >
            Карточки
          </button>

          <button
            type="button"
            className={activeSection === 'games' ? 'active' : ''}
            onClick={() => setActiveSection('games')}
          >
            Игры
          </button>
        </nav>

        <div className="topbar-actions">
          <a href="/" className="topbar-link">
            На главную
          </a>
          <span className="admin-indicator">Администратор</span>
          <button
            type="button"
            className="button button-secondary button-small"
            onClick={handleLogout}
          >
            Выйти
          </button>
        </div>
      </header>

      <main className="dashboard">
        <section className="page-heading">
          <div>
            <p className="eyebrow">ПАНЕЛЬ УПРАВЛЕНИЯ</p>
            <h1>
              {activeSection === 'cards'
                ? 'Библиотека карточек'
                : 'Управление играми'}
            </h1>
            <p className="muted">
              {activeSection === 'cards'
                ? 'Создавайте и управляйте большими карточками персонажей.'
                : 'Создавайте игры, управляйте ими и копируйте настройки.'}
            </p>
          </div>
        </section>

        {(error || notice) && (
          <div
            className={`alert ${error ? 'alert-error' : 'alert-success'}`}
            role={error ? 'alert' : 'status'}
          >
            {error || notice}
          </div>
        )}

        {activeSection === 'cards' ? (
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

              <form onSubmit={handleCreateCard} className="card-form">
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
                      onChange={handleFormChange}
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
                  onClick={handleExportCards}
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
                  onChange={handleImportCards}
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
                        <dl className="card-values">
                          {CARD_FIELDS.slice(1).map((field) => (
                            <div className="card-value" key={field.name}>
                              <dt>{field.label}</dt>
                              <dd>{card[field.name]}</dd>
                            </div>
                          ))}
                        </dl>

                        <button
                          type="button"
                          className="button button-danger button-small"
                          onClick={() => handleDeleteCard(card.id)}
                          disabled={deletingId === card.id}
                        >
                          {deletingId === card.id
                            ? 'Удаление...'
                            : 'Удалить карточку'}
                        </button>
                      </div>
                    </details>
                  ))}
                </div>
              )}
            </section>
          </div>
        ) : (
          <GamesSection
            token={token}
            cards={cards}
            onSessionExpired={expireSession}
          />
        )}
      </main>
    </div>
  )
}

export default App
