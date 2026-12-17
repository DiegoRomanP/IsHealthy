import { useMutation, useQueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import { api } from '../../services/api';
import type { ImageInput } from '../../services/backend';
import type { CreatePostRequest } from '../../services/schemas';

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

  return useMutation({
    mutationFn: async ({ content, productId, image }: CreatePostWithImageInput) => {
      let imageId: string | null = null;
      if (image) {
        const upload = await api.uploadImage(image);
        imageId = upload.image_id;
      }
      const request: CreatePostRequest = {
        content: content.trim(),
        ...(imageId !== null ? { image_id: imageId } : {}),
        ...(productId !== null ? { product_id: productId } : {}),
      };
      return api.createPost(request);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['feed'] });
      router.replace('/(tabs)');
    },
  });
}
