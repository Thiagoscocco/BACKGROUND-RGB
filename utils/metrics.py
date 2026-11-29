import numpy as np

def calculate_percentages(seg_map):
    """
    Calcula a porcentagem de pixels de cada classe:
    0 = solo, 1 = palha, 2 = planta.
    """
    if seg_map is None or seg_map.size == 0:
        return {"planta_%": 0.0, "palha_%": 0.0, "solo_%": 0.0}

    total = seg_map.size
    counts = {
        0: np.sum(seg_map == 0),
        1: np.sum(seg_map == 1),
        2: np.sum(seg_map == 2),
    }

    return {
        "solo_%": round((counts[0] / total) * 100, 2),
        "palha_%": round((counts[1] / total) * 100, 2),
        "planta_%": round((counts[2] / total) * 100, 2),
    }

def calculate_percentages_with_discard(seg_map, discard_mask):
    """
    Calcula as porcentagens de 0=solo, 1=palha, 2=planta
    EXCLUINDO do denominador os pixels marcados na discard_mask (1=descartar, 0=valer).

    Retorna também 'descarte_%' referente à fração de pixels descartados
    sobre o total de pixels da imagem.
    """
    if seg_map is None or seg_map.size == 0:
        return {"planta_%": 0.0, "palha_%": 0.0, "solo_%": 0.0, "descarte_%": 0.0}

    if discard_mask is None or discard_mask.shape != seg_map.shape:
        # sem máscara válida → comportamento idêntico ao cálculo normal
        base = calculate_percentages(seg_map)
        base["descarte_%"] = 0.0
        return base

    total_pixels = seg_map.size
    discard = (discard_mask.astype(np.uint8) > 0)
    keep = ~discard

    total_keep = int(np.sum(keep))
    total_discard = total_pixels - total_keep

    if total_keep == 0:
        # tudo descartado → 100% descarte, demais 0%
        return {"solo_%": 0.0, "palha_%": 0.0, "planta_%": 0.0, "descarte_%": 100.0}

    solo = int(np.sum((seg_map == 0) & keep))
    palha = int(np.sum((seg_map == 1) & keep))
    planta = int(np.sum((seg_map == 2) & keep))

    return {
        "solo_%": round((solo / total_keep) * 100, 2),
        "palha_%": round((palha / total_keep) * 100, 2),
        "planta_%": round((planta / total_keep) * 100, 2),
        "descarte_%": round((total_discard / total_pixels) * 100, 2),
    }
