import { Stack } from 'expo-router';
import { RequireAnon } from '../../src/components/guards';

/** Grupo (auth): solo visible sin sesión (guard análogo a RequireAnon del web). */
export default function AuthLayout(): JSX.Element {
  return (
    <RequireAnon>
      <Stack screenOptions={{ headerShown: false }} />
    </RequireAnon>
  );
}
