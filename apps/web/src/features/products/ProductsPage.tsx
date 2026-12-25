import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useInfiniteQuery } from '@tanstack/react-query';
import { api } from '../../services/api';
import { errorMessage } from '../../services/backend';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';
import { useInView } from '../../hooks/useInView';
import { Button, EmptyState, Input, PageSpinner, ScoreBadge, Spinner } from '../../components/ui';

/** Búsqueda de productos (GET /products?q=) con debounce y paginación por cursor. */
export default function ProductsPage(): JSX.Element {
  const [query, setQuery] = useState('');
  const debouncedQuery = useDebouncedValue(query.trim(), 300);

  const productsQuery = useInfiniteQuery({
    queryKey: ['products', debouncedQuery],
    queryFn: ({ pageParam }) =>
      api.searchProducts({
        q: debouncedQuery === '' ? undefined : debouncedQuery,
        cursor: pageParam === null ? undefined : pageParam,
        limit: 20,
      }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor,
    staleTime: 30_000,
  });

  const products = productsQuery.data?.pages.flatMap((page) => page.products) ?? [];

  const sentinelRef = useInView<HTMLDivElement>(() => {
    if (productsQuery.hasNextPage && !productsQuery.isFetchingNextPage) {
      void productsQuery.fetchNextPage();
    }
  });

  return (
    <>
      <div className="page-header">
        <h1 className="page-title">Productos</h1>
        <p className="page-subtitle">Busca por nombre o marca y revisa el score de cada producto.</p>
      </div>
      <div className="search-bar">
        <Input
          label="Buscar producto"
          type="search"
          placeholder="Ej. barrita, yogur, NutriBar…"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </div>
      {productsQuery.isPending ? (
        <PageSpinner label="Buscando productos…" />
      ) : productsQuery.isError ? (
        <EmptyState
          emoji="⚠️"
          title="No se pudieron cargar los productos"
          description={errorMessage(productsQuery.error)}
          action={<Button onClick={() => void productsQuery.refetch()}>Reintentar</Button>}
        />
      ) : products.length === 0 ? (
        <EmptyState
          emoji="🔍"
          title="Sin resultados"
          description={
            debouncedQuery === ''
              ? 'Aún no hay productos analizados.'
              : `No encontramos productos para “${debouncedQuery}”.`
          }
        />
      ) : (
        <>
          <div className="product-list">
            {products.map((product) => (
              <Link key={product.id} to={`/products/${product.id}`} className="card product-row">
                <ScoreBadge
                  score={product.score}
                  classification={product.classification}
                  size="sm"
                />
                <span className="product-row__name">
                  {product.name}
                  {product.brand !== null ? ` · ${product.brand}` : ''}
                </span>
              </Link>
            ))}
          </div>
          {productsQuery.hasNextPage ? (
            <div ref={sentinelRef} className="feed-sentinel" aria-hidden="true">
              {productsQuery.isFetchingNextPage ? <Spinner /> : null}
            </div>
          ) : null}
        </>
      )}
    </>
  );
}
