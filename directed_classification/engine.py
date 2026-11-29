from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

import cv2
import numpy as np


Rect = Tuple[int, int, int, int]


@dataclass
class DirectedSampleStats:
    mean: np.ndarray
    cov_inv: np.ndarray
    count: int

    @classmethod
    def from_pixels(cls, lab_pixels: np.ndarray) -> "DirectedSampleStats":
        if lab_pixels.ndim != 2 or lab_pixels.shape[1] != 3:
            raise ValueError("Pixels em Lab devem ter formato (N, 3)")
        if lab_pixels.shape[0] < 5:
            mean = np.mean(lab_pixels, axis=0)
            cov = np.diag(np.maximum(np.var(lab_pixels, axis=0), 1.0))
        else:
            mean = np.mean(lab_pixels, axis=0)
            cov = np.cov(lab_pixels, rowvar=False)
        cov = np.nan_to_num(cov, nan=1.0, posinf=1.0, neginf=1.0)
        cov += np.eye(3, dtype=np.float32) * 1e-3
        cov_inv = np.linalg.inv(cov).astype(np.float32)
        return cls(mean.astype(np.float32), cov_inv, int(lab_pixels.shape[0]))


class DirectedClassificationEngine:
    def __init__(self):
        self._stats: Dict[str, Optional[DirectedSampleStats]] = {
            "straw": None,
            "soil": None
        }

    # ------------------------------------------------------------------
    # Fluxo de amostragem
    # ------------------------------------------------------------------
    def reset(self):
        self._stats = {"straw": None, "soil": None}

    def clear_samples(self, target: Optional[str] = None):
        if target is None:
            self.reset()
            return
        if target in self._stats:
            self._stats[target] = None

    def has_samples(self, target: str) -> bool:
        return self._stats.get(target) is not None

    def is_ready(self) -> bool:
        return self.has_samples("straw") and self.has_samples("soil")

    def sample_count(self, target: str) -> int:
        stats = self._stats.get(target)
        return stats.count if stats is not None else 0

    def export_profile(self) -> dict:
        if not self.is_ready():
            raise ValueError("Calibração incompleta")
        return {
            target: {
                "mean": stats.mean.tolist(),
                "cov_inv": stats.cov_inv.tolist(),
                "count": stats.count
            }
            for target, stats in self._stats.items()
        }

    def load_profile(self, payload: dict):
        if not isinstance(payload, dict):
            raise ValueError("Amostras de calibração ausentes")
        restored = {}
        for target in ("straw", "soil"):
            data = payload.get(target)
            if not isinstance(data, dict):
                raise ValueError(f"Amostras de {target} ausentes")
            try:
                mean = np.asarray(data["mean"], dtype=np.float32)
                cov_inv = np.asarray(data["cov_inv"], dtype=np.float32)
                count = data["count"]
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"Amostras de {target} inválidas") from exc
            if mean.shape != (3,) or cov_inv.shape != (3, 3):
                raise ValueError(f"Dimensões inválidas em {target}")
            if not np.isfinite(mean).all() or not np.isfinite(cov_inv).all():
                raise ValueError(f"Valores não finitos em {target}")
            if np.any(mean < 0) or np.any(mean > 255):
                raise ValueError(f"Média Lab fora do intervalo em {target}")
            if not isinstance(count, int) or isinstance(count, bool) or count < 1:
                raise ValueError(f"Contagem inválida em {target}")
            if not np.allclose(cov_inv, cov_inv.T, atol=1e-4):
                raise ValueError(f"Covariância inválida em {target}")
            restored[target] = DirectedSampleStats(mean, cov_inv, count)
        self._stats = restored

    def set_samples(self, img_bgr: np.ndarray, rectangles: Iterable[Rect], target: str) -> int:
        if target not in self._stats:
            raise ValueError(f"Classe desconhecida: {target}")
        lab_pixels = self._extract_lab_pixels(img_bgr, rectangles)
        if lab_pixels is None:
            self._stats[target] = None
            return 0
        stats = DirectedSampleStats.from_pixels(lab_pixels)
        self._stats[target] = stats
        return stats.count

    def add_samples(self, img_bgr: np.ndarray, rectangles: Iterable[Rect], target: str) -> int:
        if target not in self._stats:
            raise ValueError(f"Classe desconhecida: {target}")
        lab_pixels = self._extract_lab_pixels(img_bgr, rectangles)
        if lab_pixels is None:
            return self.sample_count(target)

        current = self._stats[target]
        if current is None:
            self._stats[target] = DirectedSampleStats.from_pixels(lab_pixels)
            return self.sample_count(target)

        new = DirectedSampleStats.from_pixels(lab_pixels)
        total = current.count + new.count
        old_mean = current.mean.astype(np.float64)
        new_mean = new.mean.astype(np.float64)
        old_cov = np.linalg.inv(current.cov_inv.astype(np.float64)) - np.eye(3) * 1e-3
        new_cov = np.linalg.inv(new.cov_inv.astype(np.float64)) - np.eye(3) * 1e-3
        mean = (current.count * old_mean + new.count * new_mean) / total
        delta = old_mean - new_mean
        scatter = (
            max(current.count - 1, 0) * old_cov
            + max(new.count - 1, 0) * new_cov
            + (current.count * new.count / total) * np.outer(delta, delta)
        )
        covariance = scatter / max(total - 1, 1)
        covariance = (covariance + covariance.T) / 2
        covariance += np.eye(3) * 1e-3
        self._stats[target] = DirectedSampleStats(
            mean.astype(np.float32),
            np.linalg.inv(covariance).astype(np.float32),
            total
        )
        return total

    # ------------------------------------------------------------------
    # Aplicação
    # ------------------------------------------------------------------
    def apply(
        self,
        img_bgr: np.ndarray,
        base_seg_map: np.ndarray,
        bias_palha: float = 0.75
    ) -> np.ndarray:
        if img_bgr is None or base_seg_map is None:
            return base_seg_map
        if not self.is_ready():
            return base_seg_map

        straw_stats = self._stats["straw"]
        soil_stats = self._stats["soil"]
        if straw_stats is None or soil_stats is None:
            return base_seg_map

        h, w = base_seg_map.shape
        result = base_seg_map.copy()

        lab_img = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
        flat_lab = lab_img.reshape(-1, 3)
        mask_non_planta = (base_seg_map != 2).reshape(-1)
        if not np.any(mask_non_planta):
            return result

        pixels = flat_lab[mask_non_planta]
        diff_straw = pixels - straw_stats.mean
        diff_soil = pixels - soil_stats.mean

        dist_straw = np.einsum("ij,jk,ik->i", diff_straw, straw_stats.cov_inv, diff_straw)
        dist_soil = np.einsum("ij,jk,ik->i", diff_soil, soil_stats.cov_inv, diff_soil)

        bias_reference = 0.75
        bias_range = 0.75
        bias_offset = np.clip((bias_palha - bias_reference) / bias_range, -1.6, 1.6)
        straw_weight = np.clip(1.0 - 0.85 * bias_offset, 0.2, 3.0)
        soil_weight = np.clip(1.0 + 0.85 * bias_offset, 0.2, 3.0)
        dist_straw *= straw_weight
        dist_soil *= soil_weight

        new_assignments = np.where(dist_straw <= dist_soil, 1, 0).astype(np.uint8)

        flat_result = result.reshape(-1)
        flat_result[mask_non_planta] = new_assignments
        return flat_result.reshape((h, w))

    # ------------------------------------------------------------------
    # Utilitários internos
    # ------------------------------------------------------------------
    def _extract_lab_pixels(self, img_bgr: np.ndarray, rectangles: Iterable[Rect]) -> Optional[np.ndarray]:
        if img_bgr is None:
            return None
        h, w = img_bgr.shape[:2]
        lab_chunks: List[np.ndarray] = []
        for rect in rectangles:
            if rect is None or len(rect) != 4:
                continue
            x1, y1, x2, y2 = rect
            x1, x2 = sorted((int(x1), int(x2)))
            y1, y2 = sorted((int(y1), int(y2)))
            x1 = np.clip(x1, 0, w - 1)
            x2 = np.clip(x2, 0, w)
            y1 = np.clip(y1, 0, h - 1)
            y2 = np.clip(y2, 0, h)
            if x2 - x1 <= 1 or y2 - y1 <= 1:
                continue
            patch = img_bgr[y1:y2, x1:x2]
            if patch.size == 0:
                continue
            patch_lab = cv2.cvtColor(patch, cv2.COLOR_BGR2LAB).reshape(-1, 3)
            lab_chunks.append(patch_lab.astype(np.float32))
        if not lab_chunks:
            return None
        return np.vstack(lab_chunks)
