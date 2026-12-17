import { useEffect, type ReactNode } from 'react';
import { router } from 'expo-router';
import { useAuth } from '../hooks/useAuth';
import { PageSpinner } from '../components/ui/EmptyState';

/**
 * Guards de navegación — equivalente mobile de RequireAuth/RequireAnon del web:
 * loading → spinner; sesión incorrecta → redirect con router.replace.
 */

export function RequireAuth({ children }: { children: ReactNode }): JSX.Element {
  const { status } = useAuth();

  useEffect(() => {
    if (status === 'anonymous') router.replace('/(auth)/login');
  }, [status]);

  if (status !== 'authenticated') return <PageSpinner />;
  return <>{children}</>;
}

export function RequireAnon({ children }: { children: ReactNode }): JSX.Element {
  const { status } = useAuth();

  useEffect(() => {
    if (status === 'authenticated') router.replace('/(tabs)');
  }, [status]);

  if (status !== 'anonymous') return <PageSpinner />;
  return <>{children}</>;
}
