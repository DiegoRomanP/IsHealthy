import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import * as ImagePicker from 'expo-image-picker';
import { Image } from 'expo-image';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Button } from '../src/components/ui/Button';
import { Textarea } from '../src/components/ui/Input';
import { ScoreBadge } from '../src/components/ui/ScoreBadge';
import { RequireAuth } from '../src/components/guards';
import { useCreatePost } from '../src/features/compose/hooks';
import { compressToWebP } from '../src/lib/image';
import { classificationLabels } from '../src/lib/score';
import { safeParse } from '../src/lib/forms';
import { productRefSchema, type ProductRef } from '../src/services/schemas';
import { ApiError, errorMessage, type ImageInput } from '../src/services/backend';
import { colors, radius, spacing } from '../src/styles/theme';

const MAX_CONTENT = 2000;

/**
 * Componer post: texto (≤2000) + imagen opcional + producto analizado.
 * El producto llega como JSON en los params (equivalente del location.state
 * del web), validado con productRefSchema.
 */
export default function ComposePage(): JSX.Element {
  return (
    <RequireAuth>
      <ComposeForm />
    </RequireAuth>
  );
}

function ComposeForm(): JSX.Element {
  const params = useLocalSearchParams<{ product?: string }>();
  let parsedProduct: unknown;
  try {
    parsedProduct = typeof params.product === 'string' ? JSON.parse(params.product) : null;
  } catch {
    parsedProduct = null;
  }
  const product: ProductRef | null = parsedProduct === null ? null : safeParse(productRefSchema, parsedProduct);

  const [content, setContent] = useState('');
  const [image, setImage] = useState<ImageInput | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const createPost = useCreatePost();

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
      // Comprime al seleccionar (como el web) para que los reintentos
      // reutilicen exactamente la misma imagen ya preparada y su image_id.
      try {
        setImage(await compressToWebP(selected));
      } catch {
        setImage(selected); // compresión no disponible → original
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
      { content: trimmed, productId: product !== null ? product.id : null, image },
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
        <Textarea
          label={`¿Qué quieres compartir? (${MAX_CONTENT - content.length})`}
          placeholder="Comparte tu análisis o tu colación de hoy…"
          value={content}
          onChangeText={(text) => setContent(text.slice(0, MAX_CONTENT))}
          maxLength={MAX_CONTENT}
        />

        {product !== null ? (
          <View style={styles.productChip}>
            <View style={styles.productChipText}>
              <Text style={styles.productName}>{product.name}</Text>
              {product.brand !== null ? <Text style={styles.productBrand}>{product.brand}</Text> : null}
            </View>
            {product.score !== null ? (
              <ScoreBadge
                score={product.score}
                classification={product.classification !== null ? classificationLabels[product.classification] : undefined}
                size="sm"
              />
            ) : null}
          </View>
        ) : null}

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
  productChip: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: colors.bg,
    borderRadius: radius.sm,
    padding: spacing.md,
    gap: spacing.md,
  },
  productChipText: { flex: 1, gap: 1 },
  productName: { fontWeight: '600', fontSize: 14, color: colors.text },
  productBrand: { fontSize: 12, color: colors.textMuted },
  imageWrap: { gap: spacing.md },
  image: { width: '100%', height: 200, borderRadius: radius.sm },
  error: { color: colors.bad, fontSize: 14 },
});
