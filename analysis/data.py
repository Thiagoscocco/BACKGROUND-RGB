import csv
import math
import re
from pathlib import Path
from statistics import mean, median, stdev
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException


COLUMNS = ("Imagem", "Planta (%)", "Palhada (%)", "Solo (%)", "Descarte (%)")
METRICS = COLUMNS[1:]


def _parse_record(path, line_number, row):
    image_name = str(row.get("Imagem") or "").strip()
    if not image_name:
        raise ValueError(f"{path.name}:{line_number}: nome da imagem vazio")
    record = {"Imagem": image_name}
    for column in METRICS:
        try:
            value = float(str(row[column]).strip().replace("%", "").replace(",", "."))
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"{path.name}:{line_number}: {column} inválido") from exc
        if not math.isfinite(value) or not 0 <= value <= 100:
            raise ValueError(f"{path.name}:{line_number}: {column} fora de 0 a 100")
        record[column] = value
    return record


def _read_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        sample = file.read(4096)
        file.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(file, dialect=dialect)
        if reader.fieldnames is None or tuple(reader.fieldnames) != COLUMNS:
            raise ValueError(f"{path.name}: cabeçalho inesperado. Esperado: {', '.join(COLUMNS)}")
        records = [_parse_record(path, line_number, row)
                   for line_number, row in enumerate(reader, start=2)]
        if not records:
            raise ValueError(f"{path.name}: arquivo sem imagens")
        return records


def _read_xlsx(path):
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException) as exc:
        raise ValueError(f"{path.name}: planilha XLSX inválida") from exc
    try:
        if "Classificação" not in workbook.sheetnames:
            raise ValueError(f"{path.name}: aba 'Classificação' não encontrada")
        rows = workbook["Classificação"].iter_rows(values_only=True)
        if tuple(next(rows, ())) != COLUMNS:
            raise ValueError(f"{path.name}: cabeçalho inesperado. Esperado: {', '.join(COLUMNS)}")
        records = [
            _parse_record(path, line_number, dict(zip(COLUMNS, row)))
            for line_number, row in enumerate(rows, start=2)
            if any(value is not None for value in row)
        ]
        if not records:
            raise ValueError(f"{path.name}: arquivo sem imagens")
        return records
    finally:
        workbook.close()


def load_parcels(folder):
    directory = Path(folder)
    def sort_key(path):
        return ([(0, int(part)) if part.isdigit() else (1, part.lower())
                 for part in re.split(r"(\d+)", path.stem)], path.suffix.lower())
    files = sorted(
        (path for path in directory.iterdir()
         if path.is_file() and path.suffix.lower() in {".csv", ".xlsx"}
         and not path.name.startswith(("~$", "resumo_por_", "dados_consolidados"))),
        key=sort_key
    )
    if not files:
        raise ValueError("Nenhum CSV ou XLSX de talhão encontrado na pasta selecionada.")
    parcels = {}
    source_by_name = {}
    for path in files:
        parcel_name = path.stem.casefold()
        if parcel_name in source_by_name:
            previous = source_by_name[parcel_name]
            raise ValueError(
                f"O talhão '{path.stem}' aparece em dois arquivos: "
                f"{previous.name} e {path.name}. Mantenha apenas um deles na pasta."
            )
        source_by_name[parcel_name] = path
        parcels[path.stem] = _read_csv(path) if path.suffix.lower() == ".csv" else _read_xlsx(path)
    return parcels


def summarize_parcels(parcels):
    summary = []
    for name, records in parcels.items():
        row = {"Talhão": name, "Fotos": len(records)}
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
