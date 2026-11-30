from dataclasses import asdict, dataclass
from pathlib import Path

from .catalog import parse_folder, parse_image
from .config import PROCESSING_VERSION


FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"


@dataclass
class ReadingCount:
    id: str
    label: str
    total: int = 0
    processed: int = 0
    pending: int = 0


@dataclass(frozen=True)
class ProcessingSummary:
    total: int
    already_processed: int
    newly_processed: int
    pending: int
    removed: int
    cancelled: bool


class ProcessingJob:
    def __init__(self, drive, store, processor, experiment, confidence, default_mode,
                 model_revision, cancel_event, report):
        self.drive = drive
        self.store = store
        self.processor = processor
        self.experiment = experiment
        self.confidence = confidence
        self.default_mode = default_mode
        self.model_revision = model_revision
        self.cancel_event = cancel_event
        self.report = report

    def _folders(self, parent_id, kind):
        return [item for file in self.drive.list_children(parent_id)
                if file.get("mimeType") == FOLDER_MIME_TYPE
                if (item := parse_folder(file, kind)) is not None]

    def _reading_blocks(self):
        for file in self.drive.list_children(self.experiment.id):
            if self.cancel_event.is_set():
                return
            if file.get("mimeType") != FOLDER_MIME_TYPE:
                continue
            reading = parse_folder(file, "reading")
            if reading is not None:
                blocks = self._folders(reading.id, "block")
                if not blocks:
                    yield reading, None, None, reading.label
                for block in blocks:
                    yield reading, block, block.id, reading.label
                continue
            block = parse_folder(file, "block")
            if block is not None:
                for reading in self._folders(block.id, "reading"):
                    yield reading, block, reading.id, f"{reading.label} · {block.label}"

    def _up_to_date(self, image, mode):
        old = self.store.get_result(image.id)
        return bool(
            old
            and old["processing_version"] == PROCESSING_VERSION
            and old["modified_time"] == image.modified_time
            and old["confidence"] == round(self.confidence, 4)
            and old["model_revision"] == self.model_revision
            and old["damage_mode"] == mode
            and all(Path(old[key]).exists() for key in
                    ("original_path", "overlay_path", "map_path"))
        )

    def _scan(self):
        readings = {}
        pending_jobs = []
        seen_ids = set()
        ignored_ids = self.store.list_ignored_image_ids(self.experiment.id)
        for reading, block, parcel_parent_id, label in self._reading_blocks():
            if self.cancel_event.is_set():
                break
            self.report("scan", {"message": f"Verificando {label}…"})
            count = readings.setdefault(reading.id, ReadingCount(reading.id, label))
            if block is None:
                continue
            mode = self.store.get_reading_mode(reading.id)
            if mode is None:
                mode = self.default_mode
                self.store.set_reading_mode(reading.id, mode)
            for parcel in self._folders(parcel_parent_id, "parcel"):
                if self.cancel_event.is_set():
                    break
                for file in self.drive.list_children(parcel.id):
                    if self.cancel_event.is_set():
                        break
                    image = parse_image(file)
                    if image is None:
                        continue
                    seen_ids.add(image.id)
                    if image.id in ignored_ids:
                        continue
                    count.total += 1
                    if self._up_to_date(image, mode):
                        count.processed += 1
                    else:
                        count.pending += 1
                        pending_jobs.append((reading, block, parcel, image, mode))
        return readings, pending_jobs, seen_ids

    def run(self):
        readings, pending_jobs, seen_ids = self._scan()
        total = sum(row.total for row in readings.values())
        already = sum(row.processed for row in readings.values())
        self.report("inventory", {
            "readings": [asdict(row) for row in readings.values() if row.pending > 0],
            "total": total,
            "processed": already,
        })

        newly_processed = 0
        for reading, block, parcel, image, mode in pending_jobs:
            if self.cancel_event.is_set():
                break
            self.report("current", {
                "message": f"Processando {reading.label} · {block.label} · {parcel.label} · {image.label}"
            })
            source = self.drive.download_image(image.id, image.modified_time, image.name)
            if self.cancel_event.is_set():
                break
            result = self.processor.process(
                source, image.id, self.confidence, mode,
                model_revision=self.model_revision,
            )
            self.store.save_result(
                image.id,
                {
                    "experiment_id": self.experiment.id,
                    "block_id": block.id,
                    "reading_id": reading.id,
                    "parcel_id": parcel.id,
                    "reading_date": reading.date,
                },
                image.modified_time, self.confidence, mode, self.model_revision, result,
            )
            row = readings[reading.id]
            row.processed += 1
            row.pending -= 1
            newly_processed += 1
            self.report("progress", {
                "reading_id": reading.id,
                "reading_processed": row.processed,
                "reading_pending": row.pending,
                "processed": already + newly_processed,
                "total": total,
                "newly_processed": newly_processed,
            })

        removed = 0
        if not self.cancel_event.is_set():
            for previous in self.store.list_experiment_results(self.experiment.id):
                if previous["file_id"] not in seen_ids:
                    self.store.delete_result(previous["file_id"])
                    removed += 1
            self.store.remove_missing_ignored_images(self.experiment.id, seen_ids)

        return ProcessingSummary(
            total=total,
            already_processed=already,
            newly_processed=newly_processed,
            pending=total - already - newly_processed,
            removed=removed,
            cancelled=self.cancel_event.is_set(),
        )
