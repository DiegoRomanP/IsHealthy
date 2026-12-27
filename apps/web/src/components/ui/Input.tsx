import { useId, useState, type InputHTMLAttributes, type TextareaHTMLAttributes } from 'react';
import { Icon } from './Icon';

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  error?: string;
}

interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string;
  error?: string;
}

export function Input({
  label,
  error,
  id,
  type,
  className = '',
  ...rest
}: InputProps): JSX.Element {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  const isPassword = type === 'password';
  const [visible, setVisible] = useState(false);
  const resolvedType = isPassword && visible ? 'text' : type;

  return (
    <div className={`field ${className}`.trim()}>
      <label className="field__label" htmlFor={inputId}>
        {label}
      </label>
      <div className={isPassword ? 'field__control field__control--password' : 'field__control'}>
        <input
          id={inputId}
          type={resolvedType}
          className={`field__input ${isPassword ? 'field__input--with-toggle' : ''}`.trim()}
          aria-invalid={error !== undefined}
          {...rest}
        />
        {isPassword ? (
          <button
            type="button"
            className="field__toggle"
            aria-label={visible ? 'Ocultar contraseña' : 'Mostrar contraseña'}
            aria-pressed={visible}
            onClick={() => setVisible((prev) => !prev)}
          >
            <Icon name={visible ? 'eye-off' : 'eye'} size={18} />
          </button>
        ) : null}
      </div>
      {error !== undefined ? (
        <p className="field__error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}

export function Textarea({
  label,
  error,
  id,
  className = '',
  ...rest
}: TextareaProps): JSX.Element {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  return (
    <div className={`field ${className}`.trim()}>
      <label className="field__label" htmlFor={inputId}>
        {label}
      </label>
      <textarea
        id={inputId}
        className="field__textarea"
        aria-invalid={error !== undefined}
        {...rest}
      />
      {error !== undefined ? (
        <p className="field__error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
