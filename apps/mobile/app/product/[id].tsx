import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { SafeAreaView } from 'react-native-safe-area-context';
import { RequireAuth } from '../../src/components/guards';
import { ClaimAlertsCard } from '../../src/components/ui/ClaimAlertsCard';
import { EmptyState, PageSpinner } from '../../src/components/ui/EmptyState';
import { ProductMetaBadges } from '../../src/components/ui/ProductMetaBadges';
import { ScoreBadge } from '../../src/components/ui/ScoreBadge';
import { ScoreGauge } from '../../src/components/ui/ScoreGauge';
import {
  useProduct,
  useProductAlternatives,
  useVerifyProduct,
} from '../../src/features/products/hooks';
import { timeAgo } from '../../src/lib/format';
import { verificationStatusMeta, verificationVerdictLabels } from '../../src/lib/labels';
import { classificationLabels } from '../../src/lib/score';
import { ApiError, errorMessage } from '../../src/services/backend';
import type { VerificationSummary, VerificationVerdict } from '../../src/services/schemas';
import { colors, radius, spacing } from '../../src/styles/theme';

const VERDICT_OPTIONS: VerificationVerdict[] = [
  'confirm',
  'dispute_ocr',
  'dispute_formula_changed',
  'wrong_product',
];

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
  const alternatives = useProductAlternatives(productId, 6);
  const verify = useVerifyProduct(productId);
  const [summary, setSummary] = useState<VerificationSummary | null>(null);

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
  const claimAlerts = detail.claim_alerts ?? [];
  const activeStatus = summary?.status ?? detail.verification_status;
  const alternativeList = alternatives.data?.alternatives ?? [];

  const handleVote = (verdict: VerificationVerdict): void => {
    verify.mutate(
      { verdict },
      {
        onSuccess: (nextSummary) => setSummary(nextSummary),
      },
    );
  };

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
              label={
                detail.classification !== null
                  ? classificationLabels[detail.classification]
                  : undefined
              }
            />
          ) : (
            <Text style={styles.noScore}>Este producto aún no tiene un score calculado.</Text>
          )}
          <ProductMetaBadges
            novaGroup={detail.nova_group}
            verificationStatus={activeStatus}
          />
          <Text style={styles.meta}>
            Analizado {detail.analysis_count} {detail.analysis_count === 1 ? 'vez' : 'veces'} ·{' '}
            {timeAgo(detail.created_at)}
          </Text>
        </View>

        {claimAlerts.length > 0 ? (
          <View style={styles.sectionBlock}>
            <ClaimAlertsCard alerts={claimAlerts} />
          </View>
        ) : null}

        <Text style={styles.sectionTitle}>Verificación comunitaria</Text>
        <View style={styles.verifyCard}>
          <View style={styles.verifyHeader}>
            <Text style={styles.verifyStatus}>
              Estado: {activeStatus ? verificationStatusMeta[activeStatus].label : 'Sin verificar'}
            </Text>
            {summary !== null ? (
              <Text style={styles.verifyCounts}>
                {summary.confirms_count} confirmaciones · {summary.disputes_count} disputas
              </Text>
            ) : null}
          </View>
          <View style={styles.verifyGrid}>
            {VERDICT_OPTIONS.map((verdict) => {
              const active = summary?.user_verdict === verdict;
              return (
                <Pressable
                  key={verdict}
                  onPress={() => handleVote(verdict)}
                  disabled={verify.isPending}
                  accessibilityRole="button"
                  accessibilityState={{ selected: active }}
                  style={[
                    styles.verifyButton,
                    active && styles.verifyButtonActive,
                    verify.isPending && { opacity: 0.6 },
                  ]}
                >
                  <Text
                    style={[
                      styles.verifyButtonText,
                      active && styles.verifyButtonTextActive,
                    ]}
                  >
                    {verificationVerdictLabels[verdict]}
                  </Text>
                </Pressable>
              );
            })}
          </View>
          {verify.isError ? (
            <Text style={styles.error} accessibilityRole="alert">
              {errorMessage(verify.error)}
            </Text>
          ) : null}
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

        <Text style={styles.sectionTitle}>Alternativas más saludables</Text>
        {alternatives.isPending ? (
          <Text style={styles.muted}>Buscando alternativas…</Text>
        ) : alternativeList.length === 0 ? (
          <Text style={styles.muted}>No hay alternativas con mejor score registradas aún.</Text>
        ) : (
          <View style={styles.altList}>
            {alternativeList.map((alt) => (
              <Pressable
                key={alt.id}
                onPress={() => router.push(`/product/${alt.id}`)}
                accessibilityRole="button"
                accessibilityLabel={`Ver alternativa ${alt.name}`}
                style={({ pressed }) => [styles.altRow, pressed && { opacity: 0.75 }]}
              >
                <View style={styles.altText}>
                  <Text style={styles.altName}>{alt.name}</Text>
                  {alt.brand !== null ? <Text style={styles.altBrand}>{alt.brand}</Text> : null}
                </View>
                {alt.score !== null ? (
                  <ScoreBadge
                    score={alt.score}
                    classification={
                      alt.classification !== null
                        ? classificationLabels[alt.classification]
                        : undefined
                    }
                    size="sm"
                  />
                ) : null}
              </Pressable>
            ))}
          </View>
        )}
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
  head: { alignItems: 'center', gap: spacing.sm, paddingVertical: spacing.lg, paddingHorizontal: spacing.xl },
  noScore: { fontSize: 14, color: colors.textMuted, textAlign: 'center' },
  meta: { fontSize: 12, color: colors.textMuted },
  sectionBlock: { paddingHorizontal: spacing.xl, marginBottom: spacing.sm },
  sectionTitle: {
    fontSize: 15,
    fontWeight: '700',
    color: colors.text,
    paddingHorizontal: spacing.xl,
    marginTop: spacing.md,
    marginBottom: spacing.sm,
  },
  verifyCard: {
    marginHorizontal: spacing.xl,
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
    gap: spacing.sm,
  },
  verifyHeader: { gap: 2 },
  verifyStatus: { fontSize: 13, fontWeight: '700', color: colors.text },
  verifyCounts: { fontSize: 12, color: colors.textMuted },
  verifyGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  verifyButton: {
    backgroundColor: colors.bg,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: 8,
  },
  verifyButtonActive: {
    backgroundColor: colors.primary,
    borderColor: colors.primary,
  },
  verifyButtonText: { fontSize: 12, fontWeight: '600', color: colors.text },
  verifyButtonTextActive: { color: '#ffffff' },
  error: { fontSize: 13, color: colors.bad },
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
  altList: { paddingHorizontal: spacing.xl, gap: spacing.sm },
  altRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: colors.okSoft,
    borderColor: colors.ok,
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
    gap: spacing.md,
  },
  altText: { flex: 1, gap: 1 },
  altName: { fontSize: 14, fontWeight: '600', color: colors.text },
  altBrand: { fontSize: 12, color: colors.textMuted },
});
