import cv2
import numpy as np

OVERLAY_COLORS = {
    False: {
        1: (0, 255, 255),  # straw -> amarelo
        2: (0, 255, 0)     # planta -> verde
    },
    True: {
        1: (255, 0, 0),    # straw invertido -> vermelho
        2: (0, 255, 0)
    }
}

# cores em BGR (OpenCV)
COLOR_MAP = {
    False: {
        0: (42, 42, 165),   # solo (marrom/azulado)
        1: (0, 255, 255),   # palha (amarelo)
        2: (0, 200, 0)      # planta (verde)
    },
    True: {
        0: (0, 255, 255),   # solo mostrado como palha
        1: (42, 42, 165),   # palha mostrada como solo
        2: (0, 200, 0)      # planta igual
    }
}

DISCARD_COLOR = (0, 0, 255)


OVERLAY_ALPHA = 0.35


def create_overlay(img_original, seg_map, invert=False, alpha=OVERLAY_ALPHA):
    if img_original is None or seg_map is None:
        return None

    h, w = seg_map.shape
    overlay = np.zeros((h, w, 3), dtype=np.uint8)

    # Solo (classe 0) permanece transparente: nao recebe cor no overlay.
    # Apenas planta (2) e palha (1) recebem cor extra.
    palette = OVERLAY_COLORS[bool(invert)]
    for class_id, color in palette.items():
        overlay[seg_map == class_id] = color

    # Mistura overlay apenas para os pixels que nao sao solo;
    # onde seg_map == 0 a imagem final permanece a original.
    base = img_original.astype(np.uint8)
    colored = cv2.addWeighted(base, 1 - alpha, overlay, alpha, 0)

    result = base.copy()
    mask_non_soil = (seg_map != 0)
    result[mask_non_soil] = colored[mask_non_soil]

    return result


def create_color_map(seg_map, invert=False):
    color_map = COLOR_MAP[bool(invert)]
    h, w = seg_map.shape
    mapa = np.zeros((h, w, 3), np.uint8)
    for cls, color in color_map.items():
        mapa[seg_map == cls] = color
    return mapa


def hide_straw(seg_map):
    display_map = seg_map.copy()
    display_map[display_map == 1] = 0
    return display_map


def apply_discard_tint(img, discard_mask):
    if discard_mask is None or not hasattr(discard_mask, "size") or discard_mask.size == 0:
        return img
    mask_resized = cv2.resize(
        discard_mask,
        (img.shape[1], img.shape[0]),
        interpolation=cv2.INTER_NEAREST
    )
    mask_bool = mask_resized > 0
    if not np.any(mask_bool):
        return img
    overlay = img.copy()
    overlay[mask_bool] = DISCARD_COLOR
    return cv2.addWeighted(overlay, 0.35, img, 0.65, 0)
