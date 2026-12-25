import { useEffect, useRef, useState } from 'react';
import { Linking, ScrollView, StyleSheet, Text, View } from 'react-native';
import { router } from 'expo-router';
import { CameraView, useCameraPermissions } from 'expo-camera';
import * as ImagePicker from 'expo-image-picker';
import { Image } from 'expo-image';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Button } from '../../src/components/ui/Button';
import { EmptyState, PageSpinner } from '../../src/components/ui/EmptyState';
import { ScoreBadge } from '../../src/components/ui/ScoreBadge';
import { ScoreGauge } from '../../src/components/ui/ScoreGauge';
import { useAnalyze } from '../../src/features/analyze/hooks';
import { compressToWebP } from '../../src/lib/image';
import { classificationLabels } from '../../src/lib/score';
import { errorMessage, type ImageInput } from '../../src/services/backend';
import type { Analysis, ProductRef } from '../../src/services/schemas';
import { colors, radius, spacing } from '../../src/styles/theme';

/**
 * Analizar envase: foto con expo-camera (permisos) o galería (expo-image-picker
 * como fallback), preview, POST /analysis y resultado con gauge, ingredientes
 * a vigilar y nutrición — espejo móvil del AnalyzePage del web.
 */

type Stage = 'idle' | 'camera' | 'preview' | 'result';

