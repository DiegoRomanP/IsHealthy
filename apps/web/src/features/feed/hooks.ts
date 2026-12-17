import { useCallback } from 'react';
import {
  useInfiniteQuery,
  useMutation,
  useQueryClient,
  type InfiniteData,
} from '@tanstack/react-query';
import { api } from '../../services/api';
import type { FeedResponse, LikeResponse, Post, PostResponse } from '../../services/schemas';

/** Feed con scroll infinito: cursor keyset, staleTime 30 s. */
export function useFeed() {
  return useInfiniteQuery({
    queryKey: ['feed'],
    queryFn: ({ pageParam }) =>
      api.getFeed({
        cursor: pageParam === null ? undefined : pageParam,
        limit: 20,
      }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor,
    staleTime: 30_000,
  });
}

interface LikeState {
  liked_by_me: boolean;
  likes_count: number;
}

interface LikeToggleVariables {
  postId: string;
  like: boolean;
}

interface LikeToggleContext {
  prev: LikeState | null;
}

function readLikeState(queryClient: ReturnType<typeof useQueryClient>, postId: string): LikeState | null {
  const detail = queryClient.getQueryData<PostResponse>(['post', postId]);
  if (detail !== undefined) {
    return { liked_by_me: detail.post.liked_by_me, likes_count: detail.post.likes_count };
  }
  const feed = queryClient.getQueryData<InfiniteData<FeedResponse, string | null>>(['feed']);
  if (feed !== undefined) {
    for (const page of feed.pages) {
      const post = page.posts.find((item) => item.id === postId);
      if (post !== undefined) {
        return { liked_by_me: post.liked_by_me, likes_count: post.likes_count };
      }
    }
  }
  return null;
}

function applyLikeState(post: Post, postId: string, next: LikeState): Post {
  return post.id === postId ? { ...post, ...next } : post;
}

function writeLikeState(
  queryClient: ReturnType<typeof useQueryClient>,
  postId: string,
  next: LikeState,
): void {
  queryClient.setQueriesData<InfiniteData<FeedResponse, string | null>>(
    { queryKey: ['feed'] },
    (data) =>
      data === undefined
        ? data
        : {
            ...data,
            pages: data.pages.map((page) => ({
              ...page,
              posts: page.posts.map((post) => applyLikeState(post, postId, next)),
            })),
          },
  );
  const detail = queryClient.getQueryData<PostResponse>(['post', postId]);
  if (detail !== undefined) {
    queryClient.setQueryData<PostResponse>(['post', postId], {
      post: applyLikeState(detail.post, postId, next),
    });
  }
}

/**
 * Like/unlike con optimistic update (feed + detalle) y rollback en error.
 * Idempotente en el backend: un 409/422 se resuelve con la invalidación final.
 */
export function useLikeToggle() {
  const queryClient = useQueryClient();

  const mutation = useMutation<LikeResponse | void, Error, LikeToggleVariables, LikeToggleContext>({
    mutationFn: ({ postId, like }) => (like ? api.likePost(postId) : api.unlikePost(postId)),
    onMutate: async ({ postId, like }) => {
      await queryClient.cancelQueries({ queryKey: ['feed'] });
      await queryClient.cancelQueries({ queryKey: ['post', postId] });
      const prev = readLikeState(queryClient, postId);
      const next: LikeState =
        prev === null
          ? { liked_by_me: like, likes_count: like ? 1 : 0 }
          : {
              liked_by_me: like,
              likes_count: Math.max(0, prev.likes_count + (like ? 1 : -1)),
            };
      writeLikeState(queryClient, postId, next);
      return { prev };
    },
    onError: (_error, { postId }, context) => {
      if (context?.prev !== null && context?.prev !== undefined) {
        writeLikeState(queryClient, postId, context.prev);
      }
    },
    onSettled: (_data, _error, { postId }) => {
      void queryClient.invalidateQueries({ queryKey: ['feed'] });
      void queryClient.invalidateQueries({ queryKey: ['post', postId] });
    },
  });

  const toggleLike = useCallback(
    (post: Post) => {
      mutation.mutate({ postId: post.id, like: !post.liked_by_me });
    },
    [mutation],
  );

  const pendingPostId = mutation.isPending ? mutation.variables?.postId ?? null : null;

  return { toggleLike, pendingPostId };
}
