import type { ReactNode } from 'react';

interface CardProps {
  children: ReactNode;
  className?: string;
}

/** Superficie con borde/redondeo/sombra (variables CSS). */
export function Card({ children, className = '' }: CardProps): JSX.Element {
  return <div className={`card ${className}`.trim()}>{children}</div>;
}
