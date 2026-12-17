/**
 * Sistema visual espejo del web (apps/web/src/styles/global.css):
 * mismos tokens de color y los mismos tonos de score
 * (verde ≥70, ámbar 40-69, rojo <40), adaptados a StyleSheet de RN.
 */

export const colors = {
  bg: '#f4f6f8',
  surface: '#ffffff',
  text: '#17222e',
  textMuted: '#5b6b7b',
  border: '#dde3ea',
  primary: '#16a34a',
  primaryStrong: '#12803c',
  ok: '#16a34a',
  okSoft: '#e7f6ec',
  warn: '#d97706',
  warnSoft: '#fdf1e0',
  bad: '#dc2626',
  badSoft: '#fdeaea',
  like: '#e0245e',
} as const;

export const radius = { sm: 8, md: 12 } as const;

export const spacing = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24 } as const;
