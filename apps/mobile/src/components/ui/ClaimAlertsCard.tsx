import { StyleSheet, Text, View } from 'react-native';
import { claimSeverityMeta } from '../../lib/labels';
import type { ClaimAlert } from '../../services/schemas';
import { colors, radius, spacing } from '../../styles/theme';

interface ClaimAlertsCardProps {
  alerts: ClaimAlert[];
}

export function ClaimAlertsCard({ alerts }: ClaimAlertsCardProps): JSX.Element | null {
  if (alerts.length === 0) return null;

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Alertas de Etiquetado Engañoso</Text>
      {alerts.map((alert, index) => {
        const severity = claimSeverityMeta[alert.severity];
        return (
          <View key={`${alert.code}-${index}`} style={styles.card}>
            <View style={styles.header}>
              <Text style={styles.claim}>{alert.claim_detected}</Text>
              <View style={[styles.severityPill, { backgroundColor: severity.bg }]}>
                <Text style={[styles.severityText, { color: severity.fg }]}>{severity.label}</Text>
              </View>
            </View>
            <Text style={styles.explanation}>{alert.explanation}</Text>
            {alert.evidence.length > 0 ? (
              <View style={styles.evidenceRow}>
                {alert.evidence.map((item, idx) => (
                  <View key={`${item}-${idx}`} style={styles.evidenceTag}>
                    <Text style={styles.evidenceText}>{item}</Text>
                  </View>
                ))}
              </View>
            ) : null}
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: spacing.sm },
  title: { fontSize: 15, fontWeight: '700', color: colors.bad },
  card: {
    backgroundColor: colors.badSoft,
    borderColor: colors.bad,
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
    gap: spacing.sm,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  claim: { flex: 1, fontSize: 14, fontWeight: '700', color: colors.text },
  severityPill: {
    borderRadius: 999,
    paddingHorizontal: spacing.sm,
    paddingVertical: 3,
    borderWidth: 1,
    borderColor: colors.border,
  },
  severityText: { fontSize: 11, fontWeight: '700' },
  explanation: { fontSize: 13, color: colors.text, lineHeight: 19 },
  evidenceRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  evidenceTag: {
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: 999,
    paddingHorizontal: spacing.sm,
    paddingVertical: 2,
  },
  evidenceText: { fontSize: 11, fontWeight: '600', color: colors.bad },
});
