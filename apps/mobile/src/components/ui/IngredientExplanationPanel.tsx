import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import type {
  IngredientExplanation,
  IngredientKind,
  NutritiousVerdict,
  ProductExplanation,
} from '../../../../../packages/shared/src/explanation';
import { colors, radius, spacing } from '../../styles/theme';

interface IngredientExplanationPanelProps {
  explanation?: ProductExplanation | null;
}

const VERDICT_META: Record<NutritiousVerdict, { label: string; fg: string; bg: string }> = {
  nutritivo: { label: 'Nutritivo', fg: colors.ok, bg: colors.okSoft },
  moderado: { label: 'Moderado', fg: colors.warn, bg: colors.warnSoft },
  poco_nutritivo: { label: 'Poco nutritivo', fg: colors.bad, bg: colors.badSoft },
};

const KIND_LABELS: Record<IngredientKind, string> = {
  alimento: 'Alimento',
  nutriente: 'Nutriente',
  ingrediente_culinario: 'Culinario',
  aditivo: 'Aditivo',
  colorante: 'Colorante',
  conservante: 'Conservante',
  edulcorante: 'Edulcorante',
  emulsionante: 'Emulsionante',
  riesgoso: 'Riesgoso',
};

function ingredientColors(item: IngredientExplanation): { fg: string; bg: string } {
  if (item.is_nutritious === true) return { fg: colors.ok, bg: colors.okSoft };
  if (
    item.kind === 'riesgoso' ||
    item.kind === 'colorante' ||
    item.kind === 'conservante' ||
    item.kind === 'edulcorante'
  ) {
    return { fg: colors.bad, bg: colors.badSoft };
  }
  return { fg: colors.warn, bg: colors.warnSoft };
}

