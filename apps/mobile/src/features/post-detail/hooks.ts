import { useInfiniteQuery, useMutation, useQuery, useQueryClient, type InfiniteData } from '@tanstack/react-query';
import { api } from '../../services/api';
import type { CommentsResponse, CreateCommentRequest, UserRef } from '../../services/schemas';
import { useAuth } from '../../hooks/useAuth';

/** Post individual (detalle) con comments infinitos — espejo del web. */

export function usePost(postId: string) {
  return useQuery({
    queryKey: ['post', postId],
    queryFn: () => api.getPost(postId),
    staleTime: 60 * 1000,
    retry: false,
  });
}

export function useComments(postId: string) {
  return useInfiniteQuery({
    queryKey: ['comments', postId],
    queryFn: ({ pageParam }) => api.getComments(postId, { cursor: pageParam ?? undefined, limit: 20 }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage: CommentsResponse) => lastPage.next_cursor,
  });
}

/** Crear comentario con inserción optimista al inicio de la primera página. */
export function useCreateComment(postId: string) {
  const queryClient = useQueryClient();
  const { user } = useAuth();

  return useMutation({
    mutationFn: (input: CreateCommentRequest) => api.createComment(postId, input),
    onMutate: async (input) => {
      await queryClient.cancelQueries({ queryKey: ['comments', postId] });
      const prev = queryClient.getQueryData<InfiniteData<CommentsResponse, string | null>>(['comments', postId]);
      if (!user) return { prev };
      const optimistic = {
        id: `optimistic-${Date.now()}`,
        post_id: postId,
        user: { id: user.id, username: user.username } satisfies UserRef,
        content: input.content,
        created_at: new Date().toISOString(),
      };
      queryClient.setQueryData<InfiniteData<CommentsResponse, string | null>>(
        ['comments', postId],
        (data) =>
          data
            ? { ...data, pages: [{ ...data.pages[0], comments: [optimistic, ...data.pages[0].comments] }, ...data.pages.slice(1)] }
            : { pages: [{ comments: [optimistic], next_cursor: null }], pageParams: [null] },
      );
      return { prev };
    },
    onError: (_error, _input, context) => {
      if (context?.prev !== undefined) queryClient.setQueryData(['comments', postId], context.prev);
    },
    onSettled: async () => {
      await queryClient.invalidateQueries({ queryKey: ['comments', postId] });
      await queryClient.invalidateQueries({ queryKey: ['post', postId] });
      await queryClient.invalidateQueries({ queryKey: ['feed'] });
    },
  });
}
