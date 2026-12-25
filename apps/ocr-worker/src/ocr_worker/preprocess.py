from __future__ import annotations

import io


def _clamp_bbox(
    bbox: tuple[int, int, int, int],
    width: int,
    height: int,
) -> tuple[int, int, int, int] | None:
    x1, y1, x2, y2 = bbox
    x1 = max(0, min(x1, width))
    y1 = max(0, min(y1, height))
    x2 = max(0, min(x2, width))
    y2 = max(0, min(y2, height))
    if x2 <= x1 or y2 <= y1:
        return None
    return (x1, y1, x2, y2)


def _preprocess_cv2(
    image: bytes,
    crop_bbox: tuple[int, int, int, int] | None,
) -> bytes | None:
    try:
        import cv2
        import numpy as np
    except ImportError:
        return None
    buf = np.frombuffer(image, dtype=np.uint8)
    mat = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if mat is None:
        return None
    if crop_bbox is not None:
        height, width = mat.shape[:2]
        clamped = _clamp_bbox(crop_bbox, width, height)
        if clamped is not None:
            x1, y1, x2, y2 = clamped
            mat = mat[y1:y2, x1:x2]
    upscaled = cv2.resize(mat, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
    gray = cv2.cvtColor(upscaled, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    _, thresh = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    coords = cv2.findNonZero(thresh)
    if coords is not None and len(coords) >= 20:
        angle = cv2.minAreaRect(coords)[-1]
        if angle < -45.0:
            angle = -(90.0 + angle)
        elif angle > 45.0:
            angle = 90.0 - angle
        else:
            angle = -angle
        if 0.5 <= abs(angle) <= 15.0:
            h, w = enhanced.shape[:2]
            matrix = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), angle, 1.0)
            enhanced = cv2.warpAffine(
                enhanced,
                matrix,
                (w, h),
                flags=cv2.INTER_CUBIC,
                borderMode=cv2.BORDER_REPLICATE,
            )
    ok, encoded = cv2.imencode(".png", enhanced)
    if not ok:
        return None
    return encoded.tobytes()


def _preprocess_pil(
    image: bytes,
    crop_bbox: tuple[int, int, int, int] | None,
) -> bytes | None:
    try:
        from PIL import Image, ImageEnhance, ImageOps
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(image)) as opened:
            work = opened.convert("L")
            if crop_bbox is not None:
                clamped = _clamp_bbox(crop_bbox, work.width, work.height)
                if clamped is not None:
                    work = work.crop(clamped)
            resample = getattr(Image, "Resampling", Image).BICUBIC
            work = work.resize((work.width * 2, work.height * 2), resample)
            work = ImageOps.autocontrast(work)
            work = ImageEnhance.Contrast(work).enhance(1.25)
            out = io.BytesIO()
            work.save(out, format="PNG")
            return out.getvalue()
    except Exception:
        return None


def preprocess_for_ocr(
    image: bytes,
    crop_bbox: tuple[int, int, int, int] | None = None,
) -> bytes:
    if not image:
        return b""
    processed = _preprocess_cv2(image, crop_bbox)
    if processed is not None:
        return processed
    processed = _preprocess_pil(image, crop_bbox)
    if processed is not None:
        return processed
    return image
