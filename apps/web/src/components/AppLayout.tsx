import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import { Button } from './ui';

/**
 * Layout de la app (tras autenticar): header sticky con navegación
 * Feed / Analizar / Publicar / Productos, chip de perfil y cierre de sesión.
 */
export function AppLayout(): JSX.Element {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  function handleLogout(): void {
    logout();
    navigate('/login', { replace: true });
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="app-header__inner">
          <NavLink to="/" className="app-logo">
            🥗 IsFitNess
          </NavLink>
          <nav className="app-nav" aria-label="Principal">
            <NavLink to="/" end className="app-nav__link">
              <span aria-hidden="true">🏠</span>
              <span className="app-nav__label">Feed</span>
            </NavLink>
            <NavLink to="/analyze" className="app-nav__link">
              <span aria-hidden="true">📷</span>
              <span className="app-nav__label">Analizar</span>
            </NavLink>
            <NavLink to="/compose" className="app-nav__link">
              <span aria-hidden="true">✍️</span>
              <span className="app-nav__label">Publicar</span>
            </NavLink>
            <NavLink to="/products" className="app-nav__link">
              <span aria-hidden="true">🔎</span>
              <span className="app-nav__label">Productos</span>
            </NavLink>
          </nav>
          <div className="app-user">
            {user !== null ? (
              <Link to="/profile" className="app-username" aria-label="Ver perfil">
                @{user.username}
              </Link>
            ) : null}
            <Button variant="ghost" size="sm" onClick={handleLogout}>
              Salir
            </Button>
          </div>
        </div>
      </header>
      <main className="app-main">
        <Outlet />
      </main>
    </div>
  );
}
