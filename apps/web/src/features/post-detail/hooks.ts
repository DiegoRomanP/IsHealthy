import {
  useInfiniteQuery,
  useMutation,
  useQueryClient,
  type InfiniteData,
} from '@tanstack/react-query';
import { api } from '../../services/api';
import type { Comment, CommentsResponse, MeResponse } from '../../services/schemas';

/** Comentarios de un post con paginación por cursor (DESC). */
export function useComments(postId: string) {
  return useInfiniteQuery({
    queryKey: ['comments', postId],
    queryFn: ({ pageParam }) =>
      api.getComments(postId, {
        cursor: pageParam === null ? undefined : pageParam,
        limit: 20,
      }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor,
    staleTime: 30_000,
  });
}

/**
 * Crear comentario con optimistic update: se inserta al frente de la primera
 * página usando el usuario de la caché de 'me'; rollback y re-fetch en error.
 */
export function useCreateComment(postId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (content: string) => api.createComment(postId, { content }),
    onMutate: async (content) => {
      await queryClient.cancelQueries({ queryKey: ['comments', postId] });
      const prev = queryClient.getQueryData<InfiniteData<CommentsResponse, string | null>>([
        'comments',
        postId,
      ]);
      const me = queryClient.getQueryData<MeResponse>(['me']);
      if (prev !== undefined && me !== undefined) {
        const optimistic: Comment = {
          id: `optimistic-${Date.now()}-${Math.random().toString(36).slice(2)}`,
          post_id: postId,
          user: { id: me.user.id, username: me.user.username },
          content,
          created_at: new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'),
        };
        queryClient.setQueryData<InfiniteData<CommentsResponse, string | null>>(
          ['comments', postId],
          {
            ...prev,
            pages:
              prev.pages.length > 0
                ? [
                    { ...prev.pages[0], comments: [optimistic, ...prev.pages[0].comments] },
                    ...prev.pages.slice(1),
                  ]
                : [{ comments: [optimistic], next_cursor: null }],
          },
        );
      }
      return { prev };
    },
    onError: (_error, _content, context) => {
      if (context?.prev !== undefined) {
        queryClient.setQueryData(['comments', postId], context.prev);
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ['comments', postId] });
      void queryClient.invalidateQueries({ queryKey: ['post', postId] });
      void queryClient.invalidateQueries({ queryKey: ['feed'] });
    },
  });
}
