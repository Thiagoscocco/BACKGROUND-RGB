import csv
import json
import sqlite3
from contextlib import closing
from datetime import datetime

from backgroundrgb import __version__
from backgroundrgb.config import LOCAL_RESULTS_DB_PATH

SCHEMA_VERSION = "1"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    chave TEXT PRIMARY KEY,
    valor TEXT
);
CREATE TABLE IF NOT EXISTS processamentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    experimento_codigo TEXT NOT NULL,
    experimento_nome TEXT NOT NULL,
    leitura_codigo TEXT NOT NULL,
    leitura_data TEXT,
    talhao_codigo TEXT NOT NULL,
    talhao_nome TEXT NOT NULL,
    parcela_codigo TEXT NOT NULL,
    parcela_nome TEXT NOT NULL,
    processado_em TEXT NOT NULL,
    calibracao_nome TEXT,
    calibracao TEXT,
    ajustes TEXT,
    desconsiderar_palha INTEGER NOT NULL DEFAULT 0,
    inversao INTEGER NOT NULL DEFAULT 0,
    versao_app TEXT,
    UNIQUE (experimento_codigo, leitura_codigo, talhao_codigo, parcela_codigo)
);
CREATE TABLE IF NOT EXISTS imagens (
    processamento_id INTEGER NOT NULL REFERENCES processamentos(id) ON DELETE CASCADE,
    imagem TEXT NOT NULL,
    planta REAL NOT NULL,
    palha REAL NOT NULL,
    solo REAL NOT NULL,
    descarte REAL NOT NULL,
    PRIMARY KEY (processamento_id, imagem)
);
"""

EXPORT_COLUMNS = (
    ("experimento_codigo", "Experimento"),
    ("experimento_nome", "Nome do experimento"),
    ("leitura_codigo", "Leitura"),
    ("leitura_data", "Data"),
    ("talhao_codigo", "Talhão"),
    ("talhao_nome", "Nome do talhão"),
    ("parcela_codigo", "Parcela"),
    ("parcela_nome", "Nome da parcela"),
    ("imagem", "Imagem"),
    ("planta", "Planta (%)"),
    ("palha", "Palhada (%)"),
    ("solo", "Solo (%)"),
    ("descarte", "Descarte (%)"),
    ("processado_em", "Processado em"),
    ("calibracao_nome", "Calibração"),
)


def _connect(db_path=None):
    path = db_path or LOCAL_RESULTS_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(_SCHEMA)
    connection.execute(
        "INSERT OR IGNORE INTO meta (chave, valor) VALUES ('schema', ?)", (SCHEMA_VERSION,)
    )
    connection.commit()
    return connection


def check_database(db_path):
    try:
        with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)) as connection:
            if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("arquivo corrompido")
            tables = {row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'")}
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"não é um banco SQLite válido ({exc})") from exc
    if not {"processamentos", "imagens"} <= tables:
        raise ValueError("o arquivo não é um banco de resultados do BackgroundRGB")


def _key_params(key):
    return (key.experimento_codigo, key.leitura_codigo, key.talhao_codigo, key.parcela_codigo)


# ----------------------------------------------------------------------
# Gravação
# ----------------------------------------------------------------------
def find_processamento(key, db_path=None):
    with closing(_connect(db_path)) as connection:
        row = connection.execute(
            """SELECT p.*, (SELECT COUNT(*) FROM imagens i WHERE i.processamento_id = p.id) AS n_imagens
               FROM processamentos p
               WHERE experimento_codigo = ? AND leitura_codigo = ? AND talhao_codigo = ? AND parcela_codigo = ?""",
            _key_params(key),
        ).fetchone()
        return dict(row) if row else None


def save_processamento(key, metrics_rows, calibration_name, calibration, adjustments,
                       ignore_straw, inverted, db_path=None):
    if not metrics_rows:
        raise ValueError("Nenhuma imagem para salvar.")
    with closing(_connect(db_path)) as connection, connection:
        connection.execute(
            """DELETE FROM processamentos
               WHERE experimento_codigo = ? AND leitura_codigo = ? AND talhao_codigo = ? AND parcela_codigo = ?""",
            _key_params(key),
        )
        cursor = connection.execute(
            """INSERT INTO processamentos (
                   experimento_codigo, experimento_nome, leitura_codigo, leitura_data,
                   talhao_codigo, talhao_nome, parcela_codigo, parcela_nome,
                   processado_em, calibracao_nome, calibracao, ajustes,
                   desconsiderar_palha, inversao, versao_app)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                key.experimento_codigo, key.experimento_nome, key.leitura_codigo, key.leitura_data,
                key.talhao_codigo, key.talhao_nome, key.parcela_codigo, key.parcela_nome,
                datetime.now().isoformat(timespec="seconds"),
                calibration_name,
                json.dumps(calibration) if calibration is not None else None,
                json.dumps(adjustments) if adjustments is not None else None,
                int(bool(ignore_straw)), int(bool(inverted)), __version__,
            ),
        )
        processamento_id = cursor.lastrowid
        connection.executemany(
            """INSERT INTO imagens (processamento_id, imagem, planta, palha, solo, descarte)
               VALUES (?, ?, ?, ?, ?, ?)""",
            [
                (
                    processamento_id,
                    name,
                    float(metrics.get("planta_%", 0) or 0),
                    float(metrics.get("palha_%", 0) or 0),
                    float(metrics.get("solo_%", 0) or 0),
                    float(metrics.get("descarte_%", 0) or 0),
                )
                for name, metrics in metrics_rows
            ],
        )
    return processamento_id


