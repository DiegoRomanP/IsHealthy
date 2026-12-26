import type { ScoreTone } from '../../lib/score';

interface ScoreIconProps {
  tone: ScoreTone;
  size?: number;
  className?: string;
}

export function ScoreIcon({ tone, size = 16, className }: ScoreIconProps): JSX.Element {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      className={className}
      aria-hidden="true"
      focusable="false"
    >
      {tone === 'ok' ? (
        <>
          <circle cx="10" cy="10" r="8" stroke="currentColor" strokeWidth="1.9" />
          <path
            d="M6.5 10.3l2.3 2.3 4.8-5"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </>
      ) : null}
      {tone === 'warn' ? (
        <>
          <path
            d="M10 2.8l7.4 13.4H2.6L10 2.8z"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinejoin="round"
          />
          <path
            d="M10 7.6v4.2"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinecap="round"
          />
          <circle cx="10" cy="14" r="1" fill="currentColor" />
        </>
      ) : null}
      {tone === 'bad' ? (
        <>
          <circle cx="10" cy="10" r="8" stroke="currentColor" strokeWidth="1.9" />
          <path
            d="M7.2 7.2l5.6 5.6M12.8 7.2l-5.6 5.6"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinecap="round"
          />
        </>
      ) : null}
    </svg>
  );
}
