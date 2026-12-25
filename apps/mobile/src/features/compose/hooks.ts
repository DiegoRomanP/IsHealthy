import { useRef } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { router } from 'expo-router';
import { api } from '../../services/api';
import { ApiError, type ImageInput } from '../../services/backend';
import { createPostRequestSchema, type PostType } from '../../services/schemas';
import { firstIssueMessage } from '../../lib/forms';

interface CreatePostWithImageInput {
  content: string;
  productId: string | null;
  alternativeProductId: string | null;
  postType: PostType;
  image: ImageInput | null;
}

export function useCreatePost() {
  const queryClient = useQueryClient();
  const uploadedImageRef = useRef<{ image: ImageInput; imageId: string } | null>(null);

  return useMutation({
    mutationFn: async ({
      content,
      productId,
      alternativeProductId,
      postType,
      image,
    }: CreatePostWithImageInput) => {
      const trimmed = content.trim();
      const cachedImageId =
        image !== null && uploadedImageRef.current?.image === image
          ? uploadedImageRef.current.imageId
          : null;
      const precheck = createPostRequestSchema.safeParse({
        content: trimmed === '' ? undefined : trimmed,
        image_id: cachedImageId ?? (image !== null ? 'pending' : undefined),
        product_id: productId ?? undefined,
        post_type: postType,
        alternative_product_id: alternativeProductId ?? undefined,
      });
      if (!precheck.success) {
        throw new ApiError(400, 'VALIDATION_ERROR', firstIssueMessage(precheck.error));
      }

      let imageId = cachedImageId;
      if (image !== null && imageId === null) {
        const upload = await api.uploadImage(image);
        imageId = upload.image_id;
        uploadedImageRef.current = { image, imageId };
      }

      const parsed = createPostRequestSchema.safeParse({
        content: trimmed === '' ? undefined : trimmed,
        image_id: imageId ?? undefined,
        product_id: productId ?? undefined,
        post_type: postType,
        alternative_product_id: alternativeProductId ?? undefined,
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
