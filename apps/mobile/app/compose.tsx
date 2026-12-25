import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import * as ImagePicker from 'expo-image-picker';
import { Image } from 'expo-image';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Button } from '../src/components/ui/Button';
import { Textarea } from '../src/components/ui/Input';
import { ScoreBadge } from '../src/components/ui/ScoreBadge';
import { RequireAuth } from '../src/components/guards';
import { useCreatePost } from '../src/features/compose/hooks';
import { useProductAlternatives, useProductSearch } from '../src/features/products/hooks';
import { compressToWebP } from '../src/lib/image';
import { postTypeMeta } from '../src/lib/labels';
import { classificationLabels } from '../src/lib/score';
import { safeParse } from '../src/lib/forms';
import { useDebouncedValue } from '../src/lib/useDebouncedValue';
import {
  postTypeSchema,
  productRefSchema,
  type PostType,
  type ProductRef,
} from '../src/services/schemas';
import { ApiError, errorMessage, type ImageInput } from '../src/services/backend';
import { colors, radius, spacing } from '../src/styles/theme';

const MAX_CONTENT = 2000;

const POST_TYPES: PostType[] = [
  'discovery',
  'warning',
  'misleading_claim',
  'alternative',
  'review',
];

export default function ComposePage(): JSX.Element {
  return (
    <RequireAuth>
      <ComposeForm />
    </RequireAuth>
  );
}

