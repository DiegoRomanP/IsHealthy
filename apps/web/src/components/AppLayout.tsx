import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import { Avatar, Button, Icon } from './ui';

export function AppLayout(): JSX.Element {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  function handleLogout(): void {
    logout();
    navigate('/login', { replace: true });
  }

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">
        Saltar al contenido principal
      </a>
      <header className="app-header">
        <div className="app-header__inner">
          <NavLink to="/" className="app-logo">
            <Icon name="brand" size={22} className="app-logo__icon" />
            <span>IsFitNess</span>
          </NavLink>
          <nav className="app-nav" aria-label="Principal">
            <NavLink to="/" end className="app-nav__link">
              <Icon name="home" size={18} />
              <span className="app-nav__label">Feed</span>
            </NavLink>
            <NavLink to="/analyze" className="app-nav__link">
              <Icon name="scan" size={18} />
              <span className="app-nav__label">Analizar</span>
            </NavLink>
            <NavLink to="/compose" className="app-nav__link">
              <Icon name="plus-square" size={18} />
              <span className="app-nav__label">Publicar</span>
            </NavLink>
            <NavLink to="/products" className="app-nav__link">
              <Icon name="search" size={18} />
              <span className="app-nav__label">Productos</span>
            </NavLink>
          </nav>
          <div className="app-user">
            {user !== null ? (
              <Link to="/profile" className="app-username" aria-label={`Ver perfil de @${user.username}`}>
                <Avatar username={user.username} size="sm" />
                <span className="app-username__text">@{user.username}</span>
              </Link>
            ) : null}
            <Button variant="ghost" size="sm" onClick={handleLogout} className="app-logout-btn">
              <Icon name="logout" size={16} />
              <span>Salir</span>
            </Button>
          </div>
        </div>
      </header>
      <main id="main-content" className="app-main" tabIndex={-1}>
        <Outlet />
      </main>
      <nav className="bottom-nav" aria-label="Navegación principal móvil">
        <NavLink to="/" end className="bottom-nav__link">
          <Icon name="home" size={20} />
          <span className="bottom-nav__label">Feed</span>
        </NavLink>
        <NavLink to="/analyze" className="bottom-nav__link">
          <Icon name="scan" size={20} />
          <span className="bottom-nav__label">Analizar</span>
        </NavLink>
        <NavLink to="/compose" className="bottom-nav__link">
          <Icon name="plus-square" size={20} />
          <span className="bottom-nav__label">Publicar</span>
        </NavLink>
        <NavLink to="/products" className="bottom-nav__link">
          <Icon name="search" size={20} />
          <span className="bottom-nav__label">Productos</span>
        </NavLink>
        <NavLink to="/profile" className="bottom-nav__link">
          <Icon name="user" size={20} />
          <span className="bottom-nav__label">Perfil</span>
        </NavLink>
      </nav>
    </div>
  );
}
