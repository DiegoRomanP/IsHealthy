import { afterEach } from 'vitest';
import { cleanup } from '@testing-library/react';

// React 18: el entorno de act para los renderHook/render de los tests.
(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

// jsdom no implementa object URLs (previews de imagen en Compose/Analyze).
if (typeof URL.createObjectURL !== 'function') {
  Object.defineProperty(URL, 'createObjectURL', {
    value: () => 'blob:test',
    writable: true,
  });
}
if (typeof URL.revokeObjectURL !== 'function') {
  Object.defineProperty(URL, 'revokeObjectURL', {
    value: () => undefined,
    writable: true,
  });
}

afterEach(() => {
  cleanup();
});
