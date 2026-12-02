import cv2
import numpy as np


def clean_mask(mask, level=1):
    k = 2 * level + 1
    kernel = np.ones((k, k), np.uint8)
    cleaned = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    return cv2.morphologyEx(cleaned, cv2.MORPH_CLOSE, kernel)


def apply_postprocessing(seg_map, level=1):
    result = np.zeros_like(seg_map, dtype=np.uint8)
    for cls in (0, 1, 2):  # solo, palha, planta
        cleaned = clean_mask((seg_map == cls).astype(np.uint8), level)
        result[cleaned == 1] = cls
    return result