function ComposeForm(): JSX.Element {
  const params = useLocalSearchParams<{ product?: string; postType?: string }>();
  let parsedProduct: unknown;
  try {
    parsedProduct = typeof params.product === 'string' ? JSON.parse(params.product) : null;
  } catch {
    parsedProduct = null;
  }
  const product: ProductRef | null =
    parsedProduct === null ? null : safeParse(productRefSchema, parsedProduct);
  const initialPostType: PostType =
    typeof params.postType === 'string'
      ? (safeParse(postTypeSchema, params.postType) ?? 'discovery')
      : 'discovery';

  const [postType, setPostType] = useState<PostType>(initialPostType);
  const [content, setContent] = useState('');
  const [image, setImage] = useState<ImageInput | null>(null);
  const [alternativeProduct, setAlternativeProduct] = useState<ProductRef | null>(null);
  const [showAltPicker, setShowAltPicker] = useState(false);
  const [altQuery, setAltQuery] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  const createPost = useCreatePost();
  const debouncedAltQuery = useDebouncedValue(altQuery, 250);
  const suggestedAlternatives = useProductAlternatives(product?.id ?? '', 6);
  const searchedProducts = useProductSearch(showAltPicker ? debouncedAltQuery : '');

  const candidateAlternatives: ProductRef[] = (() => {
    if (debouncedAltQuery.trim() !== '') {
      return (searchedProducts.data?.pages.flatMap((page) => page.products) ?? []).filter(
        (item) => item.id !== product?.id,
      );
    }
    const suggested = suggestedAlternatives.data?.alternatives ?? [];
    if (suggested.length > 0) return suggested;
    return (searchedProducts.data?.pages.flatMap((page) => page.products) ?? []).filter(
      (item) => item.id !== product?.id,
    );
  })();

  const pickImage = async (): Promise<void> => {
    const result = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ImagePicker.MediaTypeOptions.Images,
      quality: 0.9,
    });
    const asset = result.assets?.[0];
    if (!result.canceled && asset) {
      const selected: ImageInput = {
        uri: asset.uri,
        mimeType: asset.mimeType ?? 'image/jpeg',
        fileName: asset.fileName ?? undefined,
        width: asset.width,
        height: asset.height,
      };
      try {
        setImage(await compressToWebP(selected));
      } catch {
        setImage(selected);
      }
    }
  };

  const publish = async (): Promise<void> => {
    const trimmed = content.trim();
    if (trimmed === '' && image === null && product === null) {
      setFormError('Incluye texto, una imagen o un producto analizado');
      return;
    }
    setFormError(null);
    createPost.mutate(
      {
        content: trimmed,
        productId: product !== null ? product.id : null,
        alternativeProductId: alternativeProduct !== null ? alternativeProduct.id : null,
        postType,
        image,
      },
      {
        onError: (error) => {
          setFormError(error instanceof ApiError ? errorMessage(error) : 'No se pudo publicar');
        },
      },
    );
  };

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <View style={styles.header}>
        <Pressable onPress={() => router.back()} accessibilityRole="button" accessibilityLabel="Volver">
          <Text style={styles.back}>← Volver</Text>
        </Pressable>
        <Text style={styles.headerTitle}>Nuevo post</Text>
      </View>
      <ScrollView contentContainerStyle={styles.scroll}>
        <View style={styles.section}>
          <Text style={styles.sectionLabel}>Tipo de publicación</Text>
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.typeRow}
          >
            {POST_TYPES.map((type) => {
              const active = postType === type;
              const meta = postTypeMeta[type];
              return (
                <Pressable
                  key={type}
                  onPress={() => setPostType(type)}
                  accessibilityRole="button"
                  accessibilityState={{ selected: active }}
                  style={[styles.typeChip, active && styles.typeChipActive]}
                >
                  <Text style={[styles.typeChipText, active && styles.typeChipTextActive]}>
                    {meta.label}
                  </Text>
                </Pressable>
              );
            })}
          </ScrollView>
        </View>

        <Textarea
          label={`¿Qué quieres compartir? (${MAX_CONTENT - content.length})`}
          placeholder="Comparte tu análisis, alerta o recomendación…"
          value={content}
          onChangeText={(text) => setContent(text.slice(0, MAX_CONTENT))}
          maxLength={MAX_CONTENT}
        />

        {product !== null ? (
          <View style={styles.productChip}>
            <View style={styles.productChipText}>
              <Text style={styles.chipCaption}>Producto analizado</Text>
              <Text style={styles.productName}>{product.name}</Text>
              {product.brand !== null ? <Text style={styles.productBrand}>{product.brand}</Text> : null}
            </View>
            {product.score !== null ? (
              <ScoreBadge
                score={product.score}
                classification={
                  product.classification !== null
                    ? classificationLabels[product.classification]
                    : undefined
                }
                size="sm"
              />
            ) : null}
          </View>
        ) : null}

        <View style={styles.section}>
          <Text style={styles.sectionLabel}>Alternativa más saludable (opcional)</Text>
          {alternativeProduct !== null ? (
            <View style={styles.altChip}>
              <View style={styles.productChipText}>
                <Text style={styles.productName}>{alternativeProduct.name}</Text>
                {alternativeProduct.brand !== null ? (
                  <Text style={styles.productBrand}>{alternativeProduct.brand}</Text>
                ) : null}
              </View>
              {alternativeProduct.score !== null ? (
                <ScoreBadge score={alternativeProduct.score} size="sm" />
              ) : null}
              <Pressable
                onPress={() => setAlternativeProduct(null)}
                accessibilityRole="button"
                accessibilityLabel="Quitar alternativa"
              >
                <Text style={styles.removeText}>Quitar</Text>
              </Pressable>
            </View>
          ) : (
            <Button
              title={showAltPicker ? 'Ocultar selector' : 'Elegir alternativa saludable'}
              variant="secondary"
              size="sm"
              onPress={() => setShowAltPicker((prev) => !prev)}
            />
          )}

          {showAltPicker && alternativeProduct === null ? (
            <View style={styles.altPickerBox}>
              <TextInput
                style={styles.altSearch}
                placeholder="Buscar producto…"
                placeholderTextColor={colors.textMuted}
                value={altQuery}
                onChangeText={setAltQuery}
                accessibilityLabel="Buscar alternativa saludable"
              />
              {candidateAlternatives.length === 0 ? (
                <Text style={styles.emptyAlt}>No se encontraron alternativas.</Text>
              ) : (
                candidateAlternatives.slice(0, 6).map((item) => (
                  <Pressable
                    key={item.id}
                    onPress={() => {
                      setAlternativeProduct(item);
                      setShowAltPicker(false);
                    }}
                    accessibilityRole="button"
                    style={styles.altOption}
                  >
                    <View style={styles.productChipText}>
                      <Text style={styles.productName}>{item.name}</Text>
                      {item.brand !== null ? (
                        <Text style={styles.productBrand}>{item.brand}</Text>
                      ) : null}
                    </View>
                    {item.score !== null ? <ScoreBadge score={item.score} size="sm" /> : null}
                  </Pressable>
                ))
              )}
            </View>
          ) : null}
        </View>

        {image !== null ? (
          <View style={styles.imageWrap}>
            <Image source={{ uri: image.uri }} style={styles.image} contentFit="cover" />
            <Button title="Quitar imagen" variant="danger" size="sm" onPress={() => setImage(null)} />
          </View>
        ) : (
          <Button title="Agregar imagen" variant="secondary" onPress={() => void pickImage()} />
        )}

        {formError !== null ? (
          <Text style={styles.error} accessibilityRole="alert">
            {formError}
          </Text>
        ) : null}

        <Button title="Publicar" onPress={() => void publish()} loading={createPost.isPending} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.bg },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
  },
  back: { color: colors.primary, fontSize: 15, fontWeight: '600' },
  headerTitle: { fontSize: 17, fontWeight: '700', color: colors.text },
  scroll: { padding: spacing.xl, gap: spacing.lg, paddingBottom: 48 },
  section: { gap: spacing.sm },
  sectionLabel: { fontSize: 14, fontWeight: '600', color: colors.text },
  typeRow: { flexDirection: 'row', gap: spacing.sm },
  typeChip: {
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: 999,
    paddingHorizontal: spacing.md,
    paddingVertical: 7,
  },
  typeChipActive: { backgroundColor: colors.primary, borderColor: colors.primary },
  typeChipText: { fontSize: 13, fontWeight: '600', color: colors.text },
  typeChipTextActive: { color: '#ffffff' },
  productChip: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
    gap: spacing.md,
  },
  chipCaption: { fontSize: 11, fontWeight: '700', color: colors.textMuted },
  altChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    backgroundColor: colors.okSoft,
    borderColor: colors.ok,
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
  },
  removeText: { fontSize: 12, fontWeight: '700', color: colors.bad },
  altPickerBox: {
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
    gap: spacing.sm,
  },
  altSearch: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    backgroundColor: colors.bg,
    color: colors.text,
    fontSize: 14,
    paddingHorizontal: spacing.md,
    paddingVertical: 8,
  },
  altOption: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: spacing.xs,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.border,
    gap: spacing.sm,
  },
  emptyAlt: { fontSize: 13, color: colors.textMuted },
  productChipText: { flex: 1, gap: 1 },
  productName: { fontWeight: '600', fontSize: 14, color: colors.text },
  productBrand: { fontSize: 12, color: colors.textMuted },
  imageWrap: { gap: spacing.md },
  image: { width: '100%', height: 200, borderRadius: radius.sm },
  error: { color: colors.bad, fontSize: 14 },
});