export function IngredientExplanationPanel({
  explanation,
}: IngredientExplanationPanelProps): JSX.Element | null {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  if (!explanation) return null;

  const verdict = VERDICT_META[explanation.is_nutritious_verdict];

  const toggleItem = (key: string) => {
    setExpanded((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  return (
    <View style={styles.container} accessibilityLabel="Explicación de ingredientes">
      <View style={styles.header}>
        <View style={styles.headerCopy}>
          <Text style={styles.title}>¿Por qué es así este producto?</Text>
          <Text style={styles.productName}>{explanation.product_name}</Text>
        </View>
        <View style={[styles.pill, { backgroundColor: verdict.bg }]}>
          <Text style={[styles.pillText, { color: verdict.fg }]}>{verdict.label}</Text>
        </View>
      </View>

      <Text style={styles.summary}>{explanation.summary}</Text>

      {explanation.allergen_alerts.length > 0 ? (
        <View
          style={styles.allergyBanner}
          accessibilityRole="alert"
          accessibilityLabel="Cuidados por alergias"
        >
          <View style={styles.allergyHeader}>
            <Text style={styles.allergyTitle}>Cuidados por alergias</Text>
            <View style={[styles.pill, { backgroundColor: colors.surface }]}>
              <Text style={[styles.pillText, { color: colors.bad }]}>
                {explanation.allergen_alerts.length}{' '}
                {explanation.allergen_alerts.length === 1 ? 'alérgeno' : 'alérgenos'}
              </Text>
            </View>
          </View>
          {explanation.allergen_alerts.map((alert) => (
            <View key={alert.allergen} style={styles.allergyItem}>
              <Text style={styles.allergyLabel}>{alert.label}</Text>
              <Text style={styles.allergyTrigger}>
                Detectado en: {alert.triggered_by.join(', ')}
              </Text>
              {alert.precautions.map((tip) => (
                <Text key={tip} style={styles.bulletText}>
                  • {tip}
                </Text>
              ))}
            </View>
          ))}
        </View>
      ) : null}

      {explanation.positive_factors.length > 0 ? (
        <View style={styles.factorBoxOk}>
          <Text style={styles.factorTitleOk}>Factores positivos</Text>
          {explanation.positive_factors.map((factor) => (
            <Text key={factor} style={styles.bulletText}>
              • {factor}
            </Text>
          ))}
        </View>
      ) : null}

      {explanation.negative_factors.length > 0 ? (
        <View style={styles.factorBoxBad}>
          <Text style={styles.factorTitleBad}>Factores a vigilar</Text>
          {explanation.negative_factors.map((factor) => (
            <Text key={factor} style={styles.bulletText}>
              • {factor}
            </Text>
          ))}
        </View>
      ) : null}

      {explanation.ingredient_explanations.length > 0 ? (
        <View style={styles.ingredientsSection}>
          <Text style={styles.sectionTitle}>Detalle por ingrediente</Text>
          {explanation.ingredient_explanations.map((item, index) => {
            const key = `${item.raw_name}-${index}`;
            const isOpen = Boolean(expanded[key]);
            const palette = ingredientColors(item);
            return (
              <View key={key} style={styles.ingredientCard}>
                <Pressable
                  onPress={() => toggleItem(key)}
                  style={styles.ingredientHeader}
                  accessibilityRole="button"
                  accessibilityState={{ expanded: isOpen }}
                  accessibilityLabel={`${item.raw_name}, ${KIND_LABELS[item.kind]}`}
                >
                  <Text style={styles.ingredientName}>{item.raw_name}</Text>
                  <View style={[styles.pill, { backgroundColor: palette.bg }]}>
                    <Text style={[styles.pillText, { color: palette.fg }]}>
                      {KIND_LABELS[item.kind]}
                    </Text>
                  </View>
                </Pressable>
                {isOpen ? (
                  <View style={styles.ingredientBody}>
                    {item.canonical_name &&
                    item.canonical_name.toLowerCase() !== item.raw_name.toLowerCase() ? (
                      <Text style={styles.metaText}>Referencia: {item.canonical_name}</Text>
                    ) : null}
                    <Text style={styles.detailText}>
                      <Text style={styles.bold}>Aporte nutricional: </Text>
                      {item.nutritional_value}
                    </Text>
                    <Text style={styles.detailText}>
                      <Text style={styles.bold}>Explicación: </Text>
                      {item.why_explanation}
                    </Text>
                    <Text style={styles.detailText}>
                      <Text style={styles.bold}>Efectos en la salud: </Text>
                      {item.health_effects}
                    </Text>
                    {item.allergy_precautions.map((tip) => (
                      <Text key={tip} style={styles.allergyPrecautionInline}>
                        • {tip}
                      </Text>
                    ))}
                    <Text style={styles.sourceText}>Fuente: {item.source}</Text>
                  </View>
                ) : null}
              </View>
            );
          })}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.lg,
    gap: spacing.md,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  headerCopy: { flex: 1, gap: 2 },
  title: { fontSize: 16, fontWeight: '700', color: colors.text },
  productName: { fontSize: 13, color: colors.textMuted },
  summary: { fontSize: 14, color: colors.text, lineHeight: 20 },
  pill: {
    borderRadius: 999,
    paddingHorizontal: spacing.sm,
    paddingVertical: 4,
    alignSelf: 'flex-start',
  },
  pillText: { fontSize: 11, fontWeight: '700' },
  allergyBanner: {
    backgroundColor: colors.badSoft,
    borderColor: colors.bad,
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
    gap: spacing.sm,
  },
  allergyHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  allergyTitle: { fontSize: 14, fontWeight: '700', color: colors.bad },
  allergyItem: { gap: 2 },
  allergyLabel: { fontSize: 13, fontWeight: '700', color: colors.text },
  allergyTrigger: { fontSize: 12, color: colors.textMuted },
  factorBoxOk: {
    backgroundColor: colors.okSoft,
    borderRadius: radius.sm,
    padding: spacing.md,
    gap: spacing.xs,
  },
  factorTitleOk: { fontSize: 13, fontWeight: '700', color: colors.ok },
  factorBoxBad: {
    backgroundColor: colors.warnSoft,
    borderRadius: radius.sm,
    padding: spacing.md,
    gap: spacing.xs,
  },
  factorTitleBad: { fontSize: 13, fontWeight: '700', color: colors.warn },
  bulletText: { fontSize: 13, color: colors.text, lineHeight: 18 },
  ingredientsSection: { gap: spacing.sm },
  sectionTitle: { fontSize: 14, fontWeight: '700', color: colors.text },
  ingredientCard: {
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
    gap: spacing.sm,
  },
  ingredientHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  ingredientName: { flex: 1, fontSize: 14, fontWeight: '600', color: colors.text },
  ingredientBody: { gap: spacing.xs },
  metaText: { fontSize: 12, color: colors.textMuted },
  detailText: { fontSize: 13, color: colors.text, lineHeight: 19 },
  bold: { fontWeight: '700' },
  allergyPrecautionInline: { fontSize: 12, color: colors.bad, lineHeight: 17 },
  sourceText: { fontSize: 11, color: colors.textMuted, marginTop: spacing.xs },
});

export default IngredientExplanationPanel;
