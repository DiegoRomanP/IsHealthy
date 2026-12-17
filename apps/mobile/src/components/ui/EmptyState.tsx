import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';
import { colors } from '../../styles/theme';
import { Button } from './Button';

/** Estado vacío con emoji + título + descripción + acción opcional. */

interface EmptyStateProps {
  emoji: string;
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
}

export function EmptyState({ emoji, title, description, actionLabel, onAction }: EmptyStateProps): JSX.Element {
  return (
    <View style={styles.wrapper}>
      <Text style={styles.emoji}>{emoji}</Text>
      <Text style={styles.title}>{title}</Text>
      <Text style={styles.description}>{description}</Text>
      {actionLabel !== undefined && onAction !== undefined ? (
        <Button title={actionLabel} variant="secondary" onPress={onAction} style={styles.action} />
      ) : null}
    </View>
  );
}

/** Spinner centrado para pantallas en carga. */
export function PageSpinner(): JSX.Element {
  return (
    <View style={styles.pageSpinner}>
      <ActivityIndicator color={colors.primary} size="large" />
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: {
    alignItems: 'center',
    padding: 32,
    gap: 8,
  },
  emoji: { fontSize: 40 },
  title: { fontSize: 17, fontWeight: '600', color: colors.text, textAlign: 'center' },
  description: { fontSize: 14, color: colors.textMuted, textAlign: 'center' },
  action: { marginTop: 8 },
  pageSpinner: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 32 },
});
