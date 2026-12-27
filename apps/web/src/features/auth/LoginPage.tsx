import { useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { api, IS_MOCK } from '../../services/api';
import { errorMessage } from '../../services/backend';
import { fieldErrors } from '../../lib/forms';
import { useAuth } from '../../hooks/useAuth';
import { Button, Card, Icon, Input } from '../../components/ui';
import { loginFormSchema } from './schemas';

export default function LoginPage(): JSX.Element {
  const { applyAuth } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const state = location.state as { from?: string } | null;
  const from = state?.from ?? '/';

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setFormError(null);
    const values = loginFormSchema.safeParse({ email: email.trim(), password });
    if (!values.success) {
      setErrors(fieldErrors(values.error));
      return;
    }
    setErrors({});
    setSubmitting(true);
    try {
      const response = await api.login(values.data);
      applyAuth(response);
      navigate(from, { replace: true });
    } catch (error) {
      setFormError(errorMessage(error));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="auth-page">
      <Card className="auth-card">
        <h1 className="auth-title">
          <Icon name="brand" size={28} />
          <span>IsFitNess</span>
        </h1>
        <p className="auth-subtitle">¿Qué tan saludable es lo que comes?</p>
        <form onSubmit={handleSubmit} noValidate>
          <Input
            label="Email"
            type="email"
            autoComplete="email"
            placeholder="tu@email.com"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            error={errors.email}
          />
          <Input
            label="Contraseña"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            error={errors.password}
          />
          {formError !== null ? (
            <p className="form-error" role="alert">
              {formError}
            </p>
          ) : null}
          <Button type="submit" loading={submitting} className="btn--block">
            Entrar
          </Button>
        </form>
        <p className="auth-switch">
          ¿No tienes cuenta? <Link to="/register">Regístrate</Link>
        </p>
        {IS_MOCK ? (
          <div className="auth-demo">
            <p className="auth-hint">
              Demo: usa cualquier email y contraseña (mín. 8), o ana@ejemplo.com / S3creta!2026
            </p>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              className="btn--block"
              onClick={() => {
                setEmail('ana@ejemplo.com');
                setPassword('S3creta!2026');
                setErrors({});
                setFormError(null);
              }}
            >
              Usar cuenta demo
            </Button>
          </div>
        ) : null}
      </Card>
    </main>
  );
}
