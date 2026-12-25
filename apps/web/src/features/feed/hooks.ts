import { useCallback } from 'react';
import {
  useInfiniteQuery,
  useMutation,
  useQueryClient,
  type InfiniteData,
  type QueryKey,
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
 * Like/unlike con optimistic update (feed + detalle) y rollback por post en error.
 * Cada post tiene su propia instancia de hook/mutación (postId en mutationKey),
 * de modo que likes concurrentes en posts distintos no comparten estado pending
 * ni se pisan entre sí. Al confirmar se escribe la respuesta autoritativa y al
 * terminar se invalida ['feed'] para reconciliar con el servidor.
 */
export function useLikeToggle(postId?: string) {
  const queryClient = useQueryClient();

  const mutation = useMutation<LikeResponse | void, Error, LikeToggleVariables, LikeToggleContext>({
    mutationKey: ['like', postId ?? '*'],
    mutationFn: ({ postId, like }) => (like ? api.likePost(postId) : api.unlikePost(postId)),
    onMutate: async ({ postId, like }) => {
      await Promise.all([
        queryClient.cancelQueries({ queryKey: ['post', postId] }),
        queryClient.cancelQueries({ queryKey: ['feed'] }),
      ]);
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
    onSuccess: (data, { postId }) => {
      if (data !== undefined) {
        writeLikeState(queryClient, postId, {
          liked_by_me: data.liked_by_me,
          likes_count: data.likes_count,
        });
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ['feed'] });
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

interface DeletePostContext {
  previous: Array<[QueryKey, InfiniteData<FeedResponse, string | null> | undefined]>;
}

/** Borra un post propio con actualización optimista del feed y rollback en error. */
export function useDeletePost() {
  const queryClient = useQueryClient();

  return useMutation<void, Error, string, DeletePostContext>({
    mutationKey: ['deletePost'],
    mutationFn: (postId) => api.deletePost(postId),
    onMutate: async (postId) => {
      await queryClient.cancelQueries({ queryKey: ['feed'] });
      const previous = queryClient.getQueriesData<InfiniteData<FeedResponse, string | null>>({
        queryKey: ['feed'],
      });
      queryClient.setQueriesData<InfiniteData<FeedResponse, string | null>>(
        { queryKey: ['feed'] },
        (data) =>
          data === undefined
            ? data
            : {
                ...data,
                pages: data.pages.map((page) => ({
                  ...page,
                  posts: page.posts.filter((post) => post.id !== postId),
                })),
              },
      );
      return { previous };
    },
    onError: (_error, _postId, context) => {
      if (context === undefined) return;
      for (const [queryKey, data] of context.previous) {
        queryClient.setQueryData(queryKey, data);
      }
    },
    onSettled: (_data, error, postId) => {
      if (error === null) {
        queryClient.removeQueries({ queryKey: ['post', postId] });
        void queryClient.invalidateQueries({ queryKey: ['feed'] });
      }
    },
  });
}
