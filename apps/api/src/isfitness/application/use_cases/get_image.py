"""GetImage: sirve los bytes de una imagen de post (GET /images/{id}).

Público (los clientes lo usan como <img src> sin Authorization);
el image_id no es secreto — es una referencia opaca al objeto en MinIO.
"""
from __future__ import annotations

import re

from isfitness.application.errors import ImageNotFoundError
from isfitness.domain.ports.storage import PostImageStorage, StoredImage

# Mismo formato que el resto de los ids del servidor (domain/ids.py).
_IMAGE_ID_RE = re.compile(r"^[0-9a-z]{25}$")


def is_image_id(value: str) -> bool:
    """True si value tiene el formato de image_id generado por el servidor."""
    return _IMAGE_ID_RE.fullmatch(value) is not None


class GetImage:
    def __init__(self, storage: PostImageStorage) -> None:
        self._storage = storage

    async def execute(self, image_id: str) -> StoredImage:
        if not is_image_id(image_id):
            raise ImageNotFoundError("Imagen no encontrada")
        stored = await self._storage.get_post_image(image_id)
        if stored is None:
            raise ImageNotFoundError("Imagen no encontrada")
        return stored
