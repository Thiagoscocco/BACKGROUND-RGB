import re
from dataclasses import dataclass


@dataclass(frozen=True)
class CatalogItem:
    id: str
    name: str
    label: str
    kind: str
    sequence: int = 0
    date: str = ""
    modified_time: str = ""


PATTERNS = {
    "experiment": re.compile(r"^E(?P<code>[0-9a-fA-F]{8})_(?P<label>.+)$"),
    "block": re.compile(r"^B(?P<sequence>\d+)_(?P<label>.+)$"),
    "reading": re.compile(r"^L(?P<sequence>\d+)_(?P<date>\d{4}-\d{2}-\d{2})$"),
    "parcel": re.compile(r"^P(?P<sequence>\d+)_(?P<label>.+)$"),
}


def child_folder_kinds(parent_kind, grandparent_kind=None):
    if parent_kind == "experiment":
        return ("reading", "block")
    if parent_kind == "reading":
        return ("block",) if grandparent_kind == "experiment" else ("parcel",)
    if parent_kind == "block":
        return ("reading",) if grandparent_kind == "experiment" else ("parcel",)
    return ()


def parse_folder(file, kind):
    match = PATTERNS[kind].match(file["name"])
    if not match:
        return None
    parts = match.groupdict()
    sequence = int(parts.get("sequence") or 0)
    date = parts.get("date") or ""
    if kind == "reading":
        label = f"Leitura {sequence:02d} • {date[8:10]}/{date[5:7]}/{date[:4]}"
    else:
        label = (parts.get("label") or file["name"]).replace("_", " ")
    return CatalogItem(
        id=file["id"], name=file["name"], label=label,
        kind=kind, sequence=sequence, date=date,
        modified_time=file.get("modifiedTime", ""),
    )


def parse_image(file):
    if not file["name"].lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".bmp")):
        return None
    return CatalogItem(
        id=file["id"], name=file["name"], label=file["name"],
        kind="image", modified_time=file.get("modifiedTime", ""),
    )


def folder_name(prefix, sequence, label):
    clean = "_".join(label.strip().split())
    clean = "".join(char for char in clean if char.isalnum() or char in "-_")
    return f"{prefix}{sequence}_{clean[:60]}"
