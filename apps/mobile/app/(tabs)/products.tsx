import { useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { router } from 'expo-router';
import { SafeAreaView } from 'react-native-safe-area-context';
import { EmptyState, PageSpinner } from '../../src/components/ui/EmptyState';
import { ScoreBadge } from '../../src/components/ui/ScoreBadge';
import { useProductSearch } from '../../src/features/products/hooks';
import { useDebouncedValue } from '../../src/lib/useDebouncedValue';
import { classificationLabels } from '../../src/lib/score';
import { ApiError, errorMessage } from '../../src/services/backend';
import type { ProductRef } from '../../src/services/schemas';
import { colors, radius, spacing } from '../../src/styles/theme';

/**
 * Búsqueda de productos (GET /products?q=) con debounce y paginación keyset;
 * al pulsar un resultado navega al detalle (/product/{id}).
 */
export default function ProductsPage(): JSX.Element {
  const [query, setQuery] = useState('');
  const debouncedQuery = useDebouncedValue(query, 300);
  const products = useProductSearch(debouncedQuery);

  const rows = products.data?.pages.flatMap((page) => page.products) ?? [];

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <View style={styles.header}>
        <Text style={styles.headerTitle}>Productos</Text>
        <Text style={styles.headerSubtitle}>Busca por nombre o marca.</Text>
        <TextInput
          style={styles.search}
          placeholder="Ej. barrita, yogur, proteína…"
          placeholderTextColor={colors.textMuted}
          value={query}
          onChangeText={setQuery}
          autoCapitalize="none"
          autoCorrect={false}
          maxLength={200}
          returnKeyType="search"
          accessibilityLabel="Buscar productos"
        />
      </View>
      {products.isPending ? (
        <PageSpinner />
      ) : products.isError ? (
        <EmptyState
          emoji="⚠️"
          title="No pudimos buscar productos"
          description={products.error instanceof ApiError ? errorMessage(products.error) : 'Error de conexión'}
          actionLabel="Reintentar"
          onAction={() => void products.refetch()}
        />
      ) : (
        <FlatList
          data={rows}
          keyExtractor={(product) => product.id}
          renderItem={({ item }) => <ProductRow product={item} />}
          contentContainerStyle={styles.list}
          ItemSeparatorComponent={ItemSeparator}
          keyboardShouldPersistTaps="handled"
          onEndReached={() => {
            if (products.hasNextPage && !products.isFetchingNextPage) void products.fetchNextPage();
          }}
          onEndReachedThreshold={0.4}
          ListEmptyComponent={
            <EmptyState
              emoji="🔎"
              title={debouncedQuery.trim() !== '' ? 'Sin resultados' : 'Todavía no hay productos'}
              description={
                debouncedQuery.trim() !== ''
                  ? 'Prueba con otro nombre o marca.'
                  : 'Los productos analizados aparecerán aquí.'
              }
            />
          }
          ListFooterComponent={
            products.isFetchingNextPage ? (
              <View style={styles.footerSpinner}>
                <ActivityIndicator color={colors.primary} />
              </View>
            ) : null
          }
        />
      )}
    </SafeAreaView>
  );
}

function ProductRow({ product }: { product: ProductRef }): JSX.Element {
  return (
    <Pressable
      onPress={() => router.push(`/product/${product.id}`)}
      accessibilityRole="button"
      accessibilityLabel={`Ver detalle de ${product.name}`}
      style={({ pressed }) => [styles.row, pressed && { opacity: 0.7 }]}
    >
      <View style={styles.rowText}>
        <Text style={styles.name}>{product.name}</Text>
        {product.brand !== null ? <Text style={styles.brand}>{product.brand}</Text> : null}
      </View>
      {product.score !== null ? (
        <ScoreBadge
          score={product.score}
          classification={product.classification !== null ? classificationLabels[product.classification] : undefined}
          size="sm"
        />
      ) : (
        <Text style={styles.noScore}>Sin score</Text>
      )}
    </Pressable>
  );
}

function ItemSeparator(): JSX.Element {
  return <View style={styles.separator} />;
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.bg },
  header: { paddingHorizontal: spacing.xl, paddingTop: spacing.lg, gap: 2 },
  headerTitle: { fontSize: 22, fontWeight: '700', color: colors.text },
  headerSubtitle: { fontSize: 13, color: colors.textMuted, marginBottom: spacing.md },
  search: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    backgroundColor: colors.surface,
    color: colors.text,
    fontSize: 15,
    paddingHorizontal: spacing.md,
    paddingVertical: 10,
    marginTop: spacing.sm,
  },
  list: { padding: spacing.lg, paddingBottom: 32 },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.lg,
  },
  rowText: { flex: 1, gap: 2 },
  name: { fontSize: 15, fontWeight: '600', color: colors.text },
  brand: { fontSize: 13, color: colors.textMuted },
  noScore: { fontSize: 12, color: colors.textMuted },
  separator: { height: 12 },
  footerSpinner: { height: 48, alignItems: 'center', justifyContent: 'center' },
});
