import base64
import io

import numpy as np
from PIL import Image


def pil_image_to_base64(image: Image.Image) -> str:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def zoom_rgba_to_mask(image_rgba: np.ndarray, mask: np.ndarray, margin_ratio: float = 0.06):
    points = np.argwhere(mask > 0)
    if points.size == 0:
        return image_rgba

    top, left = points.min(axis=0)
    bottom, right = points.max(axis=0)
    height = max(bottom - top + 1, 1)
    width = max(right - left + 1, 1)
    margin = int(max(height, width) * margin_ratio)

    top = max(int(top) - margin, 0)
    left = max(int(left) - margin, 0)
    bottom = min(int(bottom) + margin + 1, mask.shape[0])
    right = min(int(right) + margin + 1, mask.shape[1])

    cropped = image_rgba[top:bottom, left:right]
    crop_height, crop_width = cropped.shape[:2]
    square_side = max(crop_width, crop_height)
    canvas = np.zeros((square_side, square_side, 4), dtype=np.uint8)
    offset_x = (square_side - crop_width) // 2
    offset_y = (square_side - crop_height) // 2
    canvas[offset_y : offset_y + crop_height, offset_x : offset_x + crop_width] = cropped
    return canvas
