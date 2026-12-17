/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL de la API v1, ej: http://localhost:8000/api/v1 */
  readonly VITE_API_URL?: string;
  /** 'false' desactiva el mock; ausente o cualquier otro valor lo activa (default: mock activo) */
  readonly VITE_USE_MOCK?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
