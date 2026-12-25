import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { SafeAreaView } from 'react-native-safe-area-context';
import { RequireAuth } from '../../src/components/guards';
import { EmptyState, PageSpinner } from '../../src/components/ui/EmptyState';
import { ScoreGauge } from '../../src/components/ui/ScoreGauge';
import { useProduct } from '../../src/features/products/hooks';
import { timeAgo } from '../../src/lib/format';
import { classificationLabels } from '../../src/lib/score';
import { ApiError, errorMessage } from '../../src/services/backend';
import { colors, radius, spacing } from '../../src/styles/theme';

/**
 * Detalle de producto (GET /products/{id}): score, nutrición y advertencias.
 */
export default function ProductDetailPage(): JSX.Element {
  const { id } = useLocalSearchParams<{ id: string }>();
  const productId = typeof id === 'string' ? id : '';
  return (
    <RequireAuth>
      {productId !== '' ? <ProductDetailBody productId={productId} /> : <PageSpinner />}
    </RequireAuth>
  );
}

function ProductDetailBody({ productId }: { productId: string }): JSX.Element {
  const product = useProduct(productId);

  if (product.isPending) return <PageSpinner />;

  if (product.isError || product.data === undefined) {
    return (
      <SafeAreaView style={styles.safe}>
        <BackBar />
        <EmptyState
          emoji="🔍"
          title="Producto no encontrado"
          description={product.error instanceof ApiError ? errorMessage(product.error) : 'Error de conexión'}
          actionLabel="Volver"
          onAction={() => router.back()}
        />
      </SafeAreaView>
    );
  }

  const detail = product.data.product;
  const nutrition = detail.nutrition;

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView contentContainerStyle={styles.scroll}>
        <BackBar />
        <Text style={styles.title}>{detail.name}</Text>
        {detail.brand !== null ? <Text style={styles.brand}>{detail.brand}</Text> : null}

        <View style={styles.head}>
          {detail.score !== null ? (
            <ScoreGauge
              score={detail.score}
              label={detail.classification !== null ? classificationLabels[detail.classification] : undefined}
            />
          ) : (
            <Text style={styles.noScore}>Este producto aún no tiene un score calculado.</Text>
          )}
          <Text style={styles.meta}>
            Analizado {detail.analysis_count} {detail.analysis_count === 1 ? 'vez' : 'veces'} · {timeAgo(detail.created_at)}
          </Text>
        </View>

        <Text style={styles.sectionTitle}>Nutrición (por porción)</Text>
        {nutrition !== null ? (
          <View style={styles.nutritionGrid}>
            <NutritionRow label="Porción" value={nutritionValue(nutrition.serving_size, '')} />
            <NutritionRow label="Calorías" value={nutritionValue(nutrition.calories_kcal, 'kcal')} />
            <NutritionRow label="Azúcares" value={nutritionValue(nutrition.sugars_g, 'g')} />
            <NutritionRow label="Azúcares añadidos" value={nutritionValue(nutrition.added_sugars_g, 'g')} />
            <NutritionRow label="Sodio" value={nutritionValue(nutrition.sodium_mg, 'mg')} />
            <NutritionRow label="Grasas saturadas" value={nutritionValue(nutrition.saturated_fat_g, 'g')} />
            <NutritionRow label="Fibra" value={nutritionValue(nutrition.fiber_g, 'g')} />
            <NutritionRow label="Proteína" value={nutritionValue(nutrition.protein_g, 'g')} />
          </View>
        ) : (
          <Text style={styles.muted}>Sin información nutricional declarada.</Text>
        )}

        {detail.warnings.length > 0 ? (
          <>
            <Text style={styles.sectionTitle}>Advertencias</Text>
            {detail.warnings.map((warning, index) => (
              <View key={`${warning.type}-${warning.code}-${index}`} style={styles.warningRow}>
                <Text style={styles.warningText}>⚠️ {warning.message}</Text>
              </View>
            ))}
          </>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

function BackBar(): JSX.Element {
  return (
    <View style={styles.backBar}>
      <Pressable onPress={() => router.back()} accessibilityRole="button" accessibilityLabel="Volver">
        <Text style={styles.back}>← Volver</Text>
      </Pressable>
    </View>
  );
}

/** null = valor no declarado por el fabricante (contrato v1) → 'no declarado'. */
function nutritionValue(value: number | string | null, unit: string): string {
  return value === null ? 'no declarado' : `${value}${unit === '' ? '' : ` ${unit}`}`;
}

function NutritionRow({ label, value }: { label: string; value: string }): JSX.Element {
  return (
    <View style={styles.nutritionRow}>
      <Text style={styles.nutritionLabel}>{label}</Text>
      <Text style={styles.nutritionValue}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.bg },
  scroll: { paddingBottom: 48 },
  backBar: { paddingHorizontal: spacing.lg, paddingVertical: spacing.md },
  back: { color: colors.primary, fontSize: 15, fontWeight: '600' },
  title: { fontSize: 22, fontWeight: '700', color: colors.text, paddingHorizontal: spacing.xl },
  brand: { fontSize: 15, color: colors.textMuted, paddingHorizontal: spacing.xl, marginTop: 2 },
  head: { alignItems: 'center', gap: spacing.sm, paddingVertical: spacing.lg },
  noScore: { fontSize: 14, color: colors.textMuted, textAlign: 'center', paddingHorizontal: spacing.xl },
  meta: { fontSize: 12, color: colors.textMuted },
  sectionTitle: {
    fontSize: 15,
    fontWeight: '700',
    color: colors.text,
    paddingHorizontal: spacing.xl,
    marginTop: spacing.md,
    marginBottom: spacing.sm,
  },
  nutritionGrid: {
    marginHorizontal: spacing.xl,
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.sm,
  },
  nutritionRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingHorizontal: spacing.md,
    paddingVertical: 8,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.border,
  },
  nutritionLabel: { color: colors.textMuted, fontSize: 13 },
  nutritionValue: { color: colors.text, fontSize: 13, fontWeight: '600' },
  muted: { fontSize: 14, color: colors.textMuted, paddingHorizontal: spacing.xl },
  warningRow: {
    marginHorizontal: spacing.xl,
    marginBottom: spacing.sm,
    backgroundColor: colors.warnSoft,
    borderRadius: radius.sm,
    padding: spacing.md,
  },
  warningText: { color: colors.warn, fontSize: 13 },
});
