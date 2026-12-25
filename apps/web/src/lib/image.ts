/**
 * Compresión pre-upload (.docs/architecture/overview.md): canvas → WebP,
 * lado mayor ≤ maxSide px, calidad 0.8.
 */
export async function compressToWebP(
  source: Blob,
  maxSide = 1600,
  quality = 0.8,
): Promise<Blob> {
  const bitmap = await createImageBitmap(source);
  try {
    const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
    const width = Math.max(1, Math.round(bitmap.width * scale));
    const height = Math.max(1, Math.round(bitmap.height * scale));
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext('2d');
    if (context === null) {
      throw new Error('Canvas 2D no disponible en este navegador');
    }
    context.drawImage(bitmap, 0, 0, width, height);
    const blob = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob(resolve, 'image/webp', quality);
    });
    if (blob === null) {
      throw new Error('No se pudo convertir la imagen a WebP');
    }
    return blob;
  } finally {
    bitmap.close();
  }
}
