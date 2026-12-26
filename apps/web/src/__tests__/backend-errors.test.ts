import { describe, expect, it, vi } from 'vitest';
import { z } from 'zod';
import { ApiError, errorMessage } from '../services/backend';

describe('errorMessage', () => {
  it('returns the server message for ApiError', () => {
    expect(errorMessage(new ApiError(400, 'BAD_REQUEST', 'Solicitud inválida'))).toBe(
      'Solicitud inválida',
    );
  });

  it('returns a friendly message without leaking raw JSON for ZodError', () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {});
    const schema = z.object({ job_id: z.string() });
    const parsed = schema.safeParse({ job_id: null });
    expect(parsed.success).toBe(false);
    if (!parsed.success) {
      const msg = errorMessage(parsed.error);
      expect(msg).toBe('La respuesta del servidor no tiene el formato esperado. Inténtalo de nuevo.');
      expect(msg).not.toContain('[');
      expect(msg).not.toContain('invalid_type');
      expect(spy).toHaveBeenCalledWith('[schema-validation]', parsed.error.issues);
    }
    spy.mockRestore();
  });

  it('returns a connectivity message for TypeError', () => {
    expect(errorMessage(new TypeError('Failed to fetch'))).toBe(
      'No se pudo conectar con el servidor. Verifica tu conexión.',
    );
  });

  it('returns the message for a plain Error', () => {
    expect(errorMessage(new Error('No se encontró la imagen'))).toBe('No se encontró la imagen');
  });

  it('masks JSON-like Error messages', () => {
    expect(errorMessage(new Error('[{"code":"invalid_type"}]'))).toBe(
      'Ocurrió un error inesperado. Inténtalo de nuevo.',
    );
    expect(errorMessage(new Error('  {"error":"boom"}'))).toBe(
      'Ocurrió un error inesperado. Inténtalo de nuevo.',
    );
  });

  it('masks empty or whitespace-only Error messages', () => {
    expect(errorMessage(new Error(''))).toBe('Ocurrió un error inesperado. Inténtalo de nuevo.');
    expect(errorMessage(new Error('   '))).toBe('Ocurrió un error inesperado. Inténtalo de nuevo.');
  });

  it('returns the fallback message for unknown values', () => {
    expect(errorMessage('raw string')).toBe('Ocurrió un error inesperado. Inténtalo de nuevo.');
    expect(errorMessage(null)).toBe('Ocurrió un error inesperado. Inténtalo de nuevo.');
    expect(errorMessage(undefined)).toBe('Ocurrió un error inesperado. Inténtalo de nuevo.');
  });
});
