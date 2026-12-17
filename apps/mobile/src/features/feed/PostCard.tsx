import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Link } from 'expo-router';
import { Image } from 'expo-image';
import { Avatar } from '../../components/ui/Avatar';
import { ScoreBadge } from '../../components/ui/ScoreBadge';
import { timeAgo } from '../../lib/format';
import { classificationLabels } from '../../lib/score';
import { imageUrl } from '../../services/api';
import type { Post } from '../../services/schemas';
import { colors, radius, spacing } from '../../styles/theme';

/**
 * Tarjeta de post del feed — espejo del PostCard del web: like optimista,
 * chip de producto con ScoreBadge y enlace al detalle para comentarios.
 */

interface PostCardProps {
  post: Post;
  onToggleLike: (post: Post) => void;
  likePending?: boolean;
}

export function PostCard({ post, onToggleLike, likePending = false }: PostCardProps): JSX.Element {
  const imageSrc = post.image_id !== null ? imageUrl(post.image_id) : null;
  return (
    <View style={styles.card}>
      <View style={styles.header}>
        <Avatar username={post.user.username} size={36} />
        <View style={styles.headerText}>
          <Text style={styles.username}>{post.user.username}</Text>
          <Text style={styles.time}>{timeAgo(post.created_at)}</Text>
        </View>
      </View>

      {post.content !== null && post.content !== '' ? <Text style={styles.content}>{post.content}</Text> : null}

      {imageSrc !== null ? (
        <Image source={{ uri: imageSrc }} style={styles.image} contentFit="cover" recyclingKey={post.image_id ?? undefined} />
      ) : null}

      {post.product !== null ? (
        <View style={styles.productChip}>
          <View style={styles.productChipText}>
            <Text style={styles.productName}>{post.product.name}</Text>
            <Text style={styles.productBrand}>{post.product.brand}</Text>
          </View>
          <ScoreBadge
            score={post.product.score}
            classification={classificationLabels[post.product.classification]}
            size="sm"
          />
        </View>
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
  header: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  headerText: { gap: 1 },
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
