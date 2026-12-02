import csv
from pathlib import Path

from backgroundrgb.analysis.loader import COLUMNS


def save_analysis_tables(parcels, summary, folder):
    destination = Path(folder)
    consolidated_path = destination / "dados_consolidados.csv"
    with consolidated_path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(("Talhão", *COLUMNS))
        for name, records in parcels.items():
            for record in records:
                writer.writerow((name, *(record[column] for column in COLUMNS)))
    summary_path = destination / "resumo_por_talhao.csv"
    with summary_path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
