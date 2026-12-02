import cv2
import numpy as np
from skimage.filters import threshold_otsu

from backgroundrgb.core.postprocessing import apply_postprocessing


def _threshold(values, fallback_percentile):
    try:
        return threshold_otsu(values)
    except Exception:
        return np.percentile(values, fallback_percentile)


def adjust_segmentation(img, indices, sens_planta=0.5, bias_palha=0.5, limpeza=0.5):
    veg_score = (
        0.4 * indices["ExG"]
        + 0.3 * indices["ExGR"]
        + 0.2 * indices["NDI"]
        + 0.1 * (1 - indices["CIVE"])
    )
    t_veg = np.clip(_threshold(veg_score, 80) * (1.0 - (sens_planta - 0.5)), 0, 1)
    mask_planta = veg_score >= t_veg
    not_planta = ~mask_planta

    ycrcb = cv2.cvtColor(img, cv2.COLOR_BGR2YCrCb).astype(np.float32)
    lightness = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)[:, :, 0].astype(np.float32)
    straw_score = (
        0.4 * indices["StrawIndex"]
        + 0.3 * (ycrcb[:, :, 2] / 255.0)
        - 0.3 * (ycrcb[:, :, 1] / 255.0)
        + 0.3 * (lightness / 255.0)
    )
    t_straw = np.clip(_threshold(straw_score[not_planta], 50) * (1.0 - (bias_palha - 0.5)), 0, 1)

    seg_map = np.zeros_like(mask_planta, dtype=np.uint8)
    seg_map[(straw_score >= t_straw) & not_planta] = 1
    seg_map[mask_planta] = 2
    return apply_postprocessing(seg_map, level=int(limpeza))
