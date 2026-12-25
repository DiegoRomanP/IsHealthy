import { Tabs } from 'expo-router';
import { StyleSheet, Text } from 'react-native';
import { RequireAuth } from '../../src/components/guards';
import { colors } from '../../src/styles/theme';

/** Tabs autenticados: Feed / Analizar / Productos / Perfil (guard RequireAuth). */
export default function TabsLayout(): JSX.Element {
  return (
    <RequireAuth>
      <Tabs
        screenOptions={{
          headerShown: false,
          tabBarActiveTintColor: colors.primary,
          tabBarInactiveTintColor: colors.textMuted,
          tabBarStyle: styles.tabBar,
        }}
      >
        <Tabs.Screen name="index" options={{ title: 'Feed', tabBarIcon: TabIcon('🥗') }} />
        <Tabs.Screen name="analyze" options={{ title: 'Analizar', tabBarIcon: TabIcon('📷') }} />
        <Tabs.Screen name="products" options={{ title: 'Productos', tabBarIcon: TabIcon('🔎') }} />
        <Tabs.Screen name="profile" options={{ title: 'Perfil', tabBarIcon: TabIcon('👤') }} />
      </Tabs>
    </RequireAuth>
  );
}

/** Icono de tab en texto (emoji) — la app no usa icon-font externos. */
function TabIcon(emoji: string) {
  return function RenderTabIcon(): JSX.Element {
    return <Text style={styles.tabIcon}>{emoji}</Text>;
  };
}

const styles = StyleSheet.create({
  tabBar: { backgroundColor: colors.surface, borderColor: colors.border },
  tabIcon: { fontSize: 20 },
});
