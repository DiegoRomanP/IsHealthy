import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../../services/api';
import { errorMessage } from '../../services/backend';
import { fieldErrors } from '../../lib/forms';
import { useAuth } from '../../hooks/useAuth';
import { Button, Card, Icon, Input } from '../../components/ui';
import { registerFormSchema } from './schemas';

export default function RegisterPage(): JSX.Element {
  const { applyAuth } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setFormError(null);
    const values = registerFormSchema.safeParse({
      email: email.trim(),
      username: username.trim().toLowerCase(),
      password,
    });
    if (!values.success) {
      setErrors(fieldErrors(values.error));
      return;
    }
    setErrors({});
    setSubmitting(true);
    try {
      const response = await api.register(values.data);
      applyAuth(response);
      navigate('/', { replace: true });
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
        <p className="auth-subtitle">Crea tu cuenta</p>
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
            label="Username"
            type="text"
            autoComplete="username"
            placeholder="ana_fit"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            error={errors.username}
          />
          <Input
            label="Contraseña"
            type="password"
            autoComplete="new-password"
            placeholder="Mínimo 8 caracteres"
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
            Crear cuenta
          </Button>
        </form>
        <p className="auth-switch">
          ¿Ya tienes cuenta? <Link to="/login">Entrar</Link>
        </p>
      </Card>
    </main>
  );
}
