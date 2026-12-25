import AsyncStorage from '@react-native-async-storage/async-storage';

const TOKEN_KEY = 'isfitness_token';

export interface TokenStorage {
  getItem(key: string): Promise<string | null>;
  setItem(key: string, value: string): Promise<void>;
  removeItem(key: string): Promise<void>;
}

interface SecureStoreModule {
  getItemAsync(key: string): Promise<string | null>;
  setItemAsync(key: string, value: string): Promise<void>;
  deleteItemAsync(key: string): Promise<void>;
}

const asyncStorageAdapter: TokenStorage = {
  getItem: (key) => AsyncStorage.getItem(key),
  setItem: (key, value) => AsyncStorage.setItem(key, value),
  removeItem: (key) => AsyncStorage.removeItem(key),
};

let activeStorage: TokenStorage = asyncStorageAdapter;

export function setTokenStorage(storage: TokenStorage): void {
  activeStorage = storage;
}

function isSecureStoreModule(value: unknown): value is SecureStoreModule {
  if (typeof value !== 'object' || value === null) return false;
  const candidate = value as Record<string, unknown>;
  return (
    typeof candidate.getItemAsync === 'function' &&
    typeof candidate.setItemAsync === 'function' &&
    typeof candidate.deleteItemAsync === 'function'
  );
}

export async function tryEnableSecureStore(): Promise<boolean> {
  const moduleName = ['expo', 'secure', 'store'].join('-');
  try {
    const runtime = globalThis as { require?: (name: string) => unknown };
    const loaded: unknown =
      typeof runtime.require === 'function'
        ? runtime.require(moduleName)
        : await import(moduleName);
    if (!isSecureStoreModule(loaded)) {
      activeStorage = asyncStorageAdapter;
      return false;
    }
    setTokenStorage({
      getItem: (key) => loaded.getItemAsync(key),
      setItem: (key, value) => loaded.setItemAsync(key, value),
      removeItem: (key) => loaded.deleteItemAsync(key),
    });
    return true;
  } catch {
    activeStorage = asyncStorageAdapter;
    return false;
  }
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
    return;
  }
}

export async function clearToken(): Promise<void> {
  try {
    await activeStorage.removeItem(TOKEN_KEY);
  } catch {
    return;
  }
}
