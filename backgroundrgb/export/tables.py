import csv
import os
from datetime import datetime

from openpyxl import Workbook

from backgroundrgb.config import RESULT_COLUMNS, RESULT_SHEET_NAME


def _row_values(name, metrics):
    return [
        name,
        metrics.get("planta_%", 0),
        metrics.get("palha_%", 0),
        metrics.get("solo_%", 0),
        metrics.get("descarte_%", 0)
    ]


def save_results_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(list(RESULT_COLUMNS))
        for name, metrics in rows:
            writer.writerow(_row_values(name, metrics))


def save_results_workbook(rows, folder):
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = RESULT_SHEET_NAME
    worksheet.append(list(RESULT_COLUMNS))
    for name, metrics in rows:
        worksheet.append(_row_values(name, metrics))
    for column, width in (("A", 36), ("B", 16), ("C", 16), ("D", 16), ("E", 16)):
        worksheet.column_dimensions[column].width = width
    path = os.path.join(folder, "resultados_classificacao.xlsx")
    if os.path.exists(path):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"resultados_classificacao_{timestamp}.xlsx"
        path = os.path.join(folder, filename)
        if os.path.exists(path):
            suffix = 2
            while os.path.exists(os.path.join(folder, f"resultados_classificacao_{timestamp}_{suffix}.xlsx")):
                suffix += 1
            path = os.path.join(folder, f"resultados_classificacao_{timestamp}_{suffix}.xlsx")
    workbook.save(path)
