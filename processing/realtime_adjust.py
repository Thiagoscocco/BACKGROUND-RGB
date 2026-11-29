import numpy as np
import cv2
from skimage.filters import threshold_otsu
from processing.postprocessing import apply_postprocessing
from utils.metrics import calculate_percentages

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


def adjust_segmentation(img, indices, sens_planta=0.5, bias_palha=0.5,
                        limpeza=0.5):
    """
    Segmentacao padrao utilizada pelo classificador.
    """
    exg = indices["ExG"]
    exgr = indices["ExGR"]
    ndi = indices["NDI"]
    cive = indices["CIVE"]
    straw = indices["StrawIndex"]

    veg_score = 0.4 * exg + 0.3 * exgr + 0.2 * ndi + 0.1 * (1 - cive)
    try:
        t_veg = threshold_otsu(veg_score)
    except:
        t_veg = np.percentile(veg_score, 80)

    t_veg = np.clip(t_veg * (1.0 - (sens_planta - 0.5)), 0, 1)
    mask_planta = veg_score >= t_veg

    ycrcb = cv2.cvtColor(img, cv2.COLOR_BGR2YCrCb).astype(np.float32)
    L = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)[:, :, 0].astype(np.float32)
    Cb = ycrcb[:, :, 2]
    Cr = ycrcb[:, :, 1]

    straw_score = (
        0.4 * straw
        + 0.3 * (Cb / 255.0)
        - 0.3 * (Cr / 255.0)
        + 0.3 * (L / 255.0)
    )

    try:
        t_straw = threshold_otsu(straw_score[mask_planta == 0])
    except:
        t_straw = np.percentile(straw_score[mask_planta == 0], 50)

    t_straw = np.clip(t_straw * (1.0 - (bias_palha - 0.5)), 0, 1)

    mask_straw = (straw_score >= t_straw) & (mask_planta == 0)
    mask_solo = (straw_score < t_straw) & (mask_planta == 0)

    seg_map = np.zeros_like(mask_planta, dtype=np.uint8)
    seg_map[mask_solo] = 0
    seg_map[mask_straw] = 1
    seg_map[mask_planta] = 2

    seg_map_clean = apply_postprocessing(seg_map, level=int(limpeza))

    metrics = calculate_percentages(seg_map_clean)

    return seg_map_clean, metrics


def create_overlay(img_original, seg_map, invert=False):
    """
    Cria imagem overlay: original + cores da classificacao.
    Solo permanece transparente para nao cobrir a imagem base.
    Se invert=True, apenas troca as cores de solo/palha para exibicao,
    sem alterar seg_map ou qualquer calculo.
    """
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
    alpha = 0.35
    base = img_original.astype(np.uint8)
    colored = cv2.addWeighted(base, 1 - alpha, overlay, alpha, 0)

    result = base.copy()
    mask_non_soil = (seg_map != 0)
    result[mask_non_soil] = colored[mask_non_soil]

    return result
