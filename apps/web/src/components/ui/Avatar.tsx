interface AvatarProps {
  username: string;
  size?: 'sm' | 'md' | 'lg';
}

function hueFromName(name: string): number {
  let hash = 0;
  for (let i = 0; i < name.length; i += 1) {
    hash = (hash * 31 + name.charCodeAt(i)) % 360;
  }
  return hash;
}

/** Avatar con inicial y color determinista por username (sin imágenes). */
export function Avatar({ username, size = 'md' }: AvatarProps): JSX.Element {
  const hue = hueFromName(username);
  return (
    <span
      className={`avatar avatar--${size}`}
      style={{ backgroundColor: `hsl(${hue} 55% 45%)` }}
      aria-hidden="true"
    >
      {username.slice(0, 1).toUpperCase()}
    </span>
  );
}
