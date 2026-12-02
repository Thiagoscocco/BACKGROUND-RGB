import cv2
import numpy as np


def normalize(arr):
    arr = arr.astype(np.float32)
    min_val, max_val = np.nanmin(arr), np.nanmax(arr)
    if max_val - min_val == 0:
        return np.zeros_like(arr, dtype=np.float32)
    return np.clip((arr - min_val) / (max_val - min_val), 0, 1)


def compute_all_indices(img):
    if img is None or len(img.shape) < 3:
        raise ValueError("Imagem inválida ou não colorida.")
    b, g, r = cv2.split(img.astype(np.float32))
    return {
        "ExG": normalize(2 * g - r - b),
        "ExGR": normalize(3 * g - 2.4 * r - b),
        "CIVE": normalize(-(0.441 * r - 0.811 * g + 0.385 * b + 18.787)),
        "NDI": normalize((g - r) / (g + r + 1e-6)),
        "StrawIndex": normalize(((r + g) / 2) - b),
    }
