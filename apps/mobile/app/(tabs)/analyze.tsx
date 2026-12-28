import { useEffect, useRef, useState } from 'react';
import { Linking, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { router } from 'expo-router';
import { CameraView, useCameraPermissions, type BarcodeScanningResult } from 'expo-camera';
import * as ImagePicker from 'expo-image-picker';
import { Image } from 'expo-image';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Button } from '../../src/components/ui/Button';
import { ClaimAlertsCard } from '../../src/components/ui/ClaimAlertsCard';
import { EmptyState, PageSpinner } from '../../src/components/ui/EmptyState';
import { ProductMetaBadges } from '../../src/components/ui/ProductMetaBadges';
import { ScoreBadge } from '../../src/components/ui/ScoreBadge';
import { ScoreGauge } from '../../src/components/ui/ScoreGauge';
import { useAnalyze, useConfirmVisualMatch } from '../../src/features/analyze/hooks';
import { compressForNetwork } from '../../src/lib/image';
import { recognitionSourceLabels } from '../../src/lib/labels';
import { classificationLabels } from '../../src/lib/score';
import { getLastRttMs } from '../../src/services/api';
import { errorMessage, type ImageInput } from '../../src/services/backend';
import {
  DEFAULT_RECOGNITION_DISCLAIMER,
  type Analysis,
  type AnalysisResponse,
  type PostType,
  type ProductRef,
  type VisualCandidate,
} from '../../src/services/schemas';
import { colors, radius, spacing } from '../../src/styles/theme';

type Stage = 'idle' | 'camera' | 'preview' | 'result';

const LOCAL_OCR_TIMEOUT_MS = 2500;
const SLOW_NETWORK_RTT_MS = 1800;

let consecutiveOcrTimeouts = 0;
let slowOcrDevice = false;

class TimeBudgetExceededError extends Error {
  constructor() {
    super('LOCAL_OCR_TIMEOUT');
    this.name = 'TimeBudgetExceededError';
  }
}

async function runWithTimeBudget<T>(task: Promise<T>, timeoutMs: number): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeoutPromise = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new TimeBudgetExceededError()), timeoutMs);
  });
  try {
    return await Promise.race([task, timeoutPromise]);
  } finally {
    if (timer !== undefined) {
      clearTimeout(timer);
    }
  }
}

const BARCODE_TYPES: Array<'ean13' | 'ean8' | 'upc_a' | 'upc_e'> = [
  'ean13',
  'ean8',
  'upc_a',
  'upc_e',
];

function selectInitialPostType(analysis: Analysis): PostType {
  if ((analysis.claim_alerts?.length ?? 0) > 0) return 'misleading_claim';
  if (analysis.score < 40) return 'warning';
  return 'discovery';
}

