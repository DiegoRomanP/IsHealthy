import type { SVGProps } from 'react';

export type IconName =
  | 'brand'
  | 'home'
  | 'scan'
  | 'plus-square'
  | 'search'
  | 'user'
  | 'logout'
  | 'upload'
  | 'camera'
  | 'barcode'
  | 'bolt'
  | 'heart'
  | 'message'
  | 'trash'
  | 'check'
  | 'x'
  | 'alert-triangle'
  | 'shield-alert'
  | 'sparkles'
  | 'chevron-right'
  | 'chevron-down'
  | 'arrow-left'
  | 'eye'
  | 'eye-off';

interface IconProps extends Omit<SVGProps<SVGSVGElement>, 'name' | 'width' | 'height'> {
  name: IconName;
  size?: number;
  filled?: boolean;
}

export function Icon({
  name,
  size = 20,
  filled = false,
  className = '',
  ...rest
}: IconProps): JSX.Element {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill={filled && name === 'heart' ? 'currentColor' : 'none'}
      stroke="currentColor"
      strokeWidth={1.85}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      className={`ui-icon ${className}`.trim()}
      {...rest}
    >
      {renderIconPath(name, filled)}
    </svg>
  );
}

function renderIconPath(name: IconName, filled: boolean): JSX.Element {
  switch (name) {
    case 'brand':
      return (
        <>
          <path d="M12 3a9 9 0 1 0 9 9" />
          <path d="M21 3c-4.5 0-8 3.5-8 8 4.5 0 8-3.5 8-8Z" />
          <path d="M13 11l-4 4" />
        </>
      );
    case 'home':
      return (
        <>
          <path d="M3 10.5 12 3l9 7.5" />
          <path d="M5 9.5V20h14V9.5" />
          <path d="M9.5 20v-6h5v6" />
        </>
      );
    case 'scan':
      return (
        <>
          <path d="M3 8V5a2 2 0 0 1 2-2h3" />
          <path d="M16 3h3a2 2 0 0 1 2 2v3" />
          <path d="M21 16v3a2 2 0 0 1-2 2h-3" />
          <path d="M8 21H5a2 2 0 0 1-2-2v-3" />
          <path d="M7 12h10" />
        </>
      );
    case 'plus-square':
      return (
        <>
          <rect x="3" y="3" width="18" height="18" rx="4" />
          <path d="M12 8v8" />
          <path d="M8 12h8" />
        </>
      );
    case 'search':
      return (
        <>
          <circle cx="11" cy="11" r="7" />
          <path d="m20 20-3.5-3.5" />
        </>
      );
    case 'user':
      return (
        <>
          <circle cx="12" cy="8" r="4" />
          <path d="M4 20a8 8 0 0 1 16 0" />
        </>
      );
    case 'logout':
      return (
        <>
          <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
          <path d="m16 17 5-5-5-5" />
          <path d="M21 12H9" />
        </>
      );
    case 'upload':
      return (
        <>
          <path d="M12 16V4" />
          <path d="m7 9 5-5 5 5" />
          <path d="M4 16v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" />
        </>
      );
    case 'camera':
      return (
        <>
          <path d="M4 8h3l1.5-2h7L17 8h3a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2Z" />
          <circle cx="12" cy="14" r="3.5" />
        </>
      );
    case 'barcode':
      return (
        <>
          <path d="M3 5v14" />
          <path d="M7 5v14" />
          <path d="M11 5v14" />
          <path d="M14 5v14" />
          <path d="M18 5v14" />
          <path d="M21 5v14" />
        </>
      );
    case 'bolt':
      return <path d="M13 2 4 14h7l-1 8 9-12h-7l1-8Z" />;
    case 'heart':
      return (
        <path
          d="M12 20.5s-7-4.5-9-9.5A5.2 5.2 0 0 1 12 6.5a5.2 5.2 0 0 1 9 4.5c-2 5-9 9.5-9 9.5Z"
          fill={filled ? 'currentColor' : 'none'}
        />
      );
    case 'message':
      return <path d="M21 15a3 3 0 0 1-3 3H8l-5 3V6a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v9Z" />;
    case 'trash':
      return (
        <>
          <path d="M3 6h18" />
          <path d="M8 6V4h8v2" />
          <path d="M6 6l1 14h10l1-14" />
          <path d="M10 11v6" />
          <path d="M14 11v6" />
        </>
      );
    case 'check':
      return <path d="m5 12 5 5 9-10" />;
    case 'x':
      return (
        <>
          <path d="M18 6 6 18" />
          <path d="m6 6 12 12" />
        </>
      );
    case 'alert-triangle':
      return (
        <>
          <path d="M10.3 3.9 2.4 18a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" />
          <path d="M12 9v4" />
          <path d="M12 17h.01" />
        </>
      );
    case 'shield-alert':
      return (
        <>
          <path d="M12 3 5 6v6c0 4.5 3 8.2 7 9 4-.8 7-4.5 7-9V6l-7-3Z" />
          <path d="M12 8v4" />
          <path d="M12 16h.01" />
        </>
      );
    case 'sparkles':
      return (
        <>
          <path d="m12 3 1.8 4.6L18.5 9.5l-4.7 1.9L12 16l-1.8-4.6L5.5 9.5l4.7-1.9L12 3Z" />
          <path d="M19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8L19 16Z" />
        </>
      );
    case 'chevron-right':
      return <path d="m9 6 6 6-6 6" />;
    case 'chevron-down':
      return <path d="m6 9 6 6 6-6" />;
    case 'arrow-left':
      return (
        <>
          <path d="M19 12H5" />
          <path d="m12 19-7-7 7-7" />
        </>
      );
    case 'eye':
      return (
        <>
          <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7Z" />
          <circle cx="12" cy="12" r="3" />
        </>
      );
    case 'eye-off':
      return (
        <>
          <path d="M17.9 17.9A10.6 10.6 0 0 1 12 19c-6.5 0-10-7-10-7a18.7 18.7 0 0 1 4.1-5" />
          <path d="M9.9 4.2A10.3 10.3 0 0 1 12 5c6.5 0 10 7 10 7a18.8 18.8 0 0 1-2.5 3.6" />
          <path d="M14.1 14.1a3 3 0 0 1-4.2-4.2" />
          <path d="m3 3 18 18" />
        </>
      );
  }
}
