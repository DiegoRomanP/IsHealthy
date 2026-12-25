import { useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  FlatList,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { EmptyState, PageSpinner } from '../../src/components/ui/EmptyState';
import { PostCard } from '../../src/features/feed/PostCard';
import { useDeletePost, useFeed, useLikeToggle } from '../../src/features/feed/hooks';
import { useAuth } from '../../src/hooks/useAuth';
import { ApiError, errorMessage } from '../../src/services/backend';
import type { PostType } from '../../src/services/schemas';
import { colors, spacing } from '../../src/styles/theme';

const FEED_FILTERS: Array<{ label: string; value: PostType | undefined }> = [
  { label: 'Todas', value: undefined },
  { label: 'Alertas', value: 'warning' },
  { label: 'Engañosos', value: 'misleading_claim' },
  { label: 'Alternativas', value: 'alternative' },
  { label: 'Reseñas', value: 'review' },
];

export default function FeedPage(): JSX.Element {
  const [selectedType, setSelectedType] = useState<PostType | undefined>(undefined);
  const feed = useFeed(selectedType);
  const likeToggle = useLikeToggle();
  const deletePost = useDeletePost();
  const { user } = useAuth();

  const posts = feed.data?.pages.flatMap((page) => page.posts) ?? [];
  const likePendingPostId = likeToggle.isPending
    ? likeToggle.variables?.id ?? null
    : null;

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        style={styles.filterScroll}
        contentContainerStyle={styles.filterRow}
      >
        {FEED_FILTERS.map((filter) => {
          const active = selectedType === filter.value;
          return (
            <Pressable
              key={filter.label}
              onPress={() => setSelectedType(filter.value)}
              accessibilityRole="button"
              accessibilityState={{ selected: active }}
              style={[styles.filterChip, active && styles.filterChipActive]}
            >
              <Text style={[styles.filterChipText, active && styles.filterChipTextActive]}>
                {filter.label}
              </Text>
            </Pressable>
          );
        })}
      </ScrollView>

      {feed.isPending ? (
        <PageSpinner />
      ) : feed.isError ? (
        <EmptyState
          emoji="⚠️"
          title="No pudimos cargar el feed"
          description={feed.error instanceof ApiError ? errorMessage(feed.error) : 'Error de conexión'}
          actionLabel="Reintentar"
          onAction={() => void feed.refetch()}
        />
      ) : (
        <FlatList
          data={posts}
          keyExtractor={(post) => post.id}
          renderItem={({ item }) => (
            <PostCard
              post={item}
              onToggleLike={(post) => void likeToggle.mutate(post)}
              likePending={likePendingPostId === item.id}
              onDelete={
                user !== null && user.id === item.user.id
                  ? () =>
                      deletePost.mutate(item.id, {
                        onError: (error) =>
                          Alert.alert(
                            'No se pudo eliminar',
                            error instanceof ApiError ? errorMessage(error) : 'Inténtalo de nuevo',
                          ),
                      })
                  : undefined
              }
              deletePending={deletePost.isPending && deletePost.variables === item.id}
            />
          )}
          contentContainerStyle={styles.list}
          ItemSeparatorComponent={ItemSeparator}
          onEndReached={() => {
            if (feed.hasNextPage && !feed.isFetchingNextPage) void feed.fetchNextPage();
          }}
          onEndReachedThreshold={0.4}
          ListEmptyComponent={
            <EmptyState
              emoji="🥗"
              title="Sin publicaciones en esta categoría"
              description="Prueba otro filtro o comparte una nueva alerta."
            />
          }
          ListFooterComponent={
            feed.isFetchingNextPage ? (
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

function ItemSeparator(): JSX.Element {
  return <View style={styles.separator} />;
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.bg },
  filterScroll: { flexGrow: 0, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.border },
  filterRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
  },
  filterChip: {
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: 999,
    paddingHorizontal: spacing.md,
    paddingVertical: 7,
  },
  filterChipActive: {
    backgroundColor: colors.primary,
    borderColor: colors.primary,
  },
  filterChipText: { fontSize: 13, fontWeight: '600', color: colors.text },
  filterChipTextActive: { color: '#ffffff' },
  list: { padding: 16, paddingBottom: 32 },
  separator: { height: 12 },
  footerSpinner: { height: 48, alignItems: 'center', justifyContent: 'center' },
});