export default function AnalyzePage(): JSX.Element {
  const [stage, setStage] = useState<Stage>('idle');
  const [image, setImage] = useState<ImageInput | null>(null);
  const [barcode, setBarcode] = useState('');
  const [result, setResult] = useState<AnalysisResponse | null>(null);
  const [statusText, setStatusText] = useState('Refinando en la nube...');
  const analyze = useAnalyze();
  const confirmMatch = useConfirmVisualMatch();

  const pickFromGallery = async (): Promise<void> => {
    const picked = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ImagePicker.MediaTypeOptions.Images,
      quality: 0.9,
    });
    const asset = picked.assets?.[0];
    if (!picked.canceled && asset) {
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

  const submitAnalysis = (
    targetImage: ImageInput,
    forceOcr = false,
    localOcrTask?: () => Promise<string | undefined>,
  ): void => {
    const trimmedBarcode = barcode.trim();
    const slowNetwork = getLastRttMs() > SLOW_NETWORK_RTT_MS;
    void (async () => {
      let ocrText: string | undefined;
      if (!slowOcrDevice && localOcrTask !== undefined) {
        setStatusText('Leyendo etiqueta...');
        try {
          ocrText = await runWithTimeBudget(localOcrTask(), LOCAL_OCR_TIMEOUT_MS);
          consecutiveOcrTimeouts = 0;
        } catch (error) {
          if (error instanceof TimeBudgetExceededError) {
            consecutiveOcrTimeouts += 1;
            if (consecutiveOcrTimeouts >= 2) {
              slowOcrDevice = true;
            }
          }
        }
      }
      setStatusText('Refinando en la nube...');
      try {
        const compressed = await compressForNetwork(targetImage, { slowNetwork });
        analyze.mutate({
          image: compressed,
          barcode: trimmedBarcode || undefined,
          forceOcr,
          ocrText,
        });
      } catch {
        analyze.mutate({
          image: targetImage,
          barcode: trimmedBarcode || undefined,
          forceOcr,
          ocrText,
        });
      }
    })();
  };

  useEffect(() => {
    if (analyze.data !== undefined) {
      if (analyze.data.status === 'queued') {
        setStatusText('Procesando en segundo plano...');
      }
      setResult(analyze.data);
      setStage('result');
    }
  }, [analyze.data]);

  const handleConfirmCandidate = (productId: string): void => {
    if (!result?.job_id) return;
    confirmMatch.mutate(
      { jobId: result.job_id, input: { action: 'confirm', product_id: productId } },
      {
        onSuccess: (response) => {
          if (response.analysis) {
            setResult(response.analysis);
          } else {
            setResult({
              ...result,
              status: response.job.status,
              candidates: [],
              analysis: {
                ...result.analysis,
                requires_confirmation: false,
                disclaimer: null,
              },
            });
          }
        },
      },
    );
  };

  const handleForceOcr = (): void => {
    if (result?.job_id) {
      confirmMatch.mutate(
        { jobId: result.job_id, input: { action: 'force_ocr' } },
        {
          onSuccess: (response) => {
            if (response.analysis) {
              setResult(response.analysis);
            } else if (image !== null) {
              submitAnalysis(image, true);
            }
          },
        },
      );
      return;
    }
    if (image !== null) {
      submitAnalysis(image, true);
    }
  };

  const resetAll = (): void => {
    analyze.reset();
    confirmMatch.reset();
    setResult(null);
    setImage(null);
    setBarcode('');
    setStage('idle');
  };

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <View style={styles.header}>
        <Text style={styles.headerTitle}>Analizar envase</Text>
        <Text style={styles.headerSubtitle}>
          Escaneo de código, foto del envase o ingredientes → score 0-100.
        </Text>
      </View>
      <ScrollView contentContainerStyle={styles.scroll}>
        {stage === 'idle' ? (
          <IdleStage
            barcode={barcode}
            onBarcodeChange={setBarcode}
            onCamera={() => setStage('camera')}
            onGallery={() => void pickFromGallery()}
          />
        ) : null}
        {stage === 'camera' ? (
          <CameraStage
            scannedBarcode={barcode}
            onBarcodeScanned={(code) => setBarcode(code)}
            onClearBarcode={() => setBarcode('')}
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
            barcode={barcode}
            analyzing={analyze.isPending}
            statusText={statusText}
            error={analyze.error !== null ? errorMessage(analyze.error) : null}
            onAnalyze={() => submitAnalysis(image)}
            onRetake={() => setStage('idle')}
          />
        ) : null}
        {stage === 'result' && result !== null ? (
          <ResultStage
            response={result}
            confirming={confirmMatch.isPending || analyze.isPending}
            confirmError={
              confirmMatch.error !== null
                ? errorMessage(confirmMatch.error)
                : analyze.error !== null
                  ? errorMessage(analyze.error)
                  : null
            }
            onConfirmCandidate={handleConfirmCandidate}
            onForceOcr={handleForceOcr}
            onReset={resetAll}
          />
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

interface IdleStageProps {
  barcode: string;
  onBarcodeChange: (value: string) => void;
  onCamera: () => void;
  onGallery: () => void;
}

function IdleStage({ barcode, onBarcodeChange, onCamera, onGallery }: IdleStageProps): JSX.Element {
  return (
    <View style={styles.stageGap}>
      <EmptyState
        emoji="📷"
        title="Escanea un producto"
        description="Escanea el código de barras, toma una foto del envase o elige una imagen de tu galería."
      />
      <View style={styles.barcodeBox}>
        <Text style={styles.barcodeLabel}>Código de barras (opcional)</Text>
        <View style={styles.barcodeInputRow}>
          <TextInput
            style={styles.barcodeInput}
            placeholder="Ej: 7790123456789"
            placeholderTextColor={colors.textMuted}
            value={barcode}
            onChangeText={(text) => onBarcodeChange(text.replace(/[^0-9]/g, '').slice(0, 14))}
            keyboardType="number-pad"
            accessibilityLabel="Código de barras"
          />
          {barcode.length > 0 ? (
            <Pressable
              onPress={() => onBarcodeChange('')}
              accessibilityRole="button"
              accessibilityLabel="Limpiar código de barras"
              style={styles.clearBtn}
            >
              <Text style={styles.clearBtnText}>Limpiar</Text>
            </Pressable>
          ) : null}
        </View>
      </View>
      <Button title="Tomar foto o escanear" onPress={onCamera} />
      <Button title="Elegir de la galería" variant="secondary" onPress={onGallery} />
    </View>
  );
}

interface CameraStageProps {
  scannedBarcode: string;
  onBarcodeScanned: (code: string) => void;
  onClearBarcode: () => void;
  onShot: (image: ImageInput) => void;
  onCancel: () => void;
}

function CameraStage({
  scannedBarcode,
  onBarcodeScanned,
  onClearBarcode,
  onShot,
  onCancel,
}: CameraStageProps): JSX.Element {
  const [permission, requestPermission] = useCameraPermissions();
  const cameraRef = useRef<CameraView>(null);
  const scanLockedRef = useRef(false);

  if (!permission?.granted) {
    const canAskAgain = permission?.canAskAgain ?? true;
    return (
      <View style={styles.stageGap}>
        <EmptyState
          emoji="🔒"
          title="Permiso de cámara"
          description="IsFitNess necesita acceso a la cámara para fotografiar el envase y leer códigos de barras."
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

  const handleBarcodeScanned = (event: BarcodeScanningResult): void => {
    if (scanLockedRef.current) return;
    const raw = event.data.trim();
    if (raw === '') return;
    scanLockedRef.current = true;
    onBarcodeScanned(raw);
  };

  const resetBarcodeScan = (): void => {
    scanLockedRef.current = false;
    onClearBarcode();
  };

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
      <CameraView
        ref={cameraRef}
        style={styles.camera}
        facing="back"
        barcodeScannerSettings={{ barcodeTypes: BARCODE_TYPES }}
        onBarcodeScanned={handleBarcodeScanned}
      />
      {scannedBarcode !== '' ? (
        <View style={styles.scannedPill}>
          <Text style={styles.scannedPillText}>Código detectado: {scannedBarcode}</Text>
          <Pressable
            onPress={resetBarcodeScan}
            accessibilityRole="button"
            accessibilityLabel="Volver a escanear código"
          >
            <Text style={styles.scannedReset}>Reescanear</Text>
          </Pressable>
        </View>
      ) : (
        <Text style={styles.cameraHint}>
          Apunta al código de barras o captura la lista de ingredientes.
        </Text>
      )}
      <View style={styles.cameraControls}>
        <Button title="Cancelar" variant="secondary" onPress={onCancel} />
        <Button title="Capturar" onPress={() => void takeShot()} />
      </View>
    </View>
  );
}

interface PreviewStageProps {
  image: ImageInput;
  barcode: string;
  analyzing: boolean;
  statusText: string;
  error: string | null;
  onAnalyze: () => void;
  onRetake: () => void;
}

function PreviewStage({
  image,
  barcode,
  analyzing,
  statusText,
  error,
  onAnalyze,
  onRetake,
}: PreviewStageProps): JSX.Element {
  if (analyzing) {
    return (
      <View style={styles.analyzingWrap}>
        <PageSpinner />
        <Text style={styles.statusText}>{statusText}</Text>
      </View>
    );
  }
  return (
    <View style={styles.stageGap}>
      <Image source={{ uri: image.uri }} style={styles.preview} contentFit="cover" />
      {barcode.trim() !== '' ? (
        <View style={styles.barcodeChip}>
          <Text style={styles.barcodeChipText}>Código: {barcode.trim()}</Text>
        </View>
      ) : null}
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

interface ResultStageProps {
  response: AnalysisResponse;
  confirming: boolean;
  confirmError: string | null;
  onConfirmCandidate: (productId: string) => void;
  onForceOcr: () => void;
  onReset: () => void;
}

function ResultStage({
  response,
  confirming,
  confirmError,
  onConfirmCandidate,
  onForceOcr,
  onReset,
}: ResultStageProps): JSX.Element {
  const { analysis, cached, candidates = [] } = response;
  const [selectedCandidateId, setSelectedCandidateId] = useState<string>(analysis.product.id);

  useEffect(() => {
    setSelectedCandidateId(analysis.product.id);
  }, [analysis.product.id]);

  const showDisclaimerBanner = Boolean(
    analysis.requires_confirmation || analysis.disclaimer || analysis.recognition_source === 'visual',
  );
  const confidencePct =
    analysis.confidence != null ? `${Math.round(analysis.confidence * 100)}%` : null;
  const sourceLabel = analysis.recognition_source
    ? recognitionSourceLabels[analysis.recognition_source]
    : null;
  const claimAlerts = analysis.claim_alerts ?? [];

  return (
    <View style={styles.stageGap}>
      {response.status === 'queued' ? (
        <View style={styles.queuedBanner} accessibilityRole="alert">
          <Text style={styles.queuedText}>Procesando en segundo plano...</Text>
        </View>
      ) : null}

      {showDisclaimerBanner ? (
        <VisualDisclaimerBanner
          disclaimer={analysis.disclaimer ?? DEFAULT_RECOGNITION_DISCLAIMER}
          sourceLabel={sourceLabel}
          confidencePct={confidencePct}
          candidates={candidates}
          selectedCandidateId={selectedCandidateId}
          onSelectCandidate={setSelectedCandidateId}
          confirming={confirming}
          error={confirmError}
          onConfirm={() => onConfirmCandidate(selectedCandidateId)}
          onForceOcr={onForceOcr}
        />
      ) : null}

      <View style={styles.resultHead}>
        <ScoreGauge score={analysis.score} label={classificationLabels[analysis.classification]} />
        <ProductMetaBadges
          novaGroup={analysis.nova_group}
          verificationStatus={analysis.verification_status}
        />
        {!showDisclaimerBanner && sourceLabel !== null ? (
          <View style={styles.sourcePill}>
            <Text style={styles.sourcePillText}>
              {sourceLabel}
              {confidencePct !== null ? ` · ${confidencePct}` : ''}
            </Text>
          </View>
        ) : null}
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

      <ClaimAlertsCard alerts={claimAlerts} />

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
        title="Publicar alerta al feed"
        onPress={() => {
          const productRef: ProductRef = {
            id: analysis.product.id,
            name: analysis.product.name,
            brand: analysis.product.brand,
            score: analysis.score,
            classification: analysis.classification,
          };
          const postType = selectInitialPostType(analysis);
          router.push({
            pathname: '/compose',
            params: { product: JSON.stringify(productRef), postType },
          });
        }}
        style={styles.publishButton}
      />
      <Button title="Analizar otro producto" variant="secondary" onPress={onReset} />
    </View>
  );
}

interface VisualDisclaimerBannerProps {
  disclaimer: string;
  sourceLabel: string | null;
  confidencePct: string | null;
  candidates: VisualCandidate[];
  selectedCandidateId: string;
  onSelectCandidate: (productId: string) => void;
  confirming: boolean;
  error: string | null;
  onConfirm: () => void;
  onForceOcr: () => void;
}

function VisualDisclaimerBanner({
  disclaimer,
  sourceLabel,
  confidencePct,
  candidates,
  selectedCandidateId,
  onSelectCandidate,
  confirming,
  error,
  onConfirm,
  onForceOcr,
}: VisualDisclaimerBannerProps): JSX.Element {
  return (
    <View style={styles.disclaimerBanner} accessibilityRole="alert">
      <View style={styles.disclaimerHeader}>
        <Text style={styles.disclaimerTitle}>Confirmación de reconocimiento</Text>
        <View style={styles.disclaimerMetaRow}>
          {sourceLabel !== null ? (
            <Text style={styles.disclaimerMetaText}>{sourceLabel}</Text>
          ) : null}
          {confidencePct !== null ? (
            <Text style={styles.disclaimerConfidence}>{confidencePct}</Text>
          ) : null}
        </View>
      </View>
      <Text style={styles.disclaimerBody}>{disclaimer}</Text>

      {candidates.length > 1 ? (
        <View style={styles.candidatesWrap}>
          <Text style={styles.candidatesTitle}>Posibles coincidencias</Text>
          {candidates.map((candidate) => {
            const selected = candidate.product_id === selectedCandidateId;
            return (
              <Pressable
                key={candidate.product_id}
                onPress={() => onSelectCandidate(candidate.product_id)}
                accessibilityRole="button"
                accessibilityState={{ selected }}
                style={[styles.candidateRow, selected && styles.candidateRowSelected]}
              >
                <View style={styles.candidateText}>
                  <Text style={styles.candidateName}>{candidate.name}</Text>
                  <Text style={styles.candidateMeta}>
                    {candidate.brand ?? 'Sin marca'} · {Math.round(candidate.similarity * 100)}% similitud
                  </Text>
                </View>
                {candidate.score !== null ? <ScoreBadge score={candidate.score} size="sm" /> : null}
              </Pressable>
            );
          })}
        </View>
      ) : null}

      {error !== null ? (
        <Text style={styles.error} accessibilityRole="alert">
          {error}
        </Text>
      ) : null}

      <View style={styles.disclaimerActions}>
        <Button title="Sí, es este producto" onPress={onConfirm} loading={confirming} />
        <Button
          title="No es este / Escanear ingredientes"
          variant="secondary"
          disabled={confirming}
          onPress={onForceOcr}
        />
      </View>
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
  header: { paddingHorizontal: spacing.xl, paddingTop: spacing.lg, gap: 2 },
  headerTitle: { fontSize: 22, fontWeight: '700', color: colors.text },
  headerSubtitle: { fontSize: 13, color: colors.textMuted },
  scroll: { padding: spacing.xl, paddingBottom: 48 },
  stageGap: { gap: spacing.lg },
  barcodeBox: {
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
    gap: spacing.xs,
  },
  barcodeLabel: { fontSize: 13, fontWeight: '600', color: colors.text },
  barcodeInputRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  barcodeInput: {
    flex: 1,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    backgroundColor: colors.bg,
    color: colors.text,
    fontSize: 15,
    paddingHorizontal: spacing.md,
    paddingVertical: 8,
  },
  clearBtn: { paddingHorizontal: spacing.sm, paddingVertical: 8 },
  clearBtnText: { fontSize: 13, fontWeight: '600', color: colors.primary },
  cameraWrap: { gap: spacing.md },
  camera: { height: 420, borderRadius: radius.md, overflow: 'hidden' },
  cameraHint: { fontSize: 13, color: colors.textMuted, textAlign: 'center' },
  scannedPill: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: colors.okSoft,
    borderColor: colors.ok,
    borderWidth: 1,
    borderRadius: radius.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
  },
  scannedPillText: { fontSize: 13, fontWeight: '700', color: colors.ok },
  scannedReset: { fontSize: 13, fontWeight: '600', color: colors.primaryStrong },
  cameraControls: { flexDirection: 'row', justifyContent: 'space-between', gap: spacing.md },
  preview: { width: '100%', height: 280, borderRadius: radius.md },
  barcodeChip: {
    alignSelf: 'flex-start',
    backgroundColor: colors.okSoft,
    borderRadius: 999,
    paddingHorizontal: spacing.md,
    paddingVertical: 4,
  },
  barcodeChipText: { fontSize: 12, fontWeight: '600', color: colors.ok },
  error: { color: colors.bad, fontSize: 14 },
  analyzingWrap: { alignItems: 'center', gap: spacing.md, paddingVertical: spacing.xl },
  statusText: { fontSize: 14, fontWeight: '600', color: colors.textMuted, textAlign: 'center' },
  queuedBanner: {
    backgroundColor: colors.okSoft,
    borderColor: colors.ok,
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
  },
  queuedText: { fontSize: 13, fontWeight: '600', color: colors.ok, textAlign: 'center' },
  disclaimerBanner: {
    backgroundColor: colors.warnSoft,
    borderColor: colors.warn,
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.lg,
    gap: spacing.md,
  },
  disclaimerHeader: { gap: 4 },
  disclaimerTitle: { fontSize: 15, fontWeight: '700', color: colors.text },
  disclaimerMetaRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  disclaimerMetaText: { fontSize: 12, fontWeight: '600', color: colors.warn },
  disclaimerConfidence: {
    fontSize: 12,
    fontWeight: '700',
    color: colors.text,
    backgroundColor: colors.surface,
    borderRadius: 999,
    paddingHorizontal: spacing.sm,
    paddingVertical: 2,
  },
  disclaimerBody: { fontSize: 13, color: colors.text, lineHeight: 19 },
  candidatesWrap: { gap: spacing.sm },
  candidatesTitle: { fontSize: 13, fontWeight: '700', color: colors.text },
  candidateRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
    gap: spacing.sm,
  },
  candidateRowSelected: {
    borderColor: colors.primary,
    borderWidth: 2,
  },
  candidateText: { flex: 1, gap: 2 },
  candidateName: { fontSize: 14, fontWeight: '600', color: colors.text },
  candidateMeta: { fontSize: 12, color: colors.textMuted },
  disclaimerActions: { gap: spacing.sm },
  resultHead: { alignItems: 'center', gap: spacing.sm },
  sourcePill: {
    backgroundColor: colors.bg,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: 999,
    paddingHorizontal: spacing.md,
    paddingVertical: 4,
  },
  sourcePillText: { fontSize: 12, fontWeight: '600', color: colors.textMuted },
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
  nutritionGrid: {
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
  warningRow: {
    backgroundColor: colors.warnSoft,
    borderRadius: radius.sm,
    padding: spacing.md,
  },
  warningText: { color: colors.warn, fontSize: 13 },
  publishButton: { marginTop: spacing.lg },
});
