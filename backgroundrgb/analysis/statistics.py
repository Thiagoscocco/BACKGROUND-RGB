from statistics import mean, median, stdev

from backgroundrgb.analysis.loader import METRICS


def summarize_parcels(parcels, group_label="Talhão", count_label="Fotos"):
    summary = []
    for name, records in parcels.items():
        row = {group_label: name, count_label: len(records)}
        for column in METRICS:
            values = [record[column] for record in records]
            label = column.removesuffix(" (%)")
            row[f"{label} média (%)"] = mean(values)
            row[f"{label} mediana (%)"] = median(values)
            row[f"{label} DP (%)"] = stdev(values) if len(values) > 1 else 0.0
            row[f"{label} mínimo (%)"] = min(values)
            row[f"{label} máximo (%)"] = max(values)
        row["Cobertura média (%)"] = mean(
            record["Planta (%)"] + record["Palhada (%)"] for record in records
        )
        summary.append(row)
    return summary
