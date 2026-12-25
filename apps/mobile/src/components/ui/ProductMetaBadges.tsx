import { StyleSheet, Text, View } from 'react-native';
import { novaMeta, verificationStatusMeta } from '../../lib/labels';
import type { VerificationStatus } from '../../services/schemas';
import { colors, spacing } from '../../styles/theme';

interface ProductMetaBadgesProps {
  novaGroup?: number | null;
  verificationStatus?: VerificationStatus;
}

export function ProductMetaBadges({
  novaGroup,
  verificationStatus,
}: ProductMetaBadgesProps): JSX.Element | null {
  if (novaGroup == null && verificationStatus === undefined) return null;

  const nova = novaGroup != null ? novaMeta(novaGroup) : null;
  const verification =
    verificationStatus !== undefined ? verificationStatusMeta[verificationStatus] : null;

  return (
    <View style={styles.row}>
      {nova !== null ? (
        <View style={[styles.pill, { backgroundColor: nova.bg }]}>
          <Text style={[styles.pillText, { color: nova.fg }]}>{nova.label}</Text>
        </View>
      ) : null}
      {verification !== null ? (
        <View style={[styles.pill, { backgroundColor: verification.bg }]}>
          <Text style={[styles.pillText, { color: verification.fg }]}>{verification.label}</Text>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'center',
    gap: spacing.sm,
  },
  pill: {
    borderRadius: 999,
    borderWidth: 1,
    borderColor: colors.border,
    paddingHorizontal: spacing.md,
    paddingVertical: 4,
  },
  pillText: { fontSize: 12, fontWeight: '600' },
});
