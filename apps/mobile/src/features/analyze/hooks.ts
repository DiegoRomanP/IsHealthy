import { useMutation } from '@tanstack/react-query';
import { api } from '../../services/api';
import type { AnalyzeImageOptions, ImageInput } from '../../services/backend';
import type { ConfirmVisualMatchRequest } from '../../services/schemas';

export interface AnalyzeVariables extends AnalyzeImageOptions {
  image: ImageInput;
}

export function useAnalyze() {
  return useMutation({
    mutationFn: ({ image, barcode, forceOcr, ocrText }: AnalyzeVariables) =>
      api.analyzeImage(image, { barcode, forceOcr, ocrText }),
  });
}

export function useConfirmVisualMatch() {
  return useMutation({
    mutationFn: ({ jobId, input }: { jobId: string; input: ConfirmVisualMatchRequest }) =>
      api.confirmVisualMatch(jobId, input),
  });
}
