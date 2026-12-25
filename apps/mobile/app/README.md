# IsFitNess Mobile

App móvil de IsFitNess construida con React Native + Expo (TypeScript),
espejo del cliente web sobre el contrato v1 (`.docs/backend/api.md`).

## Desarrollo

```bash
pnpm install
pnpm dev:mobile   # expo start
```

## Rutas

- `(auth)/login`, `(auth)/register` — autenticación (guards `RequireAnon`).
- `(tabs)/index` — feed paginado, like optimista y borrado de posts propios.
- `(tabs)/analyze` — foto de envase → `POST /analysis`.
- `(tabs)/products` — búsqueda de productos (`GET /products?q=`) con debounce.
- `(tabs)/profile` — datos de `/auth/me` y cierre de sesión.
- `post/[id]` — detalle con comentarios; `product/[id]` — detalle de producto;
  `compose` — publicar post.

## Tokens de sesión

`src/services/token.ts` define la interfaz `TokenStorage` (`getItem` / `setItem` /
`removeItem`) y usa un adapter de `AsyncStorage` por defecto, porque
`expo-secure-store` no está en `package.json`. Cuando se instale, registrar un
adapter basado en `SecureStore` (Keychain/Keystore) con `setTokenStorage(...)`
antes del primer render (p. ej. en `app/_layout.tsx`), sin tocar el resto de la
app.

## Errores de sesión

Un fallo no-401 de `GET /auth/me` (red/5xx) deja `status: 'error'` en
`useAuth` y los guards muestran un estado con **Reintentar** y **Cerrar sesión**
en lugar de mandar a login o descartar el token. Solo un 401 limpia la sesión.
