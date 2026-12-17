"""UploadImage: guarda la imagen de un post y devuelve su image_id.

La validación de formato/tamaño vive en presentation (router images);
este caso de uso solo orquesta el guardado vía el puerto PostImageStorage.
"""
from __future__ import annotations

from isfitness.domain.ports.storage import PostImageStorage


class UploadImage:
    def __init__(self, storage: PostImageStorage) -> None:
        self._storage = storage

    async def execute(self, data: bytes, content_type: str) -> str:
        """Devuelve el image_id (cuid2, 25 chars) de la imagen guardada."""
        return await self._storage.save_post_image(data, content_type)
