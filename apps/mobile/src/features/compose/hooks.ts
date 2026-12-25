import { useRef } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import { api } from '../../services/api';
import { ApiError, type ImageInput } from '../../services/backend';
import { createPostRequestSchema } from '../../services/schemas';
import { firstIssueMessage } from '../../lib/forms';

interface CreatePostWithImageInput {
  content: string;
  productId: string | null;
  image: ImageInput | null;
}

/**
 * Publicar al feed: sube la imagen opcional (POST /images) y luego crea el
 * post (POST /posts). Invalida el feed y vuelve al inicio.
 */
export function useCreatePost() {
  const queryClient = useQueryClient();
  // Reutiliza el image_id si el reintento envía la misma imagen ya subida.
  const uploadedImageRef = useRef<{ image: ImageInput; imageId: string } | null>(null);

  return useMutation({
    mutationFn: async ({ content, productId, image }: CreatePostWithImageInput) => {
      const trimmed = content.trim();
      const cachedImageId =
        image !== null && uploadedImageRef.current?.image === image
          ? uploadedImageRef.current.imageId
          : null;
      // Valida el request ANTES de subir la imagen. El placeholder 'pending'
      // permite que un post solo-imagen pase la regla “al menos uno de tres”.
      const precheck = createPostRequestSchema.safeParse({
        content: trimmed === '' ? undefined : trimmed,
        image_id: cachedImageId ?? (image !== null ? 'pending' : undefined),
        product_id: productId ?? undefined,
      });
      if (!precheck.success) {
        throw new ApiError(400, 'VALIDATION_ERROR', firstIssueMessage(precheck.error));
      }

      let imageId = cachedImageId;
      if (image !== null && imageId === null) {
        const upload = await api.uploadImage(image);
        imageId = upload.image_id;
        uploadedImageRef.current = { image, imageId }; // reintentos reutilizan este image_id
      }

      const parsed = createPostRequestSchema.safeParse({
        content: trimmed === '' ? undefined : trimmed,
        image_id: imageId ?? undefined,
        product_id: productId ?? undefined,
      });
      if (!parsed.success) {
        throw new ApiError(400, 'VALIDATION_ERROR', firstIssueMessage(parsed.error));
      }
      return api.createPost(parsed.data);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['feed'] });
      router.replace('/(tabs)');
    },
  });
}
