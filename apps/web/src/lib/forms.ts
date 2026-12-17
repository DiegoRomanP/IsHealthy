import { z, ZodError } from 'zod';

/** Errores de validación Zod → mapa campo → mensaje (el primero por campo). */
export function fieldErrors(error: ZodError): Record<string, string> {
  const errors: Record<string, string> = {};
  for (const issue of error.issues) {
    const key = issue.path[0];
    if (typeof key === 'string' && errors[key] === undefined) {
      errors[key] = issue.message;
    }
  }
  return errors;
}

/** Mensaje del primer issue de un safeParse fallido (para errores de form completos). */
export function firstIssueMessage(error: ZodError): string {
  return error.issues[0]?.message ?? 'Datos inválidos';
}

/** Guarda: parsea un valor unknown; devuelve null si no matchea. */
export function safeParse<S extends z.ZodTypeAny>(schema: S, value: unknown): z.infer<S> | null {
  const result = schema.safeParse(value);
  return result.success ? result.data : null;
}
