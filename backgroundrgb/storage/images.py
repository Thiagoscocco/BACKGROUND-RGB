import os
import re

import cv2
import numpy as np

from backgroundrgb.config import (
    REFERENCE_MAX_HEIGHT,
    REFERENCE_MAX_WIDTH,
    SUPPORTED_IMAGE_EXTENSIONS,
)


def read_image(file_path):
    try:
        data = np.fromfile(file_path, dtype=np.uint8)
    except OSError:
        return None
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def reduce_to_reference(img):
    if img is None:
        return img
    h, w = img.shape[:2]
    if w <= REFERENCE_MAX_WIDTH and h <= REFERENCE_MAX_HEIGHT:
        return img
    scale = min(REFERENCE_MAX_WIDTH / w, REFERENCE_MAX_HEIGHT / h)
    if scale >= 1.0:
        return img
    new_w = max(1, int(w * scale))
    new_h = max(1, int(h * scale))
    if new_w == w and new_h == h:
        return img
    return cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)


def ensure_horizontal_orientation(img):
    if img is None:
        return img
    h, w = img.shape[:2]
    if h <= w:
        return img
    return cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)


def natural_sort_key(name):
    parts = re.split(r"(\d+)", name)
    key = []
    for part in parts:
        if part.isdigit():
            try:
                key.append(int(part))
            except ValueError:
                key.append(part)
        else:
            key.append(part.lower())
    return key


def list_images(folder):
    names = sorted(
        (
            name
            for name in os.listdir(folder)
            if name.lower().endswith(SUPPORTED_IMAGE_EXTENSIONS)
        ),
        key=natural_sort_key
    )
    return [os.path.join(folder, name) for name in names]
