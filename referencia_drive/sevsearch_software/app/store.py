import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .config import DATA_DIR, DATABASE_PATH, PROCESSING_VERSION, ensure_data_dirs


class Store:
    def __init__(self):
        ensure_data_dirs()
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS experiments (
                    folder_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    culture TEXT NOT NULL DEFAULT '',
                    start_date TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS reading_modes (
                    folder_id TEXT PRIMARY KEY,
                    damage_mode TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ignored_images (
                    file_id TEXT PRIMARY KEY,
                    experiment_id TEXT NOT NULL DEFAULT '',
                    reading_id TEXT NOT NULL DEFAULT '',
                    ignored_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS image_results (
                    file_id TEXT PRIMARY KEY,
                    experiment_id TEXT NOT NULL DEFAULT '',
                    block_id TEXT NOT NULL DEFAULT '',
                    reading_id TEXT NOT NULL DEFAULT '',
                    parcel_id TEXT NOT NULL DEFAULT '',
                    reading_date TEXT NOT NULL DEFAULT '',
                    modified_time TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    processing_version INTEGER NOT NULL DEFAULT 1,
                    model_revision TEXT NOT NULL DEFAULT 'rev1',
                    damage_mode TEXT NOT NULL,
                    healthy_pct REAL NOT NULL,
                    severity_pct REAL NOT NULL,
                    source_path TEXT NOT NULL,
                    original_path TEXT NOT NULL,
                    overlay_path TEXT NOT NULL,
                    map_path TEXT NOT NULL,
                    processed_at TEXT NOT NULL
                );
                """
            )
            existing = {
                row["name"] for row in connection.execute("PRAGMA table_info(image_results)")
            }
            migrations = {
                "experiment_id": "TEXT NOT NULL DEFAULT ''",
                "block_id": "TEXT NOT NULL DEFAULT ''",
                "reading_id": "TEXT NOT NULL DEFAULT ''",
                "parcel_id": "TEXT NOT NULL DEFAULT ''",
                "reading_date": "TEXT NOT NULL DEFAULT ''",
                "processing_version": "INTEGER NOT NULL DEFAULT 1",
                "model_revision": "TEXT NOT NULL DEFAULT 'rev1'",
            }
            for column, definition in migrations.items():
                if column not in existing:
                    connection.execute(
                        f"ALTER TABLE image_results ADD COLUMN {column} {definition}"
                    )

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(DATABASE_PATH, timeout=30)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def save_experiment(self, folder_id, name, culture, start_date, description):
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO experiments
                   (folder_id, name, culture, start_date, description, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(folder_id) DO UPDATE SET
                     name = excluded.name,
                     culture = excluded.culture,
                     start_date = excluded.start_date,
                     description = excluded.description""",
                (folder_id, name, culture, start_date, description,
                 datetime.now(timezone.utc).isoformat(timespec="seconds")),
            )

    def get_experiment(self, folder_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM experiments WHERE folder_id = ?", (folder_id,)
            ).fetchone()
        return dict(row) if row else None

    def list_experiments(self):
        with self._connect() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT * FROM experiments ORDER BY created_at DESC"
            )]

    def set_reading_mode(self, folder_id, damage_mode):
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO reading_modes (folder_id, damage_mode) VALUES (?, ?)
                   ON CONFLICT(folder_id) DO UPDATE SET damage_mode = excluded.damage_mode""",
                (folder_id, damage_mode),
            )

    def get_reading_mode(self, folder_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT damage_mode FROM reading_modes WHERE folder_id = ?", (folder_id,)
            ).fetchone()
        return row["damage_mode"] if row else None

    def get_result(self, file_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM image_results WHERE file_id = ?", (file_id,)
            ).fetchone()
        return dict(row) if row else None

    def save_result(self, file_id, context, modified_time, confidence, damage_mode,
                    model_revision, result):
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO image_results
                   (file_id, experiment_id, block_id, reading_id, parcel_id, reading_date,
                    modified_time, confidence, processing_version, model_revision, damage_mode, healthy_pct,
                    severity_pct, source_path, original_path, overlay_path, map_path, processed_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(file_id) DO UPDATE SET
                     experiment_id = excluded.experiment_id,
                     block_id = excluded.block_id,
                     reading_id = excluded.reading_id,
                     parcel_id = excluded.parcel_id,
                     reading_date = excluded.reading_date,
                     modified_time = excluded.modified_time,
                     confidence = excluded.confidence,
                     processing_version = excluded.processing_version,
                     model_revision = excluded.model_revision,
                     damage_mode = excluded.damage_mode,
                     healthy_pct = excluded.healthy_pct,
                     severity_pct = excluded.severity_pct,
                     source_path = excluded.source_path,
                     original_path = excluded.original_path,
                     overlay_path = excluded.overlay_path,
                     map_path = excluded.map_path,
                     processed_at = excluded.processed_at""",
                (file_id, context["experiment_id"], context["block_id"],
                 context["reading_id"], context["parcel_id"], context["reading_date"],
                 modified_time, confidence, PROCESSING_VERSION, model_revision, damage_mode,
                 result["healthy_pct"], result["severity_pct"],
                 str(result["source_path"]), str(result["original_path"]),
                 str(result["overlay_path"]), str(result["map_path"]),
                 datetime.now(timezone.utc).isoformat(timespec="seconds")),
            )

    def delete_result(self, file_id):
        row = self.get_result(file_id)
        with self._connect() as connection:
            connection.execute("DELETE FROM image_results WHERE file_id = ?", (file_id,))
        if row:
            for key in ("source_path", "original_path", "overlay_path", "map_path"):
                path = Path(row[key])
                if path.is_relative_to(DATA_DIR):
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        pass

    def ignore_image(self, file_id, experiment_id, reading_id):
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO ignored_images
                   (file_id, experiment_id, reading_id, ignored_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(file_id) DO UPDATE SET
                     experiment_id = excluded.experiment_id,
                     reading_id = excluded.reading_id,
                     ignored_at = excluded.ignored_at""",
                (file_id, experiment_id, reading_id,
                 datetime.now(timezone.utc).isoformat(timespec="seconds")),
            )
        self.delete_result(file_id)

    def reconsider_image(self, file_id):
        with self._connect() as connection:
            connection.execute("DELETE FROM ignored_images WHERE file_id = ?", (file_id,))

    def is_image_ignored(self, file_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT 1 FROM ignored_images WHERE file_id = ?", (file_id,)
            ).fetchone()
        return row is not None

    def list_ignored_image_ids(self, experiment_id):
        with self._connect() as connection:
            return {
                row["file_id"] for row in connection.execute(
                    "SELECT file_id FROM ignored_images WHERE experiment_id = ?",
                    (experiment_id,),
                )
            }

    def remove_missing_ignored_images(self, experiment_id, existing_ids):
        existing_ids = set(existing_ids)
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT file_id FROM ignored_images WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchall()
            missing = [row["file_id"] for row in rows if row["file_id"] not in existing_ids]
            connection.executemany(
                "DELETE FROM ignored_images WHERE file_id = ?",
                ((file_id,) for file_id in missing),
            )

    def list_reading_results(self, reading_id):
        with self._connect() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT * FROM image_results WHERE reading_id = ? ORDER BY parcel_id, file_id",
                (reading_id,),
            )]

    def get_reading_summary(self, reading_id, confidence=None, damage_mode=None,
                            block_id=None, parcel_id=None, model_revision=None):
        conditions = ["reading_id = ?", "processing_version = ?"]
        parameters = [reading_id, PROCESSING_VERSION]
        if confidence is not None:
            conditions.append("confidence = ?")
            parameters.append(round(confidence, 4))
        if damage_mode is not None:
            conditions.append("damage_mode = ?")
            parameters.append(damage_mode)
        if model_revision is not None:
            conditions.append("model_revision = ?")
            parameters.append(model_revision)
        if block_id is not None:
            conditions.append("block_id = ?")
            parameters.append(block_id)
        if parcel_id is not None:
            conditions.append("parcel_id = ?")
            parameters.append(parcel_id)
        with self._connect() as connection:
            rows = [dict(row) for row in connection.execute(
                "SELECT * FROM image_results WHERE " + " AND ".join(conditions),
                parameters,
            )]
        rows = [row for row in rows if all(
            Path(row[key]).is_file()
            for key in ("original_path", "overlay_path", "map_path")
        )]
        if not rows:
            return None
        return {
            "image_count": len(rows),
            "healthy_pct": sum(row["healthy_pct"] for row in rows) / len(rows),
            "severity_pct": sum(row["severity_pct"] for row in rows) / len(rows),
        }

    def list_experiment_results(self, experiment_id):
        with self._connect() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT * FROM image_results WHERE experiment_id = ?", (experiment_id,)
            )]
