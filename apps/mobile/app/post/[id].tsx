import { useState } from 'react';
import { ActivityIndicator, Alert, FlatList, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useLocalSearchParams, router } from 'expo-router';
import { SafeAreaView } from 'react-native-safe-area-context';
import { RequireAuth } from '../../src/components/guards';
import { Avatar } from '../../src/components/ui/Avatar';
import { Button } from '../../src/components/ui/Button';
import { EmptyState, PageSpinner } from '../../src/components/ui/EmptyState';
import { PostCard } from '../../src/features/feed/PostCard';
import { useDeletePost, useLikeToggle } from '../../src/features/feed/hooks';
import { useAuth } from '../../src/hooks/useAuth';
import { useComments, useCreateComment, usePost } from '../../src/features/post-detail/hooks';
import { timeAgo } from '../../src/lib/format';
import { ApiError, errorMessage } from '../../src/services/backend';
import { colors, radius, spacing } from '../../src/styles/theme';

/**
 * Detalle de post: post + comentarios paginados por cursor + crear comentario
 * optimista — espejo móvil del PostDetailPage del web.
 */

export default function PostDetailPage(): JSX.Element {
  const { id } = useLocalSearchParams<{ id: string }>();
  const postId = typeof id === 'string' ? id : '';
  return (
    <RequireAuth>
      {postId !== '' ? <PostDetailBody postId={postId} /> : <PageSpinner />}
    </RequireAuth>
  );
}

function PostDetailBody({ postId }: { postId: string }): JSX.Element {
  const post = usePost(postId);
  const comments = useComments(postId);
  const createComment = useCreateComment(postId);
  const likeToggle = useLikeToggle();
  const deletePost = useDeletePost();
  const { user } = useAuth();
  const [draft, setDraft] = useState('');
  const [commentError, setCommentError] = useState<string | null>(null);

  if (post.isPending) return <PageSpinner />;

  if (post.isError || post.data === undefined) {
    return (
      <SafeAreaView style={styles.safe}>
        <BackBar />
        <EmptyState
          emoji="🔍"
          title="Post no encontrado"
          description={post.error instanceof ApiError ? errorMessage(post.error) : 'Error de conexión'}
          actionLabel="Volver al feed"
          onAction={() => router.replace('/(tabs)')}
        />
      </SafeAreaView>
    );
  }

  const commentList = comments.data?.pages.flatMap((page) => page.comments) ?? [];

  const submitComment = (): void => {
    const content = draft.trim();
    if (content === '') {
      setCommentError('Escribe un comentario');
      return;
    }
    setCommentError(null);
    createComment.mutate(
      { content },
      {
        onError: (error) => {
          setCommentError(error instanceof ApiError ? errorMessage(error) : 'No se pudo comentar');
        },
        onSuccess: () => setDraft(''),
      },
    );
  };

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <FlatList
        data={commentList}
        keyExtractor={(comment) => comment.id}
        ListHeaderComponent={
          <View>
            <BackBar />
            <View style={styles.postWrap}>
              <PostCard
                post={post.data.post}
                onToggleLike={(target) => void likeToggle.mutate(target)}
                likePending={likeToggle.isPending && likeToggle.variables?.id === post.data.post.id}
                onDelete={
                  user !== null && user.id === post.data.post.user.id
                    ? () =>
                        deletePost.mutate(postId, {
                          onSuccess: () => router.replace('/(tabs)'),
                          onError: (error) =>
                            Alert.alert(
                              'No se pudo eliminar',
                              error instanceof ApiError ? errorMessage(error) : 'Inténtalo de nuevo',
                            ),
                        })
                    : undefined
                }
                deletePending={deletePost.isPending && deletePost.variables === postId}
              />
            </View>
            <Text style={styles.commentsTitle}>Comentarios</Text>
          </View>
        }
        renderItem={({ item }) => (
          <View style={styles.commentRow}>
            <Avatar username={item.user.username} size={28} />
            <View style={styles.commentBody}>
              <Text style={styles.commentMeta}>
                {item.user.username} · {timeAgo(item.created_at)}
              </Text>
              <Text style={styles.commentContent}>{item.content}</Text>
            </View>
          </View>
        )}
        ItemSeparatorComponent={() => <View style={styles.separator} />}
        contentContainerStyle={styles.list}
        onEndReached={() => {
          if (comments.hasNextPage && !comments.isFetchingNextPage) void comments.fetchNextPage();
        }}
        onEndReachedThreshold={0.4}
        ListEmptyComponent={
          comments.isPending ? null : comments.isError ? (
            <EmptyState
              emoji="⚠️"
              title="No pudimos cargar los comentarios"
              description={comments.error instanceof ApiError ? errorMessage(comments.error) : 'Error de conexión'}
              actionLabel="Reintentar"
              onAction={() => void comments.refetch()}
            />
          ) : (
            <EmptyState emoji="💬" title="Sin comentarios" description="Sé el primero en comentar." />
          )
        }
        ListFooterComponent={
          comments.isFetchingNextPage ? (
            <View style={styles.footerSpinner}>
              <ActivityIndicator color={colors.primary} />
            </View>
          ) : null
        }
      />
      <View style={styles.composer}>
        <TextInput
          style={styles.composerInput}
          placeholder="Escribe un comentario…"
          placeholderTextColor={colors.textMuted}
          value={draft}
          onChangeText={setDraft}
          maxLength={1000}
          accessibilityLabel="Nuevo comentario"
        />
        <Button title="Enviar" size="sm" onPress={submitComment} loading={createComment.isPending} />
      </View>
      {commentError !== null ? (
        <Text style={styles.composerError} accessibilityRole="alert">
          {commentError}
        </Text>
      ) : null}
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

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.bg },
  backBar: { paddingHorizontal: spacing.lg, paddingVertical: spacing.md },
  back: { color: colors.primary, fontSize: 15, fontWeight: '600' },
  postWrap: { paddingHorizontal: spacing.lg },
  commentsTitle: { fontSize: 16, fontWeight: '700', color: colors.text, paddingHorizontal: spacing.lg, marginTop: spacing.lg, marginBottom: spacing.sm },
  list: { paddingBottom: 16 },
  commentRow: { flexDirection: 'row', gap: spacing.md, paddingHorizontal: spacing.lg, paddingVertical: spacing.sm },
  commentBody: { flex: 1, gap: 1 },
  commentMeta: { fontSize: 12, color: colors.textMuted },
  commentContent: { fontSize: 14, color: colors.text, lineHeight: 20 },
  separator: { height: 4 },
  footerSpinner: { height: 48, alignItems: 'center', justifyContent: 'center' },
  composer: {
    flexDirection: 'row',
    gap: spacing.sm,
    alignItems: 'center',
    padding: spacing.md,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    backgroundColor: colors.surface,
  },
  composerInput: {
    flex: 1,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    backgroundColor: colors.bg,
    color: colors.text,
    paddingHorizontal: spacing.md,
    paddingVertical: 8,
    fontSize: 14,
  },
  composerError: { color: colors.bad, fontSize: 13, paddingHorizontal: spacing.lg, paddingBottom: spacing.sm },
});
