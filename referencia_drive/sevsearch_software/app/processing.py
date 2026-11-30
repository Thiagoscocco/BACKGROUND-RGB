import base64
from pathlib import Path

from .config import RESULTS_DIR, ensure_data_dirs
from .processing_engine.config import get_model_path, normalize_model_revision


class Processor:
    def __init__(self):
        self._service = None
        self._service_revision = None

    def _get_service(self, model_revision):
        revision = normalize_model_revision(model_revision)
        if self._service is None or self._service_revision != revision:
            model_path = get_model_path(revision)
            if not model_path.is_file():
                raise FileNotFoundError(f"Modelo {revision.upper()} não encontrado: {model_path}")

            from .processing_engine.analysis_service import AnalysisService

            self._service = AnalysisService(revision)
            self._service_revision = revision
        return self._service

    def process(self, image_path, output_id, confidence, damage_mode, model_revision="rev2"):
        ensure_data_dirs()
        analysis = self._get_service(model_revision).process_image(
            image_path=Path(image_path),
            confidence=confidence,
            damage_mode=damage_mode,
        )
        output_dir = RESULTS_DIR / output_id
        output_dir.mkdir(parents=True, exist_ok=True)
        paths = {}
        for mode, filename in (
            ("original", "original.png"),
            ("sobreposicao", "sobreposicao.png"),
            ("mapa", "mapa.png"),
        ):
            target = output_dir / filename
            temporary = target.with_suffix(".png.tmp")
            temporary.write_bytes(base64.b64decode(analysis["view_sources"][mode]))
            temporary.replace(target)
            key = {"original": "original_path", "sobreposicao": "overlay_path", "mapa": "map_path"}[mode]
            paths[key] = target
        return {
            "healthy_pct": analysis["healthy_pct"],
            "severity_pct": analysis["severity_pct"],
            "source_path": Path(image_path),
            **paths,
        }