export default function AnalyzePage(): JSX.Element {
  const [stage, setStage] = useState<Stage>('idle');
  const [image, setImage] = useState<ImageInput | null>(null);
  const analyze = useAnalyze();

  const pickFromGallery = async (): Promise<void> => {
    const result = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ImagePicker.MediaTypeOptions.Images,
      quality: 0.9,
    });
    const asset = result.assets?.[0];
    if (!result.canceled && asset) {
      setImage({
        uri: asset.uri,
        mimeType: asset.mimeType ?? 'image/jpeg',
        fileName: asset.fileName ?? undefined,
        width: asset.width,
        height: asset.height,
      });
      setStage('preview');
    }
  };

  const submitAnalysis = (): void => {
    if (image === null) return;
    void (async () => {
      try {
        analyze.mutate(await compressToWebP(image));
      } catch {
        // Compresión no disponible (URI no legible): usa el original.
        analyze.mutate(image);
      }
    })();
  };

  useEffect(() => {
    if (analyze.data !== undefined) setStage('result');
  }, [analyze.data]);

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <View style={styles.header}>
        <Text style={styles.headerTitle}>Analizar envase</Text>
        <Text style={styles.headerSubtitle}>Foto de la lista de ingredientes → score 0-100.</Text>
      </View>
      <ScrollView contentContainerStyle={styles.scroll}>
        {stage === 'idle' ? <IdleStage onCamera={() => setStage('camera')} onGallery={() => void pickFromGallery()} /> : null}
        {stage === 'camera' ? (
          <CameraStage
            onShot={(shot) => {
              setImage(shot);
              setStage('preview');
            }}
            onCancel={() => setStage('idle')}
          />
        ) : null}
        {stage === 'preview' && image !== null ? (
          <PreviewStage
            image={image}
            analyzing={analyze.isPending}
            error={analyze.error !== null ? errorMessage(analyze.error) : null}
            onAnalyze={submitAnalysis}
            onRetake={() => setStage('idle')}
          />
        ) : null}
        {stage === 'result' && analyze.data !== undefined ? (
          <ResultStage
            analysis={analyze.data.analysis}
            cached={analyze.data.cached}
            onReset={() => {
              analyze.reset();
              setImage(null);
              setStage('idle');
            }}
          />
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

// ---------- stage: elección ----------

function IdleStage({ onCamera, onGallery }: { onCamera: () => void; onGallery: () => void }): JSX.Element {
  return (
    <View style={styles.stageGap}>
      <EmptyState
        emoji="📷"
        title="Escanea un producto"
        description="Toma una foto del envase (ingredientes y tabla nutricional) o elige una de tu galería."
      />
      <Button title="Tomar foto" onPress={onCamera} style={styles.stageButton} />
      <Button title="Elegir de la galería" variant="secondary" onPress={onGallery} style={styles.stageButton} />
    </View>
  );
}

// ---------- stage: cámara ----------

function CameraStage({ onShot, onCancel }: { onShot: (image: ImageInput) => void; onCancel: () => void }): JSX.Element {
  const [permission, requestPermission] = useCameraPermissions();
  const cameraRef = useRef<CameraView>(null);

  if (!permission?.granted) {
    const canAskAgain = permission?.canAskAgain ?? true;
    return (
      <View style={styles.stageGap}>
        <EmptyState
          emoji="🔒"
          title="Permiso de cámara"
          description="IsFitNess necesita acceso a la cámara para fotografiar el envase."
          actionLabel={canAskAgain ? 'Dar permiso' : 'Abrir ajustes'}
          onAction={() => {
            if (canAskAgain) {
              void requestPermission();
            } else {
              void Linking.openSettings();
            }
          }}
        />
        <Button title="Cancelar" variant="ghost" onPress={onCancel} />
      </View>
    );
  }

  const takeShot = async (): Promise<void> => {
    const shot = await cameraRef.current?.takePictureAsync({ quality: 0.9 });
    if (shot) {
      onShot({
        uri: shot.uri,
        mimeType: 'image/jpeg',
        fileName: 'envase.jpg',
        width: shot.width,
        height: shot.height,
      });
    }
  };

  return (
    <View style={styles.cameraWrap}>
      <CameraView ref={cameraRef} style={styles.camera} facing="back" />
      <View style={styles.cameraControls}>
        <Button title="Cancelar" variant="secondary" onPress={onCancel} />
        <Button title="Capturar" onPress={() => void takeShot()} />
      </View>
    </View>
  );
}

// ---------- stage: preview ----------

interface PreviewStageProps {
  image: ImageInput;
  analyzing: boolean;
  error: string | null;
  onAnalyze: () => void;
  onRetake: () => void;
}

function PreviewStage({ image, analyzing, error, onAnalyze, onRetake }: PreviewStageProps): JSX.Element {
  if (analyzing) return <PageSpinner />;
  return (
    <View style={styles.stageGap}>
      <Image source={{ uri: image.uri }} style={styles.preview} contentFit="cover" />
      {error !== null ? (
        <Text style={styles.error} accessibilityRole="alert">
          {error}
        </Text>
      ) : null}
      <Button title="Analizar" onPress={onAnalyze} />
      <Button title="Elegir otra foto" variant="secondary" onPress={onRetake} />
    </View>
  );
}

// ---------- stage: resultado ----------

function ResultStage({ analysis, cached, onReset }: { analysis: Analysis; cached: boolean; onReset: () => void }): JSX.Element {
  return (
    <View style={styles.stageGap}>
      <View style={styles.resultHead}>
        <ScoreGauge score={analysis.score} label={classificationLabels[analysis.classification]} />
        {cached ? (
          <View style={styles.cachedPill}>
            <Text style={styles.cachedPillText}>Resultado en caché (misma foto)</Text>
          </View>
        ) : null}
      </View>

      <Text style={styles.sectionTitle}>
        {analysis.product.brand !== null
          ? `${analysis.product.name} · ${analysis.product.brand}`
          : analysis.product.name}
      </Text>

      <Text style={styles.subsectionTitle}>Ingredientes a vigilar</Text>
      {analysis.ingredients.length === 0 ? (
        <Text style={styles.ingredientDesc}>La etiqueta no declara ingredientes.</Text>
      ) : (
        <>
          {analysis.ingredients.every((ingredient) => !ingredient.matched) ? (
            <Text style={styles.allClear}>
              Ningún ingrediente coincide con la lista de vigilancia. Buena señal.
            </Text>
          ) : null}
          {analysis.ingredients.map((ingredient, index) => (
            <View key={`${ingredient.name}-${index}`} style={styles.ingredientRow}>
              <View style={styles.ingredientText}>
                <Text style={styles.ingredientName}>{ingredient.name}</Text>
                {ingredient.matched && ingredient.description !== null ? (
                  <Text style={styles.ingredientDesc}>{ingredient.description}</Text>
                ) : null}
              </View>
              {ingredient.matched ? (
                ingredient.harm_score !== null ? (
                  <ScoreBadge score={ingredient.harm_score} size="sm" />
                ) : null
              ) : (
                <View style={styles.unwatchedPill}>
                  <Text style={styles.unwatchedPillText}>no vigilado</Text>
                </View>
              )}
            </View>
          ))}
        </>
      )}

      <Text style={styles.subsectionTitle}>Nutrición (por porción)</Text>
      <View style={styles.nutritionGrid}>
        <NutritionRow label="Porción" value={nutritionValue(analysis.nutrition.serving_size, '')} />
        <NutritionRow label="Calorías" value={nutritionValue(analysis.nutrition.calories_kcal, 'kcal')} />
        <NutritionRow label="Azúcares" value={nutritionValue(analysis.nutrition.sugars_g, 'g')} />
        <NutritionRow label="Azúcares añadidos" value={nutritionValue(analysis.nutrition.added_sugars_g, 'g')} />
        <NutritionRow label="Sodio" value={nutritionValue(analysis.nutrition.sodium_mg, 'mg')} />
        <NutritionRow label="Grasas saturadas" value={nutritionValue(analysis.nutrition.saturated_fat_g, 'g')} />
        <NutritionRow label="Fibra" value={nutritionValue(analysis.nutrition.fiber_g, 'g')} />
        <NutritionRow label="Proteína" value={nutritionValue(analysis.nutrition.protein_g, 'g')} />
      </View>

      {analysis.warnings.length > 0 ? (
        <>
          <Text style={styles.subsectionTitle}>Advertencias</Text>
          {analysis.warnings.map((warning) => (
            <View key={`${warning.type}-${warning.code}`} style={styles.warningRow}>
              <Text style={styles.warningText}>⚠️ {warning.message}</Text>
            </View>
          ))}
        </>
      ) : null}

      <Button
        title="Publicar al feed"
        onPress={() => {
          const productRef: ProductRef = {
            id: analysis.product.id,
            name: analysis.product.name,
            brand: analysis.product.brand,
            score: analysis.score,
            classification: analysis.classification,
          };
          router.push({ pathname: '/compose', params: { product: JSON.stringify(productRef) } });
        }}
        style={styles.publishButton}
      />
      <Button title="Analizar otro producto" variant="secondary" onPress={onReset} />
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
  header: { paddingHorizontal: spacing.xl, paddingTop: spacing.lg, gap: 2 },
  headerTitle: { fontSize: 22, fontWeight: '700', color: colors.text },
  headerSubtitle: { fontSize: 13, color: colors.textMuted },
  scroll: { padding: spacing.xl, paddingBottom: 48 },
  stageGap: { gap: spacing.lg },
  stageButton: {},
  cameraWrap: { gap: spacing.md },
  camera: { height: 420, borderRadius: radius.md, overflow: 'hidden' },
  cameraControls: { flexDirection: 'row', justifyContent: 'space-between', gap: spacing.md },
  preview: { width: '100%', height: 280, borderRadius: radius.md },
  error: { color: colors.bad, fontSize: 14 },
  resultHead: { alignItems: 'center', gap: spacing.md },
  cachedPill: {
    backgroundColor: colors.okSoft,
    borderRadius: 999,
    paddingHorizontal: spacing.md,
    paddingVertical: 4,
  },
  cachedPillText: { color: colors.ok, fontSize: 12, fontWeight: '600' },
  sectionTitle: { fontSize: 16, fontWeight: '700', color: colors.text, textAlign: 'center' },
  subsectionTitle: { fontSize: 14, fontWeight: '700', color: colors.text, marginTop: spacing.sm },
  ingredientRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
  },
  ingredientText: { flex: 1, gap: 2 },
  ingredientName: { fontSize: 14, fontWeight: '600', color: colors.text },
  ingredientDesc: { fontSize: 12, color: colors.textMuted },
  unwatchedPill: {
    backgroundColor: colors.bg,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: 999,
    paddingHorizontal: spacing.sm,
    paddingVertical: 2,
  },
  unwatchedPillText: { fontSize: 11, fontWeight: '600', color: colors.textMuted },
  allClear: { fontSize: 14, color: colors.ok },
  nutritionGrid: { backgroundColor: colors.surface, borderColor: colors.border, borderWidth: 1, borderRadius: radius.sm },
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
  warningRow: {
    backgroundColor: colors.warnSoft,
    borderRadius: radius.sm,
    padding: spacing.md,
  },
  warningText: { color: colors.warn, fontSize: 13 },
  publishButton: { marginTop: spacing.lg },
});
