import { router } from 'expo-router';
import { z } from 'zod';
import { AuthScreen } from '../../src/features/auth/AuthScreen';
import { useAuth } from '../../src/hooks/useAuth';
import { api } from '../../src/services/api';

const registerFormSchema = z.object({
  email: z.string().min(1, 'Ingresa tu email').email('Email inválido').max(254, 'Email demasiado largo'),
  username: z
    .string()
    .min(3, 'El username debe tener al menos 3 caracteres')
    .max(20, 'El username no puede superar 20 caracteres')
    .regex(/^[a-z0-9_]{3,20}$/, 'Solo minúsculas, números y guion bajo'),
  password: z
    .string()
    .min(8, 'La contraseña debe tener al menos 8 caracteres')
    .max(128, 'La contraseña no puede superar 128 caracteres'),
});

export default function RegisterPage(): JSX.Element {
  const { applyAuth } = useAuth();

  return (
    <AuthScreen
      title="Crea tu cuenta"
      subtitle="Únete y empieza a escanear lo que comes."
      submitTitle="Registrarme"
      formSchema={registerFormSchema}
      withUsername
      onSubmit={async (form) => {
        const auth = await api.register({
          email: form.email,
          username: form.username ?? '',
          password: form.password,
        });
        applyAuth(auth.token, auth.user);
        router.replace('/(tabs)');
      }}
      footerText="¿Ya tienes cuenta?"
      footerLinkText="Inicia sesión"
      footerHref="/(auth)/login"
    />
  );
}
