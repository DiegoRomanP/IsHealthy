import * as ImageManipulator from 'expo-image-manipulator';
import type { ImageInput } from '../services/backend';

const MAX_SIDE = 1400;
const QUALITY = 0.78;
const SLOW_MAX_SIDE = 1024;
const SLOW_QUALITY = 0.65;

export interface CompressionOptions {
  slowNetwork?: boolean;
}

export async function compressForNetwork(
  image: ImageInput,
  options: CompressionOptions = {},
): Promise<ImageInput> {
  const maxSide = options.slowNetwork ? SLOW_MAX_SIDE : MAX_SIDE;
  const quality = options.slowNetwork ? SLOW_QUALITY : QUALITY;
  const actions: ImageManipulator.Action[] = [];
  const longest = Math.max(image.width ?? 0, image.height ?? 0);
  if (longest > maxSide) {
    actions.push(
      (image.width ?? 0) >= (image.height ?? 0)
        ? { resize: { width: maxSide } }
        : { resize: { height: maxSide } },
    );
  }
  const result = await ImageManipulator.manipulateAsync(image.uri, actions, {
    compress: quality,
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

export async function compressToWebP(image: ImageInput): Promise<ImageInput> {
  return compressForNetwork(image);
}

function toWebpName(name: string | undefined): string {
  return `${(name ?? 'foto').replace(/\.[^.]+$/, '')}.webp`;
}
