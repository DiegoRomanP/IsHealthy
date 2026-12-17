import { afterEach } from 'vitest';
import { cleanup } from '@testing-library/react';

// React 18: el entorno de act para los renderHook/render de los tests.
(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

afterEach(() => {
  cleanup();
});
