import {
  useInfiniteQuery,
  useMutation,
  useQueryClient,
  type InfiniteData,
} from '@tanstack/react-query';
import { api } from '../../services/api';
import type { FeedResponse, Post, PostResponse } from '../../services/schemas';

/** Feed con paginación keyset por cursor — espejo del useFeed del web. */

export function useFeed() {
  return useInfiniteQuery({
    queryKey: ['feed'],
    queryFn: ({ pageParam }) => api.getFeed({ cursor: pageParam ?? undefined, limit: 20 }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage: FeedResponse) => lastPage.next_cursor,
    staleTime: 30 * 1000,
  });
}

type PostUpdater = (post: Post) => Post;

/** Aplica el cambio a todas las copias del post: páginas del feed y detalle. */
function updatePostEverywhere(
  data: InfiniteData<FeedResponse, string | null> | undefined,
  postId: string,
  updater: PostUpdater,
): InfiniteData<FeedResponse, string | null> | undefined {
  if (!data) return data;
  return {
    ...data,
    pages: data.pages.map((page) => ({
      ...page,
      posts: page.posts.map((post) => (post.id === postId ? updater(post) : post)),
    })),
  };
}

/** Like con update optimista en feed y detalle, rollback si falla. */
export function useLikeToggle() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (post: Post) => {
      if (post.liked_by_me) {
        await api.unlikePost(post.id);
        return { post_id: post.id, likes_count: Math.max(0, post.likes_count - 1), liked_by_me: false };
      }
      return api.likePost(post.id);
    },
    onMutate: async (post) => {
      await queryClient.cancelQueries({ queryKey: ['feed'] });
      await queryClient.cancelQueries({ queryKey: ['post', post.id] });
      const prevFeed = queryClient.getQueryData<InfiniteData<FeedResponse, string | null>>(['feed']);
      // usePost guarda PostResponse ({ post }) bajo ['post', postId], no un Post plano.
      const prevPost = queryClient.getQueryData<PostResponse>(['post', post.id]);
      const next = (target: Post): Post => ({
        ...target,
        liked_by_me: !target.liked_by_me,
        likes_count: Math.max(0, target.likes_count + (target.liked_by_me ? -1 : 1)),
      });
      queryClient.setQueryData<InfiniteData<FeedResponse, string | null>>(
        ['feed'],
        updatePostEverywhere(prevFeed, post.id, next),
      );
      if (prevPost) {
        queryClient.setQueryData<PostResponse>(['post', post.id], { post: next(prevPost.post) });
      }
      return { prevFeed, prevPost, postId: post.id };
    },
    onError: (_error, _post, context) => {
      if (context?.prevFeed !== undefined) queryClient.setQueryData(['feed'], context.prevFeed);
      if (context?.prevPost !== undefined) {
        queryClient.setQueryData(['post', context.postId], context.prevPost);
      }
    },
    onSettled: async (_data, _error, post) => {
      await queryClient.invalidateQueries({ queryKey: ['feed'] });
      await queryClient.invalidateQueries({ queryKey: ['post', post.id] });
    },
  });
}

/** Borra el post propio con update optimista del feed y rollback si falla. */
export function useDeletePost() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (postId: string) => api.deletePost(postId),
    onMutate: async (postId) => {
      await queryClient.cancelQueries({ queryKey: ['feed'] });
      const prevFeed = queryClient.getQueryData<InfiniteData<FeedResponse, string | null>>(['feed']);
      if (prevFeed !== undefined) {
        queryClient.setQueryData<InfiniteData<FeedResponse, string | null>>(['feed'], {
          ...prevFeed,
          pages: prevFeed.pages.map((page) => ({
            ...page,
            posts: page.posts.filter((post) => post.id !== postId),
          })),
        });
      }
      return { prevFeed };
    },
    onError: (_error, _postId, context) => {
      if (context?.prevFeed !== undefined) queryClient.setQueryData(['feed'], context.prevFeed);
    },
    onSuccess: (_data, postId) => {
      queryClient.removeQueries({ queryKey: ['post', postId] });
      queryClient.removeQueries({ queryKey: ['comments', postId] });
    },
    onSettled: async () => {
      await queryClient.invalidateQueries({ queryKey: ['feed'] });
    },
  });
}
