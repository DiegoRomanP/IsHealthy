import { router } from 'expo-router';
import { z } from 'zod';
import { AuthScreen } from '../../src/features/auth/AuthScreen';
import { useAuth } from '../../src/hooks/useAuth';
import { api } from '../../src/services/api';

const loginFormSchema = z.object({
  email: z.string().min(1, 'Ingresa tu email').email('Email inválido'),
  password: z.string().min(1, 'Ingresa tu contraseña'),
});

export default function LoginPage(): JSX.Element {
  const { applyAuth } = useAuth();

  return (
    <AuthScreen
      title="Inicia sesión"
      subtitle="Analiza etiquetas, comparte y mejora lo que comes."
      submitTitle="Iniciar sesión"
      formSchema={loginFormSchema}
      onSubmit={async (form) => {
        const auth = await api.login(form);
        applyAuth(auth.token, auth.user);
        router.replace('/(tabs)');
      }}
      footerText="¿No tienes cuenta?"
      footerLinkText="Regístrate"
      footerHref="/(auth)/register"
    />
  );
}
