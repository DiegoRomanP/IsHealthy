import { useState } from 'react';
import { Link } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { z } from 'zod';
import { Button } from '../../components/ui/Button';
import { Input } from '../../components/ui/Input';
import { fieldErrors } from '../../lib/forms';
import { ApiError, errorMessage } from '../../services/backend';
import { colors, spacing } from '../../styles/theme';

/**
 * Pantalla de auth compartida (login y register): form validado con Zod y
 * mensajes en español, error de API con accessibilityRole="alert" — espejo
 * de las páginas de auth del web.
 */

interface AuthFormValues {
  email: string;
  username?: string;
  password: string;
}

interface AuthScreenProps {
  title: string;
  subtitle: string;
  submitTitle: string;
  formSchema: z.ZodType<AuthFormValues>;
  onSubmit: (form: AuthFormValues) => Promise<void>;
  withUsername?: boolean;
  footerText: string;
  footerLinkText: string;
  footerHref: string;
}

export function AuthScreen({
  title,
  subtitle,
  submitTitle,
  formSchema,
  onSubmit,
  withUsername = false,
  footerText,
  footerLinkText,
  footerHref,
}: AuthScreenProps): JSX.Element {
  const [email, setEmail] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const submit = async (): Promise<void> => {
    const normalizedEmail = email.trim().toLowerCase();
    const values: AuthFormValues = withUsername
      ? { email: normalizedEmail, username: username.trim().toLowerCase(), password }
      : { email: normalizedEmail, password };
    const result = formSchema.safeParse(values);
    if (!result.success) {
      setErrors(fieldErrors(result.error));
      return;
    }
    setErrors({});
    setFormError(null);
    setSubmitting(true);
    try {
      await onSubmit(result.data);
    } catch (error) {
      setFormError(error instanceof ApiError ? errorMessage(error) : 'Algo salió mal, inténtalo de nuevo');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <View style={styles.container}>
        <Text style={styles.logo}>IsFitNess</Text>
        <Text style={styles.title}>{title}</Text>
        <Text style={styles.subtitle}>{subtitle}</Text>
        <View style={styles.form}>
          <Input
            label="Email"
            keyboardType="email-address"
            autoCapitalize="none"
            autoComplete="email"
            value={email}
            onChangeText={setEmail}
            error={errors.email}
          />
          {withUsername ? (
            <Input
              label="Username"
              autoCapitalize="none"
              value={username}
              onChangeText={setUsername}
              error={errors.username}
            />
          ) : null}
          <Input
            label="Contraseña"
            secureTextEntry
            value={password}
            onChangeText={setPassword}
            error={errors.password}
          />
          {formError !== null ? (
            <Text style={styles.formError} accessibilityRole="alert">
              {formError}
            </Text>
          ) : null}
          <Button title={submitTitle} onPress={() => void submit()} loading={submitting} />
        </View>
        <View style={styles.footer}>
          <Text style={styles.footerText}>{footerText} </Text>
          <Link href={footerHref} replace style={styles.footerLink}>
            <Text style={styles.footerLink}>{footerLinkText}</Text>
          </Link>
        </View>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.bg },
  container: { flex: 1, padding: spacing.xl, gap: spacing.md, justifyContent: 'center' },
  logo: { fontSize: 28, fontWeight: '800', color: colors.primary, textAlign: 'center' },
  title: { fontSize: 22, fontWeight: '700', color: colors.text, textAlign: 'center' },
  subtitle: { fontSize: 14, color: colors.textMuted, textAlign: 'center', marginBottom: spacing.lg },
  form: { gap: spacing.md },
  formError: { color: colors.bad, fontSize: 14 },
  footer: { flexDirection: 'row', justifyContent: 'center', marginTop: spacing.lg },
  footerText: { color: colors.textMuted, fontSize: 14 },
  footerLink: { color: colors.primary, fontSize: 14, fontWeight: '600' },
});
