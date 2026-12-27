import { Component, type ErrorInfo, type ReactNode } from 'react';
import { errorMessage } from '../services/backend';
import { Icon } from './ui/Icon';

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  error: Error | null;
}

/**
 * Barrera global de errores de render: evita una pantalla en blanco y ofrece
 * recargar la aplicación. Los errores de queries/mutaciones no llegan aquí
 * (TanStack Query los expone como estado).
 */
export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('Error no controlado en la UI:', error, info.componentStack);
  }

  render(): ReactNode {
    if (this.state.error === null) {
      return this.props.children;
    }
    return (
      <div className="empty-state" role="alert">
        <span className="empty-state__icon" aria-hidden="true">
          <Icon name="alert-triangle" size={28} />
        </span>
        <h1 className="empty-state__title">Algo salió mal</h1>
        <p className="empty-state__description">{errorMessage(this.state.error)}</p>
        <div className="empty-state__action">
          <button
            type="button"
            className="btn btn--primary btn--md"
            onClick={() => window.location.reload()}
          >
            Recargar
          </button>
        </div>
      </div>
    );
  }
}
