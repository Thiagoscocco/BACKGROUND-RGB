import numpy as np


def _percent(count, total):
    return round((count / total) * 100, 2)


def calculate_percentages(seg_map):
    if seg_map is None or seg_map.size == 0:
        return {"planta_%": 0.0, "palha_%": 0.0, "solo_%": 0.0}
    total = seg_map.size
    return {
        "solo_%": _percent(np.sum(seg_map == 0), total),
        "palha_%": _percent(np.sum(seg_map == 1), total),
        "planta_%": _percent(np.sum(seg_map == 2), total),
    }


def calculate_percentages_with_discard(seg_map, discard_mask):
    if seg_map is None or seg_map.size == 0:
        return {"planta_%": 0.0, "palha_%": 0.0, "solo_%": 0.0, "descarte_%": 0.0}

    if discard_mask is None or discard_mask.shape != seg_map.shape:
        base = calculate_percentages(seg_map)
        base["descarte_%"] = 0.0
        return base

    keep = ~(discard_mask.astype(np.uint8) > 0)
    total_pixels = seg_map.size
    total_keep = int(np.sum(keep))
    if total_keep == 0:
        return {"solo_%": 0.0, "palha_%": 0.0, "planta_%": 0.0, "descarte_%": 100.0}

    return {
        "solo_%": _percent(int(np.sum((seg_map == 0) & keep)), total_keep),
        "palha_%": _percent(int(np.sum((seg_map == 1) & keep)), total_keep),
        "planta_%": _percent(int(np.sum((seg_map == 2) & keep)), total_keep),
        "descarte_%": _percent(total_pixels - total_keep, total_pixels),
    }


def invert_metrics(metrics):
    if metrics is None:
        return metrics
    swapped = dict(metrics)
    if "solo_%" in swapped and "palha_%" in swapped:
        swapped["solo_%"], swapped["palha_%"] = swapped["palha_%"], swapped["solo_%"]
    return swapped


def merge_straw_into_soil(metrics):
    if metrics is None:
        return metrics
    merged = dict(metrics)
    try:
        straw_val = float(merged.get("palha_%", 0) or 0)
        soil_val = float(merged.get("solo_%", 0) or 0)
    except (TypeError, ValueError):
        return merged
    merged["solo_%"] = round(max(min(soil_val + straw_val, 100.0), 0.0), 2)
    merged["palha_%"] = 0.0
    return merged


def discard_percentage(discard_mask):
    if discard_mask is None or not hasattr(discard_mask, "size") or discard_mask.size == 0:
        return None
    discard_pixels = int(np.count_nonzero(discard_mask))
    if discard_pixels == 0:
        return None
    return _percent(discard_pixels, discard_mask.size)


def build_metrics_rows(items, invert, ignore_straw):
    rows = []
    for name, _img, seg_map, discard_mask in items:
        if discard_mask is not None and getattr(discard_mask, "shape", None) == seg_map.shape:
            metrics = calculate_percentages_with_discard(seg_map, discard_mask)
        else:
            metrics = calculate_percentages(seg_map)
        if invert:
            metrics = invert_metrics(metrics)
        if ignore_straw:
            metrics = merge_straw_into_soil(metrics)
        rows.append((name, metrics))
    return rows
