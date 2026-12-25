import AsyncStorage from '@react-native-async-storage/async-storage';

const TOKEN_KEY = 'isfitness_token';

/**
 * Almacenamiento del JWT de sesión (espejo del token en localStorage del web,
 * apps/web/src/services/token.ts). Todas las ops son async.
 *
 * Abstracción preparada para Keychain/Keystore: `expo-secure-store` no está
 * en package.json (entorno offline), así que el adapter activo por defecto es
 * AsyncStorage. Cuando la dependencia esté instalada, registrar antes del
 * primer render (p. ej. en app/_layout.tsx) un adapter que delegue en
 * SecureStore.getItemAsync / setItemAsync / deleteItemAsync mediante
 * `setTokenStorage(...)`, sin tocar el resto de la app.
 */
export interface TokenStorage {
  getItem(key: string): Promise<string | null>;
  setItem(key: string, value: string): Promise<void>;
  removeItem(key: string): Promise<void>;
}

const asyncStorageAdapter: TokenStorage = {
  getItem: (key) => AsyncStorage.getItem(key),
  setItem: (key, value) => AsyncStorage.setItem(key, value),
  removeItem: (key) => AsyncStorage.removeItem(key),
};

let activeStorage: TokenStorage = asyncStorageAdapter;

/** Sustituye el backend de persistencia del token (p. ej. por expo-secure-store). */
export function setTokenStorage(storage: TokenStorage): void {
  activeStorage = storage;
}

export async function getToken(): Promise<string | null> {
  try {
    return await activeStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export async function setToken(token: string): Promise<void> {
  try {
    await activeStorage.setItem(TOKEN_KEY, token);
  } catch {
    // almacenamiento no disponible: la sesión vive en memoria
  }
}

export async function clearToken(): Promise<void> {
  try {
    await activeStorage.removeItem(TOKEN_KEY);
  } catch {
    // noop
  }
}
