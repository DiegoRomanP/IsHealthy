import { Alert, Pressable, StyleSheet, Text, View } from 'react-native';
import { Link, router } from 'expo-router';
import { Image } from 'expo-image';
import { Avatar } from '../../components/ui/Avatar';
import { ScoreBadge } from '../../components/ui/ScoreBadge';
import { timeAgo } from '../../lib/format';
import { postTypeMeta } from '../../lib/labels';
import { classificationLabels } from '../../lib/score';
import { imageUrl } from '../../services/api';
import type { Post } from '../../services/schemas';
import { colors, radius, spacing } from '../../styles/theme';

interface PostCardProps {
  post: Post;
  onToggleLike: (post: Post) => void;
  likePending?: boolean;
  onDelete?: () => void;
  deletePending?: boolean;
}

export function PostCard({
  post,
  onToggleLike,
  likePending = false,
  onDelete,
  deletePending = false,
}: PostCardProps): JSX.Element {
  const imageSrc = post.image_id !== null ? imageUrl(post.image_id) : null;
  const product = post.product;
  const alternative = post.alternative_product ?? null;
  const typeBadge = postTypeMeta[post.post_type];

  const confirmDelete = (): void => {
    if (onDelete === undefined) return;
    Alert.alert('Eliminar publicación', 'Esta acción no se puede deshacer.', [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Eliminar', style: 'destructive', onPress: onDelete },
    ]);
  };

  return (
    <View style={styles.card}>
      <View style={styles.header}>
        <Avatar username={post.user.username} size={36} />
        <View style={styles.headerText}>
          <Text style={styles.username}>{post.user.username}</Text>
          <Text style={styles.time}>{timeAgo(post.created_at)}</Text>
        </View>
        <View style={[styles.typeBadge, { backgroundColor: typeBadge.bg }]}>
          <Text style={[styles.typeBadgeText, { color: typeBadge.fg }]}>{typeBadge.label}</Text>
        </View>
        {onDelete !== undefined ? (
          <Pressable
            onPress={confirmDelete}
            disabled={deletePending}
            accessibilityRole="button"
            accessibilityLabel="Eliminar publicación"
            style={({ pressed }) => [(deletePending || pressed) && { opacity: 0.6 }]}
          >
            <Text style={styles.deleteText}>{deletePending ? 'Eliminando…' : 'Eliminar'}</Text>
          </Pressable>
        ) : null}
      </View>

      {post.content !== null && post.content !== '' ? <Text style={styles.content}>{post.content}</Text> : null}

      {imageSrc !== null ? (
        <Image source={{ uri: imageSrc }} style={styles.image} contentFit="cover" recyclingKey={post.image_id ?? undefined} />
      ) : null}

      {product !== null ? (
        <Pressable
          onPress={() => router.push(`/product/${product.id}`)}
          accessibilityRole="button"
          accessibilityLabel={`Ver producto ${product.name}`}
          style={({ pressed }) => [styles.productChip, pressed && { opacity: 0.7 }]}
        >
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
        </Pressable>
      ) : null}

      {alternative !== null ? (
        <Pressable
          onPress={() => router.push(`/product/${alternative.id}`)}
          accessibilityRole="button"
          accessibilityLabel={`Ver alternativa ${alternative.name}`}
          style={({ pressed }) => [styles.altCard, pressed && { opacity: 0.75 }]}
        >
          <View style={styles.productChipText}>
            <Text style={styles.altLabel}>Alternativa más saludable</Text>
            <Text style={styles.productName}>{alternative.name}</Text>
            {alternative.brand !== null ? <Text style={styles.productBrand}>{alternative.brand}</Text> : null}
          </View>
          {alternative.score !== null ? (
            <ScoreBadge
              score={alternative.score}
              classification={alternative.classification !== null ? classificationLabels[alternative.classification] : undefined}
              size="sm"
            />
          ) : null}
        </Pressable>
      ) : null}

      <View style={styles.footer}>
        <Pressable
          onPress={() => onToggleLike(post)}
          disabled={likePending}
          accessibilityRole="button"
          accessibilityLabel={post.liked_by_me ? 'Quitar me gusta' : 'Me gusta'}
          style={({ pressed }) => [styles.likeButton, (likePending || pressed) && { opacity: 0.6 }]}
        >
          <Text style={[styles.likeIcon, post.liked_by_me && styles.likeIconActive]}>
            {post.liked_by_me ? '❤️' : '🤍'}
          </Text>
          <Text style={[styles.likeCount, post.liked_by_me && styles.likeCountActive]}>{post.likes_count}</Text>
        </Pressable>
        <Link href={`/post/${post.id}`} style={styles.commentsLink}>
          <Text style={styles.commentsCount}>💬 {post.comments_count}</Text>
        </Link>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.lg,
    gap: spacing.md,
  },
  header: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  headerText: { gap: 1, flex: 1 },
  typeBadge: {
    borderRadius: 999,
    borderWidth: 1,
    borderColor: colors.border,
    paddingHorizontal: spacing.sm,
    paddingVertical: 3,
  },
  typeBadgeText: { fontSize: 11, fontWeight: '700' },
  deleteText: { fontSize: 13, color: colors.bad, fontWeight: '600' },
  username: { fontWeight: '700', fontSize: 15, color: colors.text },
  time: { fontSize: 12, color: colors.textMuted },
  content: { fontSize: 15, color: colors.text, lineHeight: 21 },
  image: {
    width: '100%',
    height: 200,
    borderRadius: radius.sm,
    backgroundColor: colors.bg,
  },
  productChip: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: colors.bg,
    borderRadius: radius.sm,
    padding: spacing.md,
    gap: spacing.md,
  },
  altCard: {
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
  altLabel: { fontSize: 11, fontWeight: '700', color: colors.ok },
  productChipText: { flex: 1, gap: 1 },
  productName: { fontWeight: '600', fontSize: 14, color: colors.text },
  productBrand: { fontSize: 12, color: colors.textMuted },
  footer: { flexDirection: 'row', alignItems: 'center', gap: spacing.xl },
  likeButton: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  likeIcon: { fontSize: 16 },
  likeIconActive: {},
  likeCount: { fontSize: 14, color: colors.textMuted, fontWeight: '600' },
  likeCountActive: { color: colors.like },
  commentsLink: {},
  commentsCount: { fontSize: 14, color: colors.textMuted, fontWeight: '600' },
});
