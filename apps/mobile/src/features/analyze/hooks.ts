import { useMutation } from '@tanstack/react-query';
import { api } from '../../services/api';
import type { ImageInput } from '../../services/backend';

/** POST /analysis con la imagen del envase (multipart). */
export function useAnalyze() {
  return useMutation({
    mutationFn: (image: ImageInput) => api.analyzeImage(image),
  });
}
