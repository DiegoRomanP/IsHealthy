import { ActivityIndicator, Alert, FlatList, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { EmptyState, PageSpinner } from '../../src/components/ui/EmptyState';
import { PostCard } from '../../src/features/feed/PostCard';
import { useDeletePost, useFeed, useLikeToggle } from '../../src/features/feed/hooks';
import { useAuth } from '../../src/hooks/useAuth';
import { ApiError, errorMessage } from '../../src/services/backend';
import { colors } from '../../src/styles/theme';

/**
 * Feed con FlatList + onEndReached (paginación por cursor) y like optimista —
 * espejo móvil del FeedPage del web.
 */

export default function FeedPage(): JSX.Element {
  const feed = useFeed();
  const likeToggle = useLikeToggle();
  const deletePost = useDeletePost();
  const { user } = useAuth();

  if (feed.isPending) return <PageSpinner />;

  if (feed.isError) {
    return (
      <EmptyState
        emoji="⚠️"
        title="No pudimos cargar el feed"
        description={feed.error instanceof ApiError ? errorMessage(feed.error) : 'Error de conexión'}
        actionLabel="Reintentar"
        onAction={() => void feed.refetch()}
      />
    );
  }

  const posts = feed.data?.pages.flatMap((page) => page.posts) ?? [];
  const likePendingPostId = likeToggle.isPending
    ? likeToggle.variables?.id ?? null
    : null;

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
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
            title="Todavía no hay nada por aquí"
            description="Cuando alguien publique, lo verás en el feed."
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
    </SafeAreaView>
  );
}

function ItemSeparator(): JSX.Element {
  return <View style={styles.separator} />;
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.bg },
  list: { padding: 16, paddingBottom: 32 },
  separator: { height: 12 },
  footerSpinner: { height: 48, alignItems: 'center', justifyContent: 'center' },
});
