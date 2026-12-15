export default function AdminLoginScreen({
  password,
  onPasswordChange,
  loginError,
  loginLoading,
  onSubmit,
}) {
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

          <form onSubmit={onSubmit} className="login-form">
            <label htmlFor="admin-password">Пароль</label>

            <input
              id="admin-password"
              type="password"
              value={password}
              onChange={(event) => onPasswordChange(event.target.value)}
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
