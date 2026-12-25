import { useEffect, type ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';
import { router } from 'expo-router';
import { useAuth } from '../hooks/useAuth';
import { Button } from './ui/Button';
import { EmptyState, PageSpinner } from './ui/EmptyState';
import { colors, spacing } from '../styles/theme';

/**
 * Guards de navegación — equivalente mobile de RequireAuth/RequireAnon del web:
 * loading → spinner; sesión incorrecta → redirect con router.replace; fallo de
 * /auth/me no-401 → estado de error con reintento o cierre de sesión (sin
 * redirigir a login ni perder la sesión).
 */

export function RequireAuth({ children }: { children: ReactNode }): JSX.Element {
  const { status, error, retry, logout } = useAuth();

  useEffect(() => {
    if (status === 'anonymous') router.replace('/(auth)/login');
  }, [status]);

  if (status === 'error') {
    return <AuthErrorView message={error} onRetry={retry} onLogout={logout} />;
  }
  if (status !== 'authenticated') return <PageSpinner />;
  return <>{children}</>;
}

export function RequireAnon({ children }: { children: ReactNode }): JSX.Element {
  const { status, error, retry, logout } = useAuth();

  useEffect(() => {
    if (status === 'authenticated') router.replace('/(tabs)');
  }, [status]);

  if (status === 'error') {
    return <AuthErrorView message={error} onRetry={retry} onLogout={logout} />;
  }
  if (status !== 'anonymous') return <PageSpinner />;
  return <>{children}</>;
}

function AuthErrorView({
  message,
  onRetry,
  onLogout,
}: {
  message: string | null;
  onRetry: () => void;
  onLogout: () => Promise<void>;
}): JSX.Element {
  return (
    <View style={styles.errorWrap}>
      <EmptyState
        emoji="⚠️"
        title="No pudimos validar tu sesión"
        description={message ?? 'Error de conexión'}
        actionLabel="Reintentar"
        onAction={onRetry}
      />
      <Button title="Cerrar sesión" variant="ghost" onPress={() => void onLogout()} />
    </View>
  );
}

const styles = StyleSheet.create({
  errorWrap: {
    flex: 1,
    backgroundColor: colors.bg,
    alignItems: 'center',
    justifyContent: 'center',
    padding: spacing.xl,
  },
});
