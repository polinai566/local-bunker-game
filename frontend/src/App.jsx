import { useCallback, useEffect, useRef, useState } from 'react'
import { CARD_FIELDS } from './constants/characterFields.js'
import { downloadJsonFile } from './utils/downloadJsonFile.js'
import { getErrorMessage } from './utils/getErrorMessage.js'
import AdminLoginScreen from './components/admin/AdminLoginScreen.jsx'
import CharacterCardsSection from './components/admin/CharacterCardsSection.jsx'
import GamesSection from './components/admin/GamesSection.jsx'
import ActionCardTemplatesSection from './components/admin/ActionCardTemplatesSection.jsx'
import WorldCardTemplatesSection from './components/admin/WorldCardTemplatesSection.jsx'

const TOKEN_KEY = 'adminToken'

const EMPTY_FORM = Object.fromEntries(
  CARD_FIELDS.map((field) => [field.name, '']),
)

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
  const [updatingCardId, setUpdatingCardId] = useState(null)

  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [clearingCardLibraries, setClearingCardLibraries] = useState(false)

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

  async function handleClearCardLibraries() {
    const confirmed = window.confirm(
      'Удалить ВСЕ карточки из библиотек персонажей, ' +
      'особых действий, событий и помещений?\n\n' +
      'Это действие нельзя отменить. Игровые копии карт ' +
      'в созданных партиях не удаляются.\n\n' +
      'Если карточки персонажей используются в существующих ' +
      'играх, очистка не будет выполнена.',
    )

    if (!confirmed) return

    setClearingCardLibraries(true)
    setError('')
    setNotice('')

    try {
      const response = await fetch(
        '/api/admin/clear-card-libraries',
        {
          method: 'POST',
          headers: {
            Authorization: `Bearer ${token}`,
          },
        },
      )

      if (response.status === 401) {
        expireSession()
        return
      }

      if (!response.ok) {
        throw new Error(
          await getErrorMessage(
            response,
            'Не удалось очистить библиотеки карточек.',
          ),
        )
      }

      window.location.reload()
    } catch (err) {
      setError(err.message)
    } finally {
      setClearingCardLibraries(false)
    }
  }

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

  async function handleUpdateCard(cardId, updatedData) {
    setUpdatingCardId(cardId)
    setError('')
    setNotice('')

    try {
      const response = await fetch(
        `/api/character-cards/${cardId}`,
        {
          method: 'PUT',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify(updatedData),
        },
      )

      if (response.status === 401) {
        expireSession()
        return false
      }

      if (!response.ok) {
        throw new Error(
          await getErrorMessage(
            response,
            'Не удалось обновить карточку.',
          ),
        )
      }

      const updatedCard = await response.json()

      setCards((previous) =>
        previous.map((card) =>
          card.id === cardId ? updatedCard : card,
        ),
      )

      setNotice(
        `Карточка «${updatedCard.label}» успешно обновлена. ` +
        'Существующие партии сохранены.',
      )

      return true
    } catch (err) {
      setError(err.message)
      return false
    } finally {
      setUpdatingCardId(null)
    }
  }


function handleExportCards() {
  downloadJsonFile(
    'bunker-character-cards.json',
    {
      format: 'local-bunker-game.character-cards',
      version: 2,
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
      ![1, 2].includes(importData?.version) ||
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
      <AdminLoginScreen
        password={password}
        onPasswordChange={setPassword}
        loginError={loginError}
        loginLoading={loginLoading}
        onSubmit={handleLogin}
      />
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
            Карточки персонажей
          </button>

          <button
            type="button"
            className={activeSection === 'actionCards' ? 'active' : ''}
            onClick={() => setActiveSection('actionCards')}
          >
            Карточки особого действия
          </button>

          <button
            type="button"
            className={activeSection === 'worldCards' ? 'active' : ''}
            onClick={() => setActiveSection('worldCards')}
          >
            События и помещения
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
          <button
            type="button"
            className="button button-danger button-small"
            onClick={handleClearCardLibraries}
            disabled={clearingCardLibraries}
          >
            {clearingCardLibraries
              ? 'Очистка...'
              : 'Удалить все карты'}
          </button>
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
                  ? 'Библиотека карточек персонажей'
                  : activeSection === 'actionCards'
                    ? 'Библиотека карточек особого действия'
                    : activeSection === 'worldCards'
                      ? 'Библиотеки событий и помещений'
                      : 'Управление играми'}
              </h1>

              <p className="muted">
                {activeSection === 'cards'
                  ? 'Создавайте и редактируйте карточки персонажей.'
                  : activeSection === 'actionCards'
                    ? 'Создавайте и редактируйте шаблоны особых действий.'
                    : activeSection === 'worldCards'
                      ? 'Создавайте и редактируйте карты событий и помещений.'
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
          <CharacterCardsSection
            cards={cards}
            cardsLoading={cardsLoading}
            importingCards={importingCards}
            cardImportInputRef={cardImportInputRef}
            formData={formData}
            onFormChange={handleFormChange}
            saving={saving}
            onCreateCard={handleCreateCard}
            onExportCards={handleExportCards}
            onImportCards={handleImportCards}
            deletingId={deletingId}
            onDeleteCard={handleDeleteCard}
            updatingCardId={updatingCardId}
            onUpdateCard={handleUpdateCard}
          />
        ) : activeSection === 'actionCards' ? (
          <ActionCardTemplatesSection
            token={token}
            onSessionExpired={expireSession}
          />
        ) : activeSection === 'worldCards' ? (
          <WorldCardTemplatesSection
            token={token}
            onSessionExpired={expireSession}
          />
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
