import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../services/api';
import type { ProductsResponse, VerifyProductRequest } from '../../services/schemas';

export function useProductSearch(query: string) {
  const q = query.trim();
  return useInfiniteQuery({
    queryKey: ['products', q],
    queryFn: ({ pageParam }) =>
      api.searchProducts({
        ...(q !== '' ? { q } : {}),
        cursor: pageParam ?? undefined,
        limit: 20,
      }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage: ProductsResponse) => lastPage.next_cursor,
    staleTime: 30 * 1000,
  });
}

export function useProduct(id: string) {
  return useQuery({
    queryKey: ['product', id],
    queryFn: () => api.getProduct(id),
    enabled: id !== '',
    staleTime: 60 * 1000,
    retry: false,
  });
}

export function useProductAlternatives(productId: string, limit = 10) {
  return useQuery({
    queryKey: ['product-alternatives', productId, limit],
    queryFn: () => api.getProductAlternatives(productId, limit),
    enabled: productId !== '',
    staleTime: 60 * 1000,
    retry: false,
  });
}

export function useVerifyProduct(productId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: VerifyProductRequest) => api.verifyProduct(productId, input),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['product', productId] });
    },
  });
}
