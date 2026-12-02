import os


def unique_export_path(folder, filename):
    path = os.path.join(folder, filename)
    if not os.path.exists(path):
        return path
    stem, extension = os.path.splitext(filename)
    suffix = 2
    while os.path.exists(os.path.join(folder, f"{stem}_{suffix}{extension}")):
        suffix += 1
    return os.path.join(folder, f"{stem}_{suffix}{extension}")
