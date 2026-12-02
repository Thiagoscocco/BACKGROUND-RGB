from collections import OrderedDict, defaultdict
from statistics import mean, stdev

from backgroundrgb.analysis.loader import METRICS

CLASS_FIELDS = (("planta", "Planta (%)"), ("palha", "Palhada (%)"), ("solo", "Solo (%)"), ("descarte", "Descarte (%)"))


def talhao_label(row):
    return f"{row['talhao_codigo']} {row['talhao_nome']}".strip()


def parcela_label(row):
    return f"{row['parcela_codigo']} {row['parcela_nome']}".strip()


def _record(values):
    return {label: values[field] for field, label in CLASS_FIELDS}


def _sd(values):
    return stdev(values) if len(values) > 1 else 0.0


def parcel_means(rows):
    groups = OrderedDict()
    for row in rows:
        key = (row["leitura_codigo"], row["talhao_codigo"], row["parcela_codigo"])
        groups.setdefault(key, {"row": row, "images": []})["images"].append(row)
    result = []
    for group in groups.values():
        images = group["images"]
        entry = dict(group["row"])
        for field, _ in CLASS_FIELDS:
            entry[field] = mean(image[field] for image in images)
        entry["n_imagens"] = len(images)
        result.append(entry)
    return result


# ----------------------------------------------------------------------
# Comparação espacial (uma leitura)
# ----------------------------------------------------------------------
def spatial_groups(rows, by):
    groups = OrderedDict()
    if by == "talhoes":
        for parcel in parcel_means(rows):
            groups.setdefault(talhao_label(parcel), []).append(_record(parcel))
    else:
        for row in rows:
            groups.setdefault(parcela_label(row), []).append(_record(row))
    return groups


# ----------------------------------------------------------------------
# Variação temporal
# ----------------------------------------------------------------------
def temporal_series(rows, by):
    buckets = defaultdict(lambda: defaultdict(list))
    leitura_dates = {}
    if by == "talhoes":
        for parcel in parcel_means(rows):
            buckets[talhao_label(parcel)][parcel["leitura_codigo"]].append(parcel)
            leitura_dates[parcel["leitura_codigo"]] = parcel["leitura_data"]
    else:
        for row in rows:
            buckets[parcela_label(row)][row["leitura_codigo"]].append(row)
            leitura_dates[row["leitura_codigo"]] = row["leitura_data"]

    series = OrderedDict()
    for entity in sorted(buckets, key=_natural_key):
        points = []
        for leitura, items in buckets[entity].items():
            point = {"leitura": leitura, "data": leitura_dates[leitura], "n": len(items)}
            for field, label in CLASS_FIELDS:
                values = [item[field] for item in items]
                name = label.removesuffix(" (%)")
                point[name] = mean(values)
                point[f"{name} DP"] = _sd(values)
            points.append(point)
        points.sort(key=lambda p: (p["data"] is None, p["data"] or "", p["leitura"]))
        series[entity] = points
    return series


def temporal_table(series, entity_label):
    table = []
    for entity, points in series.items():
        for point in points:
            row = {entity_label: entity, "Leitura": point["leitura"], "Data": point["data"], "N": point["n"]}
            for label in METRICS:
                name = label.removesuffix(" (%)")
                row[f"{name} média (%)"] = round(point[name], 4)
                row[f"{name} DP (%)"] = round(point[f"{name} DP"], 4)
            table.append(row)
    return table


def _natural_key(text):
    import re

    return [(0, int(part)) if part.isdigit() else (1, part.casefold()) for part in re.split(r"(\d+)", text)]
