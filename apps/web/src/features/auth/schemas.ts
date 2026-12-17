import { z } from 'zod';

/** Validación de formularios de auth (UI, mensajes en español). */
export const loginFormSchema = z.object({
  email: z.string().min(1, 'Ingresa tu email').email('Ese email no parece válido'),
  password: z.string().min(8, 'La contraseña debe tener al menos 8 caracteres'),
});

export const registerFormSchema = loginFormSchema.extend({
  username: z
    .string()
    .min(3, 'El username debe tener entre 3 y 20 caracteres')
    .max(20, 'El username debe tener entre 3 y 20 caracteres')
    .regex(/^[a-z0-9_]+$/, 'Solo minúsculas, números y guion bajo (3-20 caracteres)'),
});

export type LoginFormValues = z.infer<typeof loginFormSchema>;
export type RegisterFormValues = z.infer<typeof registerFormSchema>;
