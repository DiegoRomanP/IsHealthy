import { StyleSheet, Text, View } from 'react-native';
import { colors, spacing } from '../../styles/theme';
import { scoreTone } from '../../lib/score';

/**
 * Pill de score con label de clasificación — espejo del ScoreBadge del web
 * (mismos tonos: verde ≥70, ámbar 40-69, rojo <40).
 */

interface ScoreBadgeProps {
  score: number;
  classification?: string;
  size?: 'sm' | 'md';
}

const toneColors: Record<ReturnType<typeof scoreTone>, { fg: string; bg: string }> = {
  ok: { fg: colors.ok, bg: colors.okSoft },
  warn: { fg: colors.warn, bg: colors.warnSoft },
  bad: { fg: colors.bad, bg: colors.badSoft },
};

export function ScoreBadge({ score, classification, size = 'md' }: ScoreBadgeProps): JSX.Element {
  const { fg, bg } = toneColors[scoreTone(score)];
  const small = size === 'sm';
  return (
    <View
      style={[styles.badge, { backgroundColor: bg }, small && styles.badgeSm]}
      accessibilityLabel={`Score ${score}${classification ? `, ${classification}` : ''}`}
    >
      <Text style={[styles.score, { color: fg }, small && styles.scoreSm]}>{score}</Text>
      {classification ? <Text style={[styles.label, { color: fg }, small && styles.labelSm]}>{classification}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  badge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: 6,
    borderRadius: 999,
    alignSelf: 'flex-start',
  },
  badgeSm: { paddingHorizontal: spacing.sm, paddingVertical: 3 },
  score: { fontSize: 16, fontWeight: '700' },
  scoreSm: { fontSize: 13 },
  label: { fontSize: 13, fontWeight: '600' },
  labelSm: { fontSize: 11 },
});
