import { StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Button } from '../../src/components/ui/Button';
import { Card } from '../../src/components/ui/Card';
import { Avatar } from '../../src/components/ui/Avatar';
import { useAuth } from '../../src/hooks/useAuth';
import { colors, spacing } from '../../src/styles/theme';

/**
 * Perfil: datos de /auth/me (con el avatar derivado del username) y logout.
 * Espejo móvil del ProfilePage del web.
 */

export default function ProfilePage(): JSX.Element {
  const { user, logout } = useAuth();

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <View style={styles.container}>
        <Text style={styles.title}>Perfil</Text>
        <Card>
          <View style={styles.row}>
            {user !== null ? <Avatar username={user.username} size={56} /> : null}
            <View style={styles.userInfo}>
              <Text style={styles.username}>{user?.username}</Text>
              <Text style={styles.email}>{user?.email}</Text>
            </View>
          </View>
        </Card>
        <Button title="Cerrar sesión" variant="danger" onPress={() => void logout()} style={styles.logout} />
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.bg },
  container: { padding: spacing.xl, gap: spacing.lg },
  title: { fontSize: 22, fontWeight: '700', color: colors.text },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.lg },
  userInfo: { gap: 2 },
  username: { fontSize: 18, fontWeight: '700', color: colors.text },
  email: { fontSize: 14, color: colors.textMuted },
  logout: { marginTop: spacing.xl },
});
