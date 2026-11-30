from pathlib import Path

import numpy as np
from PIL import Image

from .classification_service import ClassificationService
from .image_utils import pil_image_to_base64, zoom_rgba_to_mask
from .segmentation_service import OnnxSegmentationService


class AnalysisService:
    def __init__(self, model_revision="rev2"):
        if model_revision == "rev1":
            self.segmentation_service = OnnxSegmentationService()
        elif model_revision == "rev2":
            from .yolo_segmentation_service import YoloSegmentationService

            self.segmentation_service = YoloSegmentationService()
        else:
            raise ValueError(f"Revisão de segmentação inválida: {model_revision}")
        self.classification_service = ClassificationService()

    def process_image(self, image_path: Path, confidence: float, damage_mode: str):
        segmentation = self.segmentation_service.segment_image(image_path, confidence)
        classification = self.classification_service.classify_image(
            original_rgb=segmentation["original_rgb"],
            leaf_mask=segmentation["leaf_mask"],
            damage_mode=damage_mode,
        )

        original_view = zoom_rgba_to_mask(
            segmentation["segmented_rgba"],
            segmentation["leaf_mask"],
        )
        overlay_rgba = self.classification_service.build_overlay_rgba(
            segmentation["segmented_rgba"],
            classification["healthy_mask"],
            classification["severity_mask"],
        )
        overlay_view = zoom_rgba_to_mask(overlay_rgba, segmentation["leaf_mask"])

        map_rgba = self.classification_service.build_map_rgba(
            classification["healthy_mask"],
            classification["severity_mask"],
        )
        map_view = zoom_rgba_to_mask(map_rgba, segmentation["leaf_mask"])

        return {
            "view_sources": {
                "original": pil_image_to_base64(Image.fromarray(original_view, mode="RGBA")),
                "sobreposicao": pil_image_to_base64(Image.fromarray(overlay_view, mode="RGBA")),
                "mapa": pil_image_to_base64(Image.fromarray(map_view, mode="RGBA")),
            },
            "healthy_pct": classification["healthy_pct"],
            "severity_pct": classification["severity_pct"],
        }
