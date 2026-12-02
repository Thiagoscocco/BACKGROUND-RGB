import re
from dataclasses import dataclass
from datetime import date
from pathlib import PurePosixPath

LEITURA_DATE_PATTERN = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


def split_code(folder_name):
    code, _, rest = folder_name.partition("_")
    return code.strip(), rest.strip()


def leitura_date(folder_name, created_time=None):
    match = LEITURA_DATE_PATTERN.search(folder_name)
    if match:
        try:
            return date(*map(int, match.groups())).isoformat()
        except ValueError:
            pass
    if created_time:
        return created_time[:10]
    return None


@dataclass(frozen=True)
class ParcelKey:
    experimento_codigo: str
    experimento_nome: str
    leitura_codigo: str
    leitura_data: str
    talhao_codigo: str
    talhao_nome: str
    parcela_codigo: str
    parcela_nome: str

    def describe(self):
        data = self.leitura_data or "sem data"
        if self.leitura_data:
            ano, mes, dia = self.leitura_data.split("-")
            data = f"{dia}/{mes}/{ano}"
        return (
            f"{self.experimento_codigo} › {self.leitura_codigo} ({data}) › "
            f"{self.talhao_codigo} › {self.parcela_codigo}"
        )


def build_parcel_key(experiment_folder, leitura_folder, talhao_folder, parcela_name):
    exp_code, exp_name = split_code(experiment_folder["name"])
    lei_code, _ = split_code(leitura_folder["name"])
    tal_code, tal_name = split_code(talhao_folder["name"])
    par_code, par_name = split_code(parcela_name)
    return ParcelKey(
        experimento_codigo=exp_code,
        experimento_nome=exp_name or exp_code,
        leitura_codigo=lei_code,
        leitura_data=leitura_date(leitura_folder["name"], leitura_folder.get("createdTime")),
        talhao_codigo=tal_code,
        talhao_nome=tal_name or tal_code,
        parcela_codigo=par_code,
        parcela_nome=par_name or par_code,
    )


def merge_same_name_folders(folders):
    merged = {}
    for item in sorted(folders, key=lambda f: (f["name"].casefold(), f.get("createdTime", ""), f["id"])):
        key = item["name"].casefold()
        if key not in merged:
            merged[key] = dict(item, ids=[item["id"]])
        else:
            merged[key]["ids"].append(item["id"])
    return list(merged.values())


def unique_images(images):
    seen_content = set()
    used_names = set()
    result = []
    for image in sorted(images, key=lambda i: (i["name"].casefold(), i.get("createdTime", ""), i["id"])):
        content = image.get("md5Checksum")
        if content and content in seen_content:
            continue
        if content:
            seen_content.add(content)
        name = image["name"]
        if name.casefold() in used_names:
            stem, suffix = PurePosixPath(name).stem, PurePosixPath(name).suffix
            counter = 2
            while f"{stem} ({counter}){suffix}".casefold() in used_names:
                counter += 1
            name = f"{stem} ({counter}){suffix}"
        used_names.add(name.casefold())
        result.append(dict(image, display_name=name))
    return result
