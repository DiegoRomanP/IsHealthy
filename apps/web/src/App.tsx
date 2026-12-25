import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { PageSpinner } from './components/ui';
import { AppLayout } from './components/AppLayout';
import { RequireAnon, RequireAuth } from './features/auth/guards';

// Code-splitting: cada página es un chunk lazy.
const LoginPage = lazy(() => import('./features/auth/LoginPage'));
const RegisterPage = lazy(() => import('./features/auth/RegisterPage'));
const FeedPage = lazy(() => import('./features/feed/FeedPage'));
const PostDetailPage = lazy(() => import('./features/post-detail/PostDetailPage'));
const AnalyzePage = lazy(() => import('./features/analyze/AnalyzePage'));
const ComposePage = lazy(() => import('./features/compose/ComposePage'));
const ProductsPage = lazy(() => import('./features/products/ProductsPage'));
const ProductDetailPage = lazy(() => import('./features/products/ProductDetailPage'));
const ProfilePage = lazy(() => import('./features/profile/ProfilePage'));

export default function App(): JSX.Element {
  return (
    <Suspense fallback={<PageSpinner label="Cargando…" />}>
      <Routes>
        <Route
          path="/login"
          element={
            <RequireAnon>
              <LoginPage />
            </RequireAnon>
          }
        />
        <Route
          path="/register"
          element={
            <RequireAnon>
              <RegisterPage />
            </RequireAnon>
          }
        />
        <Route
          element={
            <RequireAuth>
              <AppLayout />
            </RequireAuth>
          }
        >
          <Route index path="/" element={<FeedPage />} />
          <Route path="/posts/:id" element={<PostDetailPage />} />
          <Route path="/analyze" element={<AnalyzePage />} />
          <Route path="/compose" element={<ComposePage />} />
          <Route path="/products" element={<ProductsPage />} />
          <Route path="/products/:id" element={<ProductDetailPage />} />
          <Route path="/profile" element={<ProfilePage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
