import {
  useInfiniteQuery,
  useMutation,
  useQueryClient,
  type InfiniteData,
  type QueryKey,
} from '@tanstack/react-query';
import { api } from '../../services/api';
import type { FeedResponse, Post, PostResponse, PostType } from '../../services/schemas';

export function useFeed(postType?: PostType) {
  return useInfiniteQuery({
    queryKey: ['feed', postType ?? 'all'],
    queryFn: ({ pageParam }) =>
      api.getFeed({
        cursor: pageParam ?? undefined,
        limit: 20,
        ...(postType !== undefined ? { post_type: postType } : {}),
      }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage: FeedResponse) => lastPage.next_cursor,
    staleTime: 30 * 1000,
  });
}

type PostUpdater = (post: Post) => Post;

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
      const prevFeeds = queryClient.getQueriesData<InfiniteData<FeedResponse, string | null>>({
        queryKey: ['feed'],
      });
      const prevPost = queryClient.getQueryData<PostResponse>(['post', post.id]);
      const next = (target: Post): Post => ({
        ...target,
        liked_by_me: !target.liked_by_me,
        likes_count: Math.max(0, target.likes_count + (target.liked_by_me ? -1 : 1)),
      });
      for (const [key, data] of prevFeeds) {
        queryClient.setQueryData<InfiniteData<FeedResponse, string | null>>(
          key,
          updatePostEverywhere(data, post.id, next),
        );
      }
      if (prevPost) {
        queryClient.setQueryData<PostResponse>(['post', post.id], { post: next(prevPost.post) });
      }
      return { prevFeeds, prevPost, postId: post.id };
    },
    onError: (_error, _post, context) => {
      if (context?.prevFeeds) {
        for (const [key, data] of context.prevFeeds) {
          queryClient.setQueryData(key as QueryKey, data);
        }
      }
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

export function useDeletePost() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (postId: string) => api.deletePost(postId),
    onMutate: async (postId) => {
      await queryClient.cancelQueries({ queryKey: ['feed'] });
      const prevFeeds = queryClient.getQueriesData<InfiniteData<FeedResponse, string | null>>({
        queryKey: ['feed'],
      });
      for (const [key, data] of prevFeeds) {
        if (data !== undefined) {
          queryClient.setQueryData<InfiniteData<FeedResponse, string | null>>(key, {
            ...data,
            pages: data.pages.map((page) => ({
              ...page,
              posts: page.posts.filter((post) => post.id !== postId),
            })),
          });
        }
      }
      return { prevFeeds };
    },
    onError: (_error, _postId, context) => {
      if (context?.prevFeeds) {
        for (const [key, data] of context.prevFeeds) {
          queryClient.setQueryData(key as QueryKey, data);
        }
      }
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