def delete_processamentos(keys, db_path=None):
    keys = [tuple(key) for key in keys]
    if not keys:
        return 0
    with closing(_connect(db_path)) as connection, connection:
        deleted = 0
        for key in keys:
            deleted += connection.execute(
                """DELETE FROM processamentos
                   WHERE experimento_codigo = ? AND leitura_codigo = ? AND talhao_codigo = ? AND parcela_codigo = ?""",
                key,
            ).rowcount
    return deleted


# ----------------------------------------------------------------------
# Consultas
# ----------------------------------------------------------------------
def saved_parcel_codes(experimento, leitura, talhao, db_path=None):
    with closing(_connect(db_path)) as connection:
        return {
            row[0] for row in connection.execute(
                """SELECT parcela_codigo FROM processamentos
                   WHERE experimento_codigo = ? AND leitura_codigo = ? AND talhao_codigo = ?""",
                (experimento, leitura, talhao),
            )
        }


def list_experiments(db_path=None):
    with closing(_connect(db_path)) as connection:
        return [dict(row) for row in connection.execute(
            """SELECT experimento_codigo AS codigo, MAX(experimento_nome) AS nome
               FROM processamentos GROUP BY experimento_codigo ORDER BY experimento_codigo"""
        )]


def list_leituras(experimento, db_path=None):
    with closing(_connect(db_path)) as connection:
        return [dict(row) for row in connection.execute(
            """SELECT leitura_codigo AS codigo, MAX(leitura_data) AS data
               FROM processamentos WHERE experimento_codigo = ?
               GROUP BY leitura_codigo
               ORDER BY data IS NULL, data, leitura_codigo""",
            (experimento,),
        )]


def list_talhoes(experimento, db_path=None):
    with closing(_connect(db_path)) as connection:
        return [dict(row) for row in connection.execute(
            """SELECT talhao_codigo AS codigo, MAX(talhao_nome) AS nome
               FROM processamentos WHERE experimento_codigo = ?
               GROUP BY talhao_codigo ORDER BY talhao_codigo""",
            (experimento,),
        )]


def image_rows(experimento, leituras=None, talhao=None, db_path=None):
    query = """
        SELECT p.id AS processamento_id, p.experimento_codigo, p.experimento_nome,
               p.leitura_codigo, p.leitura_data, p.talhao_codigo, p.talhao_nome,
               p.parcela_codigo, p.parcela_nome, p.processado_em, p.calibracao_nome,
               i.imagem, i.planta, i.palha, i.solo, i.descarte
        FROM processamentos p JOIN imagens i ON i.processamento_id = p.id
        WHERE p.experimento_codigo = ?"""
    params = [experimento]
    if leituras is not None:
        leituras = list(leituras)
        if not leituras:
            return []
        query += f" AND p.leitura_codigo IN ({', '.join('?' for _ in leituras)})"
        params.extend(leituras)
    if talhao is not None:
        query += " AND p.talhao_codigo = ?"
        params.append(talhao)
    query += " ORDER BY p.leitura_data, p.leitura_codigo, p.talhao_codigo, p.parcela_codigo, i.imagem"
    with closing(_connect(db_path)) as connection:
        return [dict(row) for row in connection.execute(query, params)]


def processamentos_overview(db_path=None):
    with closing(_connect(db_path)) as connection:
        return [dict(row) for row in connection.execute(
            """SELECT p.id, p.experimento_codigo, p.experimento_nome, p.leitura_codigo, p.leitura_data,
                      p.talhao_codigo, p.talhao_nome, p.parcela_codigo, p.parcela_nome,
                      p.processado_em, p.calibracao_nome,
                      (SELECT COUNT(*) FROM imagens i WHERE i.processamento_id = p.id) AS n_imagens
               FROM processamentos p
               ORDER BY p.experimento_codigo, p.leitura_data, p.leitura_codigo,
                        p.talhao_codigo, p.parcela_codigo"""
        )]


def export_rows_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow([label for _, label in EXPORT_COLUMNS])
        for row in rows:
            writer.writerow([row.get(field, "") for field, _ in EXPORT_COLUMNS])
