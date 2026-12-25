import { useInfiniteQuery, useQuery } from '@tanstack/react-query';
import { api } from '../../services/api';
import type { ProductsResponse } from '../../services/schemas';

/** Búsqueda paginada de productos (GET /products?q=) — espejo del contrato v1. */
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

/** Detalle de producto (GET /products/{id}). */
export function useProduct(id: string) {
  return useQuery({
    queryKey: ['product', id],
    queryFn: () => api.getProduct(id),
    enabled: id !== '',
    staleTime: 60 * 1000,
    retry: false,
  });
}
