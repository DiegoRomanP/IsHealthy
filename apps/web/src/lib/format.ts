/** Fecha relativa en español: 'ahora', 'hace N min', 'hace N h', 'hace N d', o fecha corta si >7 días. */
export function timeAgo(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const seconds = Math.max(0, (Date.now() - date.getTime()) / 1000);
  if (seconds < 60) return 'ahora';
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `hace ${minutes} min`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `hace ${hours} h`;
  const days = Math.floor(hours / 24);
  if (days <= 7) return `hace ${days} d`;
  return date.toLocaleDateString('es', { day: 'numeric', month: 'short', year: 'numeric' });
}
