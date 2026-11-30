from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from ultralytics import YOLO

from .config import get_model_metadata, get_model_path


class YoloSegmentationService:
    def __init__(self):
        self.metadata = get_model_metadata("rev2")
        self.model_path = get_model_path("rev2")
        if not self.model_path.is_file():
            raise FileNotFoundError(f"Modelo YOLO não encontrado: {self.model_path}")
        self.model = YOLO(str(self.model_path), task="segment")

    def segment_image(self, image_path: Path, confidence: float):
        with Image.open(image_path) as source_image:
            image = ImageOps.exif_transpose(source_image).convert("RGB")
        original = np.asarray(image)
        results = self.model.predict(
            # Use the same oriented pixels for inference and classification.
            source=image,
            imgsz=int(self.metadata.get("imgsz", 1280)),
            conf=float(confidence),
            classes=[int(self.metadata.get("class_id", 0))],
            device="cpu",
            retina_masks=True,
            save=False,
            verbose=False,
        )
        result = results[0] if results else None
        masks = getattr(result, "masks", None) if result is not None else None
        expected_shape = original.shape[:2]
        if result is not None and tuple(result.orig_shape) != expected_shape:
            raise ValueError(
                "A imagem usada pela segmentação tem dimensões diferentes da imagem "
                f"da classificação: {result.orig_shape} vs {expected_shape}."
            )
        if masks is None or masks.data is None or len(masks.data) == 0:
            leaf_mask = np.zeros(expected_shape, dtype=np.uint8)
        else:
            leaf_mask = np.any(masks.data.detach().cpu().numpy() > 0, axis=0).astype(np.uint8) * 255
            if leaf_mask.shape != expected_shape:
                raise ValueError(
                    "A máscara da segmentação não corresponde às dimensões da imagem: "
                    f"{leaf_mask.shape} vs {expected_shape}."
                )

        alpha = np.where(leaf_mask > 0, 255, 0).astype(np.uint8)
        segmented_rgba = np.dstack((original, alpha))
        return {
            "original_rgb": original,
            "leaf_mask": leaf_mask,
            "segmented_rgba": segmented_rgba,
        }
