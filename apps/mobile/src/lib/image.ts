import * as ImageManipulator from 'expo-image-manipulator';
import type { ImageInput } from '../services/backend';

const MAX_SIDE = 1600;
const QUALITY = 0.8;

/**
 * Compresión pre-upload (espejo móvil de apps/web/src/lib/image.ts):
 * expo-image-manipulator → WebP, lado mayor ≤ MAX_SIDE px, calidad 0.8.
 * Sin esto, fotos reales de cámara (>8 MB / HEIC) rebotan con 413/415.
 */
export async function compressToWebP(image: ImageInput): Promise<ImageInput> {
  const actions: ImageManipulator.Action[] = [];
  const longest = Math.max(image.width ?? 0, image.height ?? 0);
  if (longest > MAX_SIDE) {
    // resize con un solo eje preserva el aspecto ratio (API del módulo).
    actions.push(
      (image.width ?? 0) >= (image.height ?? 0)
        ? { resize: { width: MAX_SIDE } }
        : { resize: { height: MAX_SIDE } },
    );
  }
  const result = await ImageManipulator.manipulateAsync(image.uri, actions, {
    compress: QUALITY,
    format: ImageManipulator.SaveFormat.WEBP,
  });
  return {
    uri: result.uri,
    mimeType: 'image/webp',
    fileName: toWebpName(image.fileName),
    width: result.width,
    height: result.height,
  };
}

function toWebpName(name: string | undefined): string {
  return `${(name ?? 'foto').replace(/\.[^.]+$/, '')}.webp`;
}
